
import pymupdf

from sqlalchemy.orm import sessionmaker

from backend.models import (
    Firm,
    User,
    Membership,
    Client,
    Document,
    DocumentPage,
    DocumentChunk,
    ProcessingJob,
)

from processing.worker import (
    MAX_ATTEMPTS,
    process_next_job,
    recover_abandoned_jobs,
)


def create_pdf(path, text):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 100), text)
    pdf.save(path)
    pdf.close()


def create_document(db, tmp_path, filename, content):
    firm = Firm(name="Lifecycle Test Firm")
    db.add(firm)
    db.flush()

    user = User(
        email=f"{filename}@example.com",
        full_name="Test User",
        password_hash="not-used-in-this-test",
    )
    db.add(user)
    db.flush()

    db.add(Membership(
        firm_id=firm.id,
        user_id=user.id,
        role="owner",
    ))

    client = Client(
        firm_id=firm.id,
        name=f"Client {filename}",
    )
    db.add(client)
    db.flush()

    file_path = tmp_path / filename
    file_path.write_bytes(content)

    document = Document(
        firm_id=firm.id,
        client_id=client.id,
        uploaded_by=user.id,
        filename=filename,
        sha256="test-" + filename,
        mime_type="application/pdf",
        size_bytes=len(content),
        storage_path=str(file_path),
        status="Queued",
        extraction_status="Pending",
        indexing_status="Pending",
    )
    db.add(document)
    db.flush()

    job = ProcessingJob(
        document_id=document.id,
        status="Queued",
        attempts=0,
    )
    db.add(job)
    db.commit()

    return document.id, job.id


def make_session_factory(db):
    return sessionmaker(
        bind=db.get_bind(),
        autocommit=False,
        autoflush=False,
    )


def test_worker_saves_extracted_pages_and_chunks(
    test_environment,
    tmp_path,
):
    client, db = test_environment
    factory = make_session_factory(db)

    pdf_path = tmp_path / "valid.pdf"
    create_pdf(pdf_path, "Invoice ABC-100. Total amount 4500.")

    document_id, job_id = create_document(
        db,
        tmp_path,
        "valid.pdf",
        pdf_path.read_bytes(),
    )

    assert process_next_job(factory) is True

    document = db.get(Document, document_id)
    job = db.get(ProcessingJob, job_id)

    pages = db.query(DocumentPage).filter(
        DocumentPage.document_id == document_id
    ).all()

    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.document_id == document_id
    ).all()

    assert job.status == "Completed"
    assert document.extraction_status == "Ready"
    assert document.indexing_status == "Pending"
    assert document.status == "Processing"

    assert len(pages) == 1
    assert pages[0].page_number == 1
    assert "ABC-100" in pages[0].extracted_text

    assert len(chunks) >= 1
    assert chunks[0].page_number == 1


def test_corrupted_document_does_not_block_next_job(
    test_environment,
    tmp_path,
):
    client, db = test_environment
    factory = make_session_factory(db)

    bad_id, bad_job_id = create_document(
        db,
        tmp_path,
        "bad.pdf",
        b"This is not a valid PDF.",
    )

    good_path = tmp_path / "good.pdf"
    create_pdf(good_path, "A valid invoice with total 900.")

    good_id, good_job_id = create_document(
        db,
        tmp_path,
        "good.pdf",
        good_path.read_bytes(),
    )

    # The corrupted document gets retried until it reaches
    # the maximum attempt count.
    for _ in range(MAX_ATTEMPTS):
        assert process_next_job(factory) is True

    bad_job = db.get(ProcessingJob, bad_job_id)
    bad_document = db.get(Document, bad_id)

    assert bad_job.status == "Failed"
    assert bad_job.attempts == MAX_ATTEMPTS
    assert bad_document.extraction_status == "Failed"

    # The next queued document must still be processed.
    assert process_next_job(factory) is True

    good_job = db.get(ProcessingJob, good_job_id)
    good_document = db.get(Document, good_id)

    assert good_job.status == "Completed"
    assert good_document.extraction_status == "Ready"


def test_worker_recovers_abandoned_job(
    test_environment,
    tmp_path,
):
    client, db = test_environment
    factory = make_session_factory(db)

    pdf_path = tmp_path / "recovery.pdf"
    create_pdf(pdf_path, "Recovery test document.")

    document_id, job_id = create_document(
        db,
        tmp_path,
        "recovery.pdf",
        pdf_path.read_bytes(),
    )

    job = db.get(ProcessingJob, job_id)
    document = db.get(Document, document_id)

    job.status = "Processing"
    job.attempts = 1

    document.status = "Processing"
    document.extraction_status = "Processing"

    db.commit()

    recover_abandoned_jobs(factory)

    assert job.status == "Queued"
    assert document.status == "Queued"
    assert document.extraction_status == "Pending"

    assert process_next_job(factory) is True

    db.refresh(job)
    db.refresh(document)

    assert job.status == "Completed"
    assert document.extraction_status == "Ready"
