
import pymupdf

from backend.models import Document
from retrieval.search import search_workspace

from tests.test_documents import (
    register_user,
    create_client_workspace,
    upload_pdf,
)

from tests.test_search import (
    FakeEmbedder,
    prepare_document,
    add_test_embeddings,
)


def create_pdf_bytes(text):
    """Generate a valid PDF with selectable text."""
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 100), text)
    content = pdf.tobytes()
    pdf.close()
    return content


def test_same_filename_with_different_contents_is_accepted(
    test_environment,
):
    client, db = test_environment

    token = register_user(
        client,
        "Reliability Tester",
        "reliability-upload@example.com",
        "Reliability Firm",
    )

    from backend.models import Firm

    firm = db.query(Firm).filter(
        Firm.name == "Reliability Firm"
    ).first()

    client_id = create_client_workspace(
        client,
        token,
        firm.id,
        "Reliability Client",
    )

    first_content = create_pdf_bytes(
        "Invoice INV-100. Total amount 5000."
    )

    second_content = create_pdf_bytes(
        "Invoice INV-200. Total amount 9000."
    )

    first_response = upload_pdf(
        client,
        token,
        firm.id,
        client_id,
        first_content,
        filename="invoice.pdf",
    )

    second_response = upload_pdf(
        client,
        token,
        firm.id,
        client_id,
        second_content,
        filename="invoice.pdf",
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    assert first_response.json()["duplicate"] is False
    assert second_response.json()["duplicate"] is False

    documents = db.query(Document).filter(
        Document.client_id == client_id,
        Document.filename == "invoice.pdf",
    ).all()

    assert len(documents) == 2

    assert documents[0].sha256 != documents[1].sha256


def test_ready_documents_remain_searchable_during_new_upload(
    test_environment,
):
    client, db = test_environment

    # Prepare an existing fully indexed document.
    ready_document, chunks = prepare_document(db)
    add_test_embeddings(db, ready_document, chunks)

    # Simulate a second document that has just been uploaded.
    # Its processing and indexing have not completed yet.
    queued_document = Document(
        firm_id=ready_document.firm_id,
        client_id=ready_document.client_id,
        uploaded_by=ready_document.uploaded_by,
        filename="new-upload.pdf",
        sha256="new-upload-different-content",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/new-upload.pdf",
        status="Queued",
        extraction_status="Pending",
        indexing_status="Pending",
    )

    db.add(queued_document)
    db.commit()
    db.refresh(queued_document)

    # Search the same workspace while the new document is queued.
    results = search_workspace(
        db=db,
        firm_id=ready_document.firm_id,
        client_id=ready_document.client_id,
        query="INV-2026-104",
        top_k=5,
        embedder=FakeEmbedder(),
    )

    returned_document_ids = {
        result["document_id"] for result in results
    }

    # Existing Ready document remains searchable.
    assert ready_document.id in returned_document_ids

    # New document must not appear before extraction and indexing finish.
    assert queued_document.id not in returned_document_ids

    # Confirm the new upload is still queued.
    assert queued_document.status == "Queued"
    assert queued_document.extraction_status == "Pending"
    assert queued_document.indexing_status == "Pending"
