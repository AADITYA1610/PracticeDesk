
import numpy as np
import pytest

from sqlalchemy import insert

from backend.models import (
    User,
    Firm,
    Membership,
    Client,
    Document,
    DocumentChunk,
)
from backend.security import hash_password, create_access_token
from retrieval.indexer import (
    embedding_table,
    MODEL_NAME,
    initialize_index_table,
)
from retrieval.scoped_search import search_scoped


@pytest.fixture
def retrieval_setup(test_environment):
    client, db = test_environment

    initialize_index_table(db.get_bind())

    user = User(
        full_name="Retrieval Test Owner",
        email="retrieval-owner@example.com",
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    firm = Firm(name="Retrieval Test Firm")
    db.add(firm)
    db.flush()

    db.add(
        Membership(
            firm_id=firm.id,
            user_id=user.id,
            role="owner",
        )
    )

    workspace = Client(
        firm_id=firm.id,
        name="Retrieval Test Client",
    )
    db.add(workspace)
    db.flush()

    document_one = Document(
        firm_id=firm.id,
        client_id=workspace.id,
        uploaded_by=user.id,
        filename="agreement.pdf",
        sha256="retrieval-agreement-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/agreement.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )

    document_two = Document(
        firm_id=firm.id,
        client_id=workspace.id,
        uploaded_by=user.id,
        filename="new-document.pdf",
        sha256="retrieval-new-document-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/new-document.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )

    db.add_all([document_one, document_two])
    db.commit()

    token = create_access_token(user.id)

    return {
        "client": client,
        "db": db,
        "user": user,
        "firm": firm,
        "workspace": workspace,
        "document_one": document_one,
        "document_two": document_two,
        "headers": {
            "Authorization": f"Bearer {token}"
        },
    }


def ask_url(setup):
    return (
        f"/firms/{setup['firm'].id}"
        f"/clients/{setup['workspace'].id}/ask"
    )


def add_indexed_chunk(db, document, page_number, content):
    chunk = DocumentChunk(
        document_id=document.id,
        page_number=page_number,
        chunk_index=0,
        content=content,
    )

    db.add(chunk)
    db.flush()

    db.execute(
        insert(embedding_table).values(
            document_id=document.id,
            chunk_id=chunk.id,
            firm_id=document.firm_id,
            client_id=document.client_id,
            page_number=page_number,
            embedding="[1.0, 0.0]",
            model_name=MODEL_NAME,
        )
    )

    return chunk


def use_deterministic_embedding(monkeypatch):
    from retrieval import scoped_search

    monkeypatch.setattr(
        scoped_search,
        "generate_query_embedding",
        lambda query: np.array(
            [1.0, 0.0],
            dtype=np.float32,
        ),
    )


def test_deep_clause_on_page_24_is_retrieved(
    retrieval_setup,
    monkeypatch,
):
    setup = retrieval_setup
    db = setup["db"]
    document = setup["document_one"]

    for page in range(1, 24):
        add_indexed_chunk(
            db,
            document,
            page,
            (
                f"Page {page}. General agreement terms covering "
                "the responsibilities of both contracting parties."
            ),
        )

    deep_clause = (
        "Force majeure notice requirement: The affected party must "
        "notify the other party in writing within 15 calendar days "
        "after becoming aware of the force majeure event. "
        "The notice must describe the event and its expected impact. "
        "The affected party must provide reasonable supporting details."
    )

    add_indexed_chunk(
        db,
        document,
        24,
        deep_clause,
    )

    db.commit()
    use_deterministic_embedding(monkeypatch)

    results = search_scoped(
        db=db,
        firm_id=setup["firm"].id,
        client_id=setup["workspace"].id,
        query="What is the force majeure notice requirement?",
        top_k=5,
    )

    assert results
    assert results[0]["page_number"] == 24
    assert "15 calendar days" in results[0]["content"]
    assert "in writing" in results[0]["content"]
    assert results[0]["document_id"] == document.id


def test_retrieved_clause_preserves_surrounding_context(
    retrieval_setup,
    monkeypatch,
):
    setup = retrieval_setup
    db = setup["db"]
    document = setup["document_one"]

    passage = (
        "The contracting parties must cooperate during extraordinary events. "
        "The affected party must notify the other party in writing within "
        "15 calendar days after becoming aware of a force majeure event. "
        "The notice must explain the event and its expected impact. "
        "Both parties must discuss reasonable steps to reduce disruption."
    )

    add_indexed_chunk(db, document, 24, passage)
    db.commit()

    use_deterministic_embedding(monkeypatch)

    results = search_scoped(
        db=db,
        firm_id=setup["firm"].id,
        client_id=setup["workspace"].id,
        query="How soon must force majeure be reported?",
        top_k=5,
    )

    assert results

    retrieved_text = results[0]["content"]

    assert "15 calendar days" in retrieved_text
    assert "extraordinary events" in retrieved_text
    assert "expected impact" in retrieved_text
    assert "reduce disruption" in retrieved_text


def test_ready_documents_remain_searchable_while_new_document_processes(
    retrieval_setup,
    monkeypatch,
):
    setup = retrieval_setup
    db = setup["db"]

    ready_document = setup["document_one"]
    processing_document = setup["document_two"]

    add_indexed_chunk(
        db,
        ready_document,
        24,
        (
            "The supplier must deliver steel coils within 30 calendar days "
            "after receiving the confirmed purchase order."
        ),
    )

    add_indexed_chunk(
        db,
        processing_document,
        1,
        "The employee retirement age is 65 years.",
    )

    processing_document.status = "Processing"
    processing_document.extraction_status = "Ready"
    processing_document.indexing_status = "Processing"

    db.commit()
    use_deterministic_embedding(monkeypatch)

    # Existing Ready documents must remain searchable.
    results = search_scoped(
        db=db,
        firm_id=setup["firm"].id,
        client_id=setup["workspace"].id,
        query="When must the supplier deliver steel coils?",
        top_k=5,
    )

    assert results
    assert any(
        item["document_id"] == ready_document.id
        for item in results
    )

    assert all(
        item["document_id"] != processing_document.id
        for item in results
    )

    # Verify the actual RAG endpoint also excludes the processing document.
    from backend import rag_routes

    monkeypatch.setattr(
        rag_routes,
        "generate_llm_answer",
        lambda question, evidence_items: (
            None,
            "not_configured",
        ),
    )

    response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={
            "question": "When must the supplier deliver steel coils?",
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["evidence"]

    assert all(
        item["document_id"] == ready_document.id
        for item in payload["evidence"]
    )

    assert all(
        item["document_id"] != processing_document.id
        for item in payload["evidence"]
    )
