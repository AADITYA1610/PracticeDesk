
from backend.models import Firm, User, Client, Document
from backend.security import hash_password
from backend.rag_routes import corpus_fingerprint
from retrieval.indexer import initialize_index_table


def create_workspace(db, firm_name, email, client_name):
    firm = Firm(name=firm_name)
    db.add(firm)
    db.flush()

    user = User(
        full_name="Cache Test User",
        email=email,
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    client = Client(
        firm_id=firm.id,
        name=client_name,
    )
    db.add(client)
    db.flush()

    return firm, user, client


def create_document(db, firm, user, client, filename, file_hash):
    document = Document(
        firm_id=firm.id,
        client_id=client.id,
        uploaded_by=user.id,
        filename=filename,
        sha256=file_hash,
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path=f"uploads/{filename}",
        status="Processing",
        extraction_status="Ready",
        indexing_status="Processing",
    )
    db.add(document)
    db.commit()
    db.refresh(document)

    return document


def test_cache_fingerprint_changes_when_document_becomes_ready(
    test_environment,
):
    _, db = test_environment
    initialize_index_table(db.get_bind())

    firm, user, client = create_workspace(
        db,
        "Cache Status Firm",
        "cache-status@example.com",
        "Cache Status Client",
    )

    document = create_document(
        db,
        firm,
        user,
        client,
        "processing-invoice.pdf",
        "processing-invoice-hash",
    )

    # Capture the fingerprint while the document is processing.
    before = corpus_fingerprint(
        db,
        firm.id,
        client.id,
    )

    # Change only document status.
    # Embedding count and embedding timestamp remain unchanged.
    document.status = "Ready"
    document.indexing_status = "Ready"
    db.commit()

    after = corpus_fingerprint(
        db,
        firm.id,
        client.id,
    )

    assert before != after


def test_cache_fingerprint_isolated_between_clients(
    test_environment,
):
    _, db = test_environment
    initialize_index_table(db.get_bind())

    firm, user, first_client = create_workspace(
        db,
        "Cache Isolation Firm",
        "cache-isolation@example.com",
        "First Client",
    )

    second_client = Client(
        firm_id=firm.id,
        name="Second Client",
    )
    db.add(second_client)
    db.commit()

    first_document = create_document(
        db,
        firm,
        user,
        first_client,
        "first-client.pdf",
        "first-client-hash",
    )

    before = corpus_fingerprint(
        db,
        firm.id,
        first_client.id,
    )

    # A document in another client workspace changes state.
    second_document = create_document(
        db,
        firm,
        user,
        second_client,
        "second-client.pdf",
        "second-client-hash",
    )
    second_document.status = "Ready"
    second_document.indexing_status = "Ready"
    db.commit()

    after = corpus_fingerprint(
        db,
        firm.id,
        first_client.id,
    )

    assert before == after


def test_document_scoped_fingerprint_ignores_sibling_documents(
    test_environment,
):
    _, db = test_environment
    initialize_index_table(db.get_bind())

    firm, user, client = create_workspace(
        db,
        "Cache Document Scope Firm",
        "cache-document-scope@example.com",
        "Cache Document Scope Client",
    )

    selected_document = create_document(
        db,
        firm,
        user,
        client,
        "selected.pdf",
        "selected-document-hash",
    )

    sibling_document = create_document(
        db,
        firm,
        user,
        client,
        "sibling.pdf",
        "sibling-document-hash",
    )

    before = corpus_fingerprint(
        db,
        firm.id,
        client.id,
        selected_document.id,
    )

    # Change a different document in the same workspace.
    sibling_document.status = "Ready"
    sibling_document.indexing_status = "Ready"
    db.commit()

    after = corpus_fingerprint(
        db,
        firm.id,
        client.id,
        selected_document.id,
    )

    assert before == after

    # But the workspace-wide fingerprint must change.
    workspace_before = corpus_fingerprint(
        db,
        firm.id,
        client.id,
    )

    selected_document.status = "Ready"
    selected_document.indexing_status = "Ready"
    db.commit()

    workspace_after = corpus_fingerprint(
        db,
        firm.id,
        client.id,
    )

    assert workspace_before != workspace_after
