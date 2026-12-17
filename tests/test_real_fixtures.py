
import os
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from backend.models import (
    Firm,
    User,
    Membership,
    Client,
    Document,
    DocumentPage,
)
from processing.worker import extract_document, save_extraction
from retrieval.indexer import (
    EmbeddingGenerator,
    initialize_index_table,
    index_document,
)
from retrieval.scoped_search import search_scoped


# ---------------------------------------------------------
# REAL ASSIGNMENT FIXTURES
# ---------------------------------------------------------

FIXTURE_ROOT = Path(
    os.getenv(
        "PRACTICEDESK_FIXTURES",
        Path(__file__).resolve().parents[1]
        / "fixtures"
        / "UBI_SDE_Dense_Demo_Fixtures",
    )
)

AGREEMENT = (
    FIXTURE_ROOT
    / "03_Cedar_Fulfilment"
    / "02_vendor_agreement_24_pages.pdf"
)

HANDWRITTEN_PACKET = (
    FIXTURE_ROOT
    / "03_Cedar_Fulfilment"
    / "03_mixed_packet_handwritten_receiving_log.pdf"
)


# ---------------------------------------------------------
# LOAD THE REAL EMBEDDING MODEL ONCE
# ---------------------------------------------------------

@pytest.fixture(scope="module")
def real_embedder():
    return EmbeddingGenerator()


# ---------------------------------------------------------
# TEST WORKSPACE SETUP
# ---------------------------------------------------------

def create_workspace_document(db, file_path):
    firm = Firm(name="Real Fixture Test Firm")
    db.add(firm)
    db.flush()

    user = User(
        email="real-fixture-test@example.com",
        full_name="Fixture Tester",
        password_hash="not-used",
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(
        Membership(
            firm_id=firm.id,
            user_id=user.id,
            role="owner",
        )
    )

    client = Client(
        firm_id=firm.id,
        name="Cedar Fulfilment",
    )
    db.add(client)
    db.flush()

    document = Document(
        firm_id=firm.id,
        client_id=client.id,
        uploaded_by=user.id,
        filename=file_path.name,
        sha256=("real-fixture-" + file_path.name)[:64],
        mime_type="application/pdf",
        size_bytes=file_path.stat().st_size,
        storage_path=str(file_path),
        status="Processing",
        extraction_status="Pending",
        indexing_status="Pending",
    )

    db.add(document)
    db.commit()
    db.refresh(document)

    return document, firm, client


# ---------------------------------------------------------
# REAL AGREEMENT EXTRACTION + EMBEDDING + RETRIEVAL
# ---------------------------------------------------------

def test_real_agreement_extraction_and_deep_retrieval(
    test_environment,
    real_embedder,
):
    assert AGREEMENT.exists(), (
        f"Agreement fixture not found: {AGREEMENT}"
    )

    _, db = test_environment

    initialize_index_table(db.get_bind())

    document, firm, client = create_workspace_document(
        db,
        AGREEMENT,
    )

    # 1. Extract all pages using the actual PDF extraction pipeline.
    pages = extract_document(
        AGREEMENT,
        AGREEMENT.name,
    )

    assert len(pages) == 24, (
        f"Expected 24 pages, extracted {len(pages)}"
    )

    assert all(
        page["text"].strip()
        for page in pages
    ), "One or more agreement pages contain no extracted text."

    # 2. Save page-level text, bounding boxes and chunks.
    save_extraction(db, document, pages)

    document.extraction_status = "Ready"
    document.indexing_status = "Pending"
    document.status = "Processing"
    db.commit()

    stored_pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == document.id)
        .count()
    )

    assert stored_pages == 24

    # 3. Give the indexer its own independent database sessions.
    TestSession = sessionmaker(
        bind=db.get_bind(),
        autocommit=False,
        autoflush=False,
    )

    # 4. Generate real embeddings and index the extracted chunks.
    indexed_chunks = index_document(
        document_id=document.id,
        embedder=real_embedder,
        session_factory=TestSession,
        database_engine=db.get_bind(),
    )

    assert indexed_chunks > 0

    db.expire_all()
    db.refresh(document)

    assert document.indexing_status == "Ready"
    assert document.status == "Ready"

    # 5. Search for the clause buried on page 24.
    page_24_results = search_scoped(
        db=db,
        firm_id=firm.id,
        client_id=client.id,
        query=(
            "Does closing an intake ticket waive "
            "a pending remedy request?"
        ),
        top_k=5,
    )

    assert page_24_results, "No results returned for the page 24 query."

    assert any(
        result["page_number"] == 24
        and "pending remedy request" in result["content"].lower()
        for result in page_24_results
    ), "The page 24 closeout clause was not retrieved."

    # 6. Search for the temperature-controlled shipment deadline.
    page_13_results = search_scoped(
        db=db,
        firm_id=firm.id,
        client_id=client.id,
        query=(
            "What is the remedy request deadline for "
            "a delayed temperature-controlled shipment?"
        ),
        top_k=5,
    )

    assert page_13_results, "No results returned for the page 13 query."

    assert any(
        result["page_number"] == 13
        and "14 calendar days" in result["content"].lower()
        for result in page_13_results
    ), "The page 13 deadline was not retrieved."


# ---------------------------------------------------------
# REAL HANDWRITTEN DOCUMENT OCR TEST
# ---------------------------------------------------------

def test_real_mixed_packet_extracts_handwritten_page():
    assert HANDWRITTEN_PACKET.exists(), (
        f"Handwritten fixture not found: {HANDWRITTEN_PACKET}"
    )

    pages = extract_document(
        HANDWRITTEN_PACKET,
        HANDWRITTEN_PACKET.name,
    )

    assert len(pages) == 2, (
        f"Expected 2 pages, extracted {len(pages)}"
    )

    # First page should contain readable text.
    assert pages[0]["text"].strip()

    # Second page is the handwritten scanned page.
    assert pages[1]["method"] == "ocr", (
        "Expected OCR to be used on the handwritten page."
    )

    assert pages[1]["text"].strip(), (
        "OCR returned no text for the handwritten page."
    )

    # Check that OCR output retains page-relative bounding boxes.
    assert pages[1]["blocks"], (
        "No OCR bounding-box blocks were returned."
    )

    assert all(
        "bbox" in block and len(block["bbox"]) == 4
        for block in pages[1]["blocks"]
    ), "Some OCR blocks are missing valid bounding boxes."
