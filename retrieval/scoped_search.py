
import json
import logging

import numpy as np
from sqlalchemy import select, and_

from backend.models import Document, DocumentChunk
from retrieval.indexer import embedding_table, MODEL_NAME
from retrieval.search import (
    calculate_bm25_scores,
    generate_query_embedding,
)

logger = logging.getLogger(__name__)

VECTOR_WEIGHT = 0.65
KEYWORD_WEIGHT = 0.35


def search_scoped(
    db,
    firm_id: int,
    client_id: int,
    query: str,
    top_k: int = 5,
    document_id: int | None = None,
):
    """
    Hybrid search restricted to one authorized workspace.

    If document_id is supplied, retrieval is restricted to that
    specific document before semantic and keyword ranking.
    """

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty")

    query = query.strip()
    top_k = max(1, min(int(top_k), 10))

    filters = [
        embedding_table.c.firm_id == firm_id,
        embedding_table.c.client_id == client_id,
        embedding_table.c.model_name == MODEL_NAME,
        Document.firm_id == firm_id,
        Document.client_id == client_id,
        Document.status == "Ready",
        Document.extraction_status == "Ready",
        Document.indexing_status == "Ready",
    ]

    if document_id is not None:
        filters.extend([
            embedding_table.c.document_id == document_id,
            Document.id == document_id,
        ])

    statement = (
        select(
            embedding_table.c.document_id,
            embedding_table.c.chunk_id,
            embedding_table.c.page_number,
            embedding_table.c.embedding,
            Document.filename,
            DocumentChunk.content,
        )
        .join(
            Document,
            Document.id == embedding_table.c.document_id,
        )
        .join(
            DocumentChunk,
            DocumentChunk.id == embedding_table.c.chunk_id,
        )
        .where(and_(*filters))
    )

    rows = db.execute(statement).mappings().all()

    if not rows:
        return []

    query_vector = np.asarray(
        generate_query_embedding(query),
        dtype=np.float32,
    )

    query_norm = np.linalg.norm(query_vector)

    if query_norm == 0:
        raise ValueError("Query embedding is invalid")

    query_vector = query_vector / query_norm

    valid_rows = []
    vector_scores = []

    for row in rows:
        try:
            vector = np.asarray(
                json.loads(row["embedding"]),
                dtype=np.float32,
            )

            if vector.shape != query_vector.shape:
                continue

            norm = np.linalg.norm(vector)

            if norm == 0:
                continue

            vector = vector / norm

            cosine = float(np.dot(query_vector, vector))
            semantic_score = (cosine + 1.0) / 2.0

            valid_rows.append(row)
            vector_scores.append(semantic_score)

        except (ValueError, TypeError, json.JSONDecodeError):
            logger.warning(
                "Invalid embedding skipped for chunk %s",
                row["chunk_id"],
            )

    if not valid_rows:
        return []

    keyword_scores = calculate_bm25_scores(
        query,
        [row["content"] for row in valid_rows],
    )

    max_keyword = max(keyword_scores, default=0.0)

    normalized_keywords = (
        [score / max_keyword for score in keyword_scores]
        if max_keyword > 0
        else [0.0] * len(keyword_scores)
    )

    results = []

    for row, vector_score, keyword_score in zip(
        valid_rows,
        vector_scores,
        normalized_keywords,
    ):
        combined = (
            VECTOR_WEIGHT * vector_score
            + KEYWORD_WEIGHT * keyword_score
        )

        results.append({
            "document_id": row["document_id"],
            "filename": row["filename"],
            "chunk_id": row["chunk_id"],
            "page_number": row["page_number"],
            "content": row["content"],
            "similarity": float(combined),
            "vector_similarity": float(vector_score),
            "keyword_score": float(keyword_score),
        })

    results.sort(
        key=lambda item: item["similarity"],
        reverse=True,
    )

    return results[:top_k]
