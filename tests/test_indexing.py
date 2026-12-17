
import json

import pytest

from sqlalchemy import select, func

from backend.models import (
    Firm,
    User,
    Client,
    Document,
    DocumentChunk,
)

from retrieval.indexer import (
    MODEL_NAME,
    embedding_table,
    initialize_index_table,
    index_document,
)


class FakeEmbedder:
    """Predictable embeddings for automated tests."""

    def encode(self, texts):
        return [
            [0.1, 0.2, 0.3]
            for _ in texts
        ]


class FailingEmbedder:
    """Simulates an embedding model failure."""

    def encode(self, texts):
        raise RuntimeError("Simulated embedding failure")


def create_indexable_document(db):
    firm = Firm(name="Indexing Test Firm")
    db.add(firm)
    db.flush()

    user = User(
        email=f"indexing-{db.query(User).count() + 1}@example.com",
        full_name="Indexing Tester",
        password_hash="not-used",
    )
    db.add(user)
    db.flush()

    client = Client(
        firm_id=firm.id,
        name="Indexing Test Client",
    )
    db.add(client)
    db.flush()

    document = Document(
        firm_id=firm.id,
        client_id=client.id,
        uploaded_by=user.id,
        filename="invoice.pdf",
        sha256="indexing-test-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/invoice.pdf",
        status="Processing",
        extraction_status="Ready",
        indexing_status="Pending",
    )
    db.add(document)
    db.flush()

    first_chunk = DocumentChunk(
        document_id=document.id,
        page_number=1,
        chunk_index=0,
        content="Invoice number INV-101. Total amount 5000.",
    )

    second_chunk = DocumentChunk(
        document_id=document.id,
        page_number=2,
        chunk_index=1,
        content="Payment terms: payment due within 30 days.",
    )

    db.add_all([first_chunk, second_chunk])
    db.commit()

    return document.id


def get_session_factory(db):
    from sqlalchemy.orm import sessionmaker

    return sessionmaker(
        bind=db.get_bind(),
        autocommit=False,
        autoflush=False,
    )


def get_embedding_rows(db, document_id):
    return db.execute(
        select(embedding_table).where(
            embedding_table.c.document_id == document_id
        )
    ).mappings().all()


def test_index_document_saves_embeddings(test_environment):
    client, db = test_environment

    initialize_index_table(db.get_bind())

    factory = get_session_factory(db)

    document_id = create_indexable_document(db)

    count = index_document(
        document_id=document_id,
        embedder=FakeEmbedder(),
        session_factory=factory,
        database_engine=db.get_bind(),
    )

    assert count == 2

    rows = get_embedding_rows(db, document_id)

    assert len(rows) == 2

    first_embedding = json.loads(rows[0]["embedding"])

    assert first_embedding == [0.1, 0.2, 0.3]
    assert rows[0]["firm_id"] is not None
    assert rows[0]["client_id"] is not None
    assert rows[0]["page_number"] in (1, 2)
    assert rows[0]["model_name"] == MODEL_NAME

    document = db.get(Document, document_id)

    assert document.extraction_status == "Ready"
    assert document.indexing_status == "Ready"
    assert document.status == "Ready"


def test_reindexing_does_not_create_duplicate_embeddings(
    test_environment,
):
    client, db = test_environment

    initialize_index_table(db.get_bind())

    factory = get_session_factory(db)

    document_id = create_indexable_document(db)

    for _ in range(2):
        index_document(
            document_id=document_id,
            embedder=FakeEmbedder(),
            session_factory=factory,
            database_engine=db.get_bind(),
        )

    rows = get_embedding_rows(db, document_id)

    assert len(rows) == 2

    unique_chunk_ids = {
        row["chunk_id"]
        for row in rows
    }

    assert len(unique_chunk_ids) == 2


def test_indexing_failure_preserves_extraction_success(
    test_environment,
):
    client, db = test_environment

    initialize_index_table(db.get_bind())

    factory = get_session_factory(db)

    document_id = create_indexable_document(db)

    with pytest.raises(RuntimeError, match="Simulated embedding failure"):
        index_document(
            document_id=document_id,
            embedder=FailingEmbedder(),
            session_factory=factory,
            database_engine=db.get_bind(),
        )

    document = db.get(Document, document_id)

    assert document.extraction_status == "Ready"
    assert document.indexing_status == "Failed"
    assert document.status == "Failed"

    rows = get_embedding_rows(db, document_id)

    assert len(rows) == 0
