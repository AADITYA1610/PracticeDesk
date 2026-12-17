
import json
import logging
import time

from pathlib import Path

import pymupdf
import pytesseract

from PIL import Image, ImageOps
from pytesseract import Output

from sqlalchemy.orm import Session, sessionmaker

from backend.database import Base, engine, SessionLocal
from backend.models import (
    Document,
    DocumentPage,
    DocumentChunk,
    ProcessingJob,
    InvoiceExtraction,
)

from processing.invoice_extractor import extract_invoice_data


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("practice-desk-worker")

POLL_INTERVAL_SECONDS = 2
OCR_LANGUAGE = "eng"
OCR_DPI_SCALE = 2
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150
MAX_ATTEMPTS = 3


def split_into_chunks(text: str):
    text = text.strip()

    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(end - CHUNK_OVERLAP, start + 1)

    return chunks


def extract_image_data(
    image: Image.Image,
    coordinate_scale: float = 1.0,
    existing_text: str = "",
    existing_blocks=None,
):
    image = ImageOps.exif_transpose(image).convert("RGB")

    data = pytesseract.image_to_data(
        image,
        lang=OCR_LANGUAGE,
        output_type=Output.DICT,
        config="--psm 3",
    )

    words = []
    warnings = []

    for index, raw_word in enumerate(data["text"]):
        word = raw_word.strip()

        if not word:
            continue

        try:
            confidence = float(data["conf"][index])
        except (ValueError, TypeError):
            confidence = -1

        x = int(data["left"][index])
        y = int(data["top"][index])
        width = int(data["width"][index])
        height = int(data["height"][index])

        bbox = [
            round(x * coordinate_scale, 2),
            round(y * coordinate_scale, 2),
            round((x + width) * coordinate_scale, 2),
            round((y + height) * coordinate_scale, 2),
        ]

        words.append({
            "text": word,
            "bbox": bbox,
            "confidence": confidence,
        })

        if 0 <= confidence < 50:
            warnings.append(
                f"Low OCR confidence ({confidence:.0f}) "
                f"for word '{word}'"
            )

    ocr_text = " ".join(
        word["text"] for word in words
    ).strip()

    final_text = ocr_text or existing_text

    return {
        "text": final_text,
        "method": "ocr" if words else "native_text",
        "blocks": words if words else (existing_blocks or []),
        "warnings": warnings,
    }


def extract_pdf_page(page):
    native_blocks = []
    page_dict = page.get_text("dict", sort=True)

    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue

        block_text = []

        for line in block.get("lines", []):
            for span in line.get("spans", []):
                value = span.get("text", "").strip()

                if value:
                    block_text.append(value)

        value = " ".join(block_text).strip()

        if value:
            native_blocks.append({
                "text": value,
                "bbox": [
                    round(float(v), 2)
                    for v in block["bbox"]
                ],
                "confidence": None,
            })

    native_text = "\n".join(
        block["text"] for block in native_blocks
    ).strip()

    if len(native_text) >= 40:
        return {
            "text": native_text,
            "method": "native_text",
            "blocks": native_blocks,
            "warnings": [],
        }

    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(
            OCR_DPI_SCALE,
            OCR_DPI_SCALE,
        ),
        alpha=False,
    )

    image = Image.frombytes(
        "RGB",
        [pixmap.width, pixmap.height],
        pixmap.samples,
    )

    return extract_image_data(
        image,
        coordinate_scale=1 / OCR_DPI_SCALE,
        existing_text=native_text,
        existing_blocks=native_blocks,
    )


def extract_pdf_file(file_path: Path):
    pages = []

    with pymupdf.open(file_path) as pdf:
        if pdf.is_encrypted:
            raise ValueError(
                "Password-protected PDFs are not supported."
            )

        if pdf.page_count == 0:
            raise ValueError(
                "The PDF contains no pages."
            )

        for page in pdf:
            pages.append(extract_pdf_page(page))

    return pages


def extract_image_file(file_path: Path):
    with Image.open(file_path) as image:
        return [
            extract_image_data(image.copy())
        ]


def extract_document(file_path: Path, filename: str):
    extension = Path(filename).suffix.lower()

    if extension == ".pdf":
        return extract_pdf_file(file_path)

    if extension in (".png", ".jpg", ".jpeg"):
        return extract_image_file(file_path)

    raise ValueError(
        "Unsupported document type."
    )


def save_extraction(
    db: Session,
    document: Document,
    pages: list,
):
    db.query(DocumentPage).filter(
        DocumentPage.document_id == document.id
    ).delete(synchronize_session=False)

    db.query(DocumentChunk).filter(
        DocumentChunk.document_id == document.id
    ).delete(synchronize_session=False)

    for page_index, result in enumerate(
        pages,
        start=1,
    ):
        db.add(
            DocumentPage(
                document_id=document.id,
                page_number=page_index,
                extracted_text=result["text"],
                extraction_method=result["method"],
                blocks_json=json.dumps(
                    result["blocks"],
                    ensure_ascii=False,
                ),
                warnings=json.dumps(
                    result["warnings"],
                    ensure_ascii=False,
                ),
            )
        )

        for chunk_index, chunk in enumerate(
            split_into_chunks(result["text"])
        ):
            db.add(
                DocumentChunk(
                    document_id=document.id,
                    page_number=page_index,
                    chunk_index=chunk_index,
                    content=chunk,
                )
            )

    db.flush()


