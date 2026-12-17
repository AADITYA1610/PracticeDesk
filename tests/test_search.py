
import json

import numpy as np
import pytest

from sqlalchemy import insert

from backend.models import Document, DocumentChunk
from retrieval.indexer import (
    MODEL_NAME,
    embedding_table,
    initialize_index_table,
)
from retrieval.search import search_workspace
from tests.test_indexing import create_indexable_document


class FakeEmbedder:
    """Deterministic embeddings for fast, repeatable search tests."""

    def encode(self, texts, **kwargs):
        return np.array([[1.0, 0.0, 0.0]], dtype=np.float32)


def prepare_document(db):
    """Create a test document and prepare it for searching."""

    create_indexable_document(db)

    document = (
        db.query(Document)
        .order_by(Document.id.desc())
        .first()
    )

    document.status = "Ready"
    document.extraction_status = "Ready"
    document.indexing_status = "Ready"

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_index)
        .all()
    )

    assert len(chunks) >= 2, "Test document should contain at least two chunks"

    chunks[0].content = "Invoice number: INV-2026-104"
    chunks[1].content = "Payment terms: net 30 days"

    db.commit()

    return document, chunks


def add_test_embeddings(db, document, chunks):
    """Insert deterministic embeddings for the document's chunks."""

    initialize_index_table(db.get_bind())

    rows = []

    for index, chunk in enumerate(chunks):
        vector = (
            [1.0, 0.0, 0.0]
            if index == 0
            else [0.0, 1.0, 0.0]
        )

        rows.append({
            "document_id": document.id,
            "chunk_id": chunk.id,
            "firm_id": document.firm_id,
            "client_id": document.client_id,
            "page_number": chunk.page_number,
            "embedding": json.dumps(vector),
            "model_name": MODEL_NAME,
        })

    db.execute(insert(embedding_table), rows)
    db.commit()


def test_hybrid_search_combines_semantic_and_keyword_scores(test_environment):
    client, db = test_environment

    document, chunks = prepare_document(db)
    add_test_embeddings(db, document, chunks)

    results = search_workspace(
        db=db,
        firm_id=document.firm_id,
        client_id=document.client_id,
        query="INV-2026-104",
        top_k=5,
        embedder=FakeEmbedder(),
    )

    assert len(results) == 2

    # Exact invoice-number match should rank above the unrelated passage.
    assert results[0]["chunk_id"] == chunks[0].id
    assert results[0]["keyword_score"] > results[1]["keyword_score"]

    # Both scoring components should be present.
    assert "vector_similarity" in results[0]
    assert "similarity" in results[0]


def test_search_never_returns_another_workspace_documents(test_environment):
    client, db = test_environment

    first_document, first_chunks = prepare_document(db)
    add_test_embeddings(db, first_document, first_chunks)

    second_document, second_chunks = prepare_document(db)
    add_test_embeddings(db, second_document, second_chunks)

    results = search_workspace(
        db=db,
        firm_id=first_document.firm_id,
        client_id=first_document.client_id,
        query="invoice number",
        top_k=10,
        embedder=FakeEmbedder(),
    )

    returned_document_ids = {
        result["document_id"] for result in results
    }

    assert first_document.id in returned_document_ids
    assert second_document.id not in returned_document_ids


def test_search_excludes_documents_that_are_not_ready(test_environment):
    client, db = test_environment

    document, chunks = prepare_document(db)
    add_test_embeddings(db, document, chunks)

    # Simulate a document whose indexing is still in progress.
    document.indexing_status = "Processing"
    document.status = "Processing"
    db.commit()

    results = search_workspace(
        db=db,
        firm_id=document.firm_id,
        client_id=document.client_id,
        query="invoice number",
        top_k=5,
        embedder=FakeEmbedder(),
    )

    assert results == []