def save_invoice_extraction(
    db: Session,
    document: Document,
    pages: list,
):
    """
    Save structured invoice extraction.

    This function is idempotent: retries update the existing
    record instead of creating duplicate invoice records.

    Non-invoice documents do not receive empty invoice records.
    """

    combined_text = "\n".join(
        page.get("text", "")
        for page in pages
    ).lower()

    invoice_markers = (
        "tax invoice",
        "invoice no",
        "invoice number",
        "bill no",
    )

    is_invoice = any(
        marker in combined_text
        for marker in invoice_markers
    )

    existing = (
        db.query(InvoiceExtraction)
        .filter(
            InvoiceExtraction.document_id == document.id
        )
        .first()
    )

    if not is_invoice:
        if existing:
            db.delete(existing)

        return None

    payload = extract_invoice_data(
        document.id,
        pages,
    )

    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        default=str,
    )

    if existing:
        existing.data_json = serialized
    else:
        db.add(
            InvoiceExtraction(
                document_id=document.id,
                data_json=serialized,
            )
        )

    db.flush()

    return payload


def recover_abandoned_jobs(
    session_factory: sessionmaker = SessionLocal,
):
    """
    Recover jobs left Processing after a worker restart.

    Call this once when a single worker starts.
    Do not run startup recovery concurrently from multiple workers.
    """

    db = session_factory()

    try:
        abandoned = (
            db.query(ProcessingJob)
            .filter(
                ProcessingJob.status == "Processing"
            )
            .all()
        )

        for job in abandoned:
            document = (
                db.query(Document)
                .filter(
                    Document.id == job.document_id
                )
                .first()
            )

            if job.attempts < MAX_ATTEMPTS:
                job.status = "Queued"
                job.error_message = (
                    "Recovered after worker restart."
                )

                if document:
                    document.status = "Queued"
                    document.extraction_status = "Pending"

            else:
                job.status = "Failed"
                job.error_message = (
                    "Worker restarted after maximum attempts."
                )

                if document:
                    document.status = "Failed"
                    document.extraction_status = "Failed"

        db.commit()

        if abandoned:
            logger.warning(
                "Recovered %s abandoned processing jobs.",
                len(abandoned),
            )

    finally:
        db.close()


def claim_next_job(db: Session):
    job = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.status == "Queued"
        )
        .order_by(
            ProcessingJob.created_at.asc(),
            ProcessingJob.id.asc(),
        )
        .first()
    )

    if not job:
        return None

    document = (
        db.query(Document)
        .filter(
            Document.id == job.document_id
        )
        .first()
    )

    if not document:
        job.status = "Failed"
        job.error_message = "Document record not found."
        db.commit()
        return None

    job.status = "Processing"
    job.attempts = (job.attempts or 0) + 1

    document.status = "Processing"
    document.extraction_status = "Processing"

    db.commit()

    return job.id


def process_job(
    job_id: int,
    session_factory: sessionmaker = SessionLocal,
):
    db = session_factory()

    try:
        job = (
            db.query(ProcessingJob)
            .filter(
                ProcessingJob.id == job_id
            )
            .first()
        )

        if not job or job.status != "Processing":
            return

        document = (
            db.query(Document)
            .filter(
                Document.id == job.document_id
            )
            .first()
        )

        if not document:
            job.status = "Failed"
            job.error_message = "Document record not found."
            db.commit()
            return

        file_path = Path(document.storage_path)

        if not file_path.exists():
            raise FileNotFoundError(
                "Stored document file was not found."
            )

        # Stage 1: page extraction.
        pages = extract_document(
            file_path,
            document.filename,
        )

        if not pages or not any(
            (page.get("text") or "").strip()
            for page in pages
        ):
            raise ValueError(
                "No readable text could be extracted from the document."
            )

        # Stage 2: persist transcription and chunks.
        save_extraction(
            db,
            document,
            pages,
        )

        # Stage 3: persist structured invoice fields when applicable.
        save_invoice_extraction(
            db,
            document,
            pages,
        )

        document.extraction_status = "Ready"

        # Indexing remains a separate worker stage.
        document.indexing_status = "Pending"
        document.status = "Processing"

        job.status = "Completed"
        job.error_message = None

        db.commit()

        logger.info(
            "Extracted document %s (%s pages).",
            document.id,
            len(pages),
        )

    except Exception as exc:
        db.rollback()

        job = (
            db.query(ProcessingJob)
            .filter(
                ProcessingJob.id == job_id
            )
            .first()
        )

        if job:
            document = (
                db.query(Document)
                .filter(
                    Document.id == job.document_id
                )
                .first()
            )

            message = str(exc)[:2000]

            if job.attempts < MAX_ATTEMPTS:
                job.status = "Queued"
                job.error_message = (
                    f"Attempt {job.attempts} failed: {message}"
                )

                if document:
                    document.status = "Queued"
                    document.extraction_status = "Pending"

            else:
                job.status = "Failed"
                job.error_message = message

                if document:
                    document.status = "Failed"
                    document.extraction_status = "Failed"

            db.commit()

        logger.exception(
            "Processing job %s failed.",
            job_id,
        )

    finally:
        db.close()


def process_next_job(
    session_factory: sessionmaker = SessionLocal,
):
    db = session_factory()

    try:
        job_id = claim_next_job(db)
    finally:
        db.close()

    if job_id is None:
        return False

    process_job(
        job_id,
        session_factory,
    )

    return True


def main():
    Base.metadata.create_all(bind=engine)

    recover_abandoned_jobs(SessionLocal)

    logger.info(
        "Practice Desk worker started."
    )

    while True:
        try:
            if not process_next_job(SessionLocal):
                time.sleep(POLL_INTERVAL_SECONDS)

        except KeyboardInterrupt:
            logger.info("Practice Desk worker stopped.")
            break

        except Exception:
            logger.exception(
                "Unexpected worker error."
            )
            time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
