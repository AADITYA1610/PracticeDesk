
import json
import logging
import re
import math

import numpy as np

from sentence_transformers import SentenceTransformer
from sqlalchemy import select, and_

from backend.models import Document, DocumentChunk
from retrieval.indexer import embedding_table, MODEL_NAME


logger = logging.getLogger(__name__)

TOP_K_DEFAULT = 5
TOP_K_MAX = 10

# Ranking weights. Together they add up to 1.
VECTOR_WEIGHT = 0.65
KEYWORD_WEIGHT = 0.35

# BM25 parameters.
BM25_K1 = 1.5
BM25_B = 0.75

_embedding_model = None


def get_embedding_model():
    """Load the embedding model once and reuse it."""
    global _embedding_model

    if _embedding_model is None:
        logger.info("Loading search embedding model: %s", MODEL_NAME)
        _embedding_model = SentenceTransformer(MODEL_NAME)

    return _embedding_model


def generate_query_embedding(query: str):
    """Convert the query into a normalized vector."""
    model = get_embedding_model()

    vector = model.encode(
        [query],
        normalize_embeddings=True,
        show_progress_bar=False,
    )[0]

    return np.asarray(vector, dtype=np.float32)


def tokenize(text: str):
    """
    Convert text into searchable lowercase terms.

    Keeps identifiers such as invoice numbers and reference codes
    together while also allowing ordinary word matching.
    """
    return re.findall(r"[a-z0-9]+(?:[._/-][a-z0-9]+)*", text.lower())


def calculate_bm25_scores(query, documents):
    """
    Calculate BM25 relevance scores for a collection of passages.

    Each passage is treated as one searchable document.
    """
    query_terms = tokenize(query)
    tokenized_documents = [
        tokenize(document) for document in documents
    ]

    total_documents = len(tokenized_documents)

    if not query_terms or total_documents == 0:
        return [0.0] * total_documents

    document_lengths = [
        len(tokens) for tokens in tokenized_documents
    ]

    average_length = (
        sum(document_lengths) / total_documents
        if total_documents
        else 0
    )

    if average_length == 0:
        return [0.0] * total_documents

    # Calculate how many passages contain each term.
    document_frequency = {}

    for tokens in tokenized_documents:
        unique_terms = set(tokens)

        for term in unique_terms:
            document_frequency[term] = (
                document_frequency.get(term, 0) + 1
            )

    scores = []

    for tokens, document_length in zip(
        tokenized_documents,
        document_lengths,
    ):
        term_frequencies = {}

        for term in tokens:
            term_frequencies[term] = (
                term_frequencies.get(term, 0) + 1
            )

        score = 0.0

        for term in query_terms:
            frequency = term_frequencies.get(term, 0)

            if frequency == 0:
                continue

            doc_frequency = document_frequency.get(term, 0)

            # BM25 inverse document frequency.
            idf = math.log(
                1 + (
                    total_documents - doc_frequency + 0.5
                ) / (
                    doc_frequency + 0.5
                )
            )

            length_normalization = (
                frequency
                + BM25_K1 * (
                    1 - BM25_B
                    + BM25_B * document_length / average_length
                )
            )

            term_score = (
                idf
                * frequency
                * (BM25_K1 + 1)
                / length_normalization
            )

            score += term_score

        scores.append(float(score))

    return scores


def search_workspace(
    db,
    firm_id: int,
    client_id: int,
    query: str,
    top_k: int = TOP_K_DEFAULT,
    embedder=None,
):
    """
    Hybrid search over Ready documents in one authorised workspace.

    Combines:
    - Vector similarity for semantic relevance.
    - BM25 for exact keyword relevance.

    Results include document and page references.
    """

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty")

    query = query.strip()
    top_k = max(1, min(top_k, TOP_K_MAX))

    # Retrieve only documents belonging to this exact workspace.
    # Both document and embedding tenant IDs are checked.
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
        .where(
            and_(
                embedding_table.c.firm_id == firm_id,
                embedding_table.c.client_id == client_id,
                embedding_table.c.model_name == MODEL_NAME,
                Document.firm_id == firm_id,
                Document.client_id == client_id,
                Document.status == "Ready",
                Document.extraction_status == "Ready",
                Document.indexing_status == "Ready",
            )
        )
    )

    rows = db.execute(statement).mappings().all()

    if not rows:
        return []

    # Generate query embedding.
    if embedder is None:
        query_vector = generate_query_embedding(query)
    else:
        encoded = embedder.encode([query])
        query_vector = np.asarray(
            encoded[0],
            dtype=np.float32,
        )

    query_norm = np.linalg.norm(query_vector)

    if query_norm == 0:
        raise ValueError("Query embedding is invalid")

    query_vector = query_vector / query_norm

    # Calculate semantic similarity for every eligible passage.
    vector_scores = []
    valid_rows = []

    for row in rows:
        try:
            document_vector = np.asarray(
                json.loads(row["embedding"]),
                dtype=np.float32,
            )

            if document_vector.shape != query_vector.shape:
                logger.warning(
                    "Skipping incompatible embedding for chunk %s",
                    row["chunk_id"],
                )
                continue

            document_norm = np.linalg.norm(document_vector)

            if document_norm == 0:
                continue

            document_vector = document_vector / document_norm

            cosine_similarity = float(
                np.dot(query_vector, document_vector)
            )

            # Convert cosine similarity from [-1, 1] to [0, 1].
            semantic_score = (
                cosine_similarity + 1.0
            ) / 2.0

            vector_scores.append(semantic_score)
            valid_rows.append(row)

        except (ValueError, TypeError, json.JSONDecodeError):
            logger.warning(
                "Skipping invalid embedding for chunk %s",
                row["chunk_id"],
            )

    if not valid_rows:
        return []

    # Calculate BM25 keyword scores over the same eligible passages.
    keyword_scores = calculate_bm25_scores(
        query,
        [row["content"] for row in valid_rows],
    )

    # Normalize keyword scores to [0, 1].
    max_keyword_score = max(keyword_scores, default=0.0)

    if max_keyword_score > 0:
        normalized_keyword_scores = [
            score / max_keyword_score
            for score in keyword_scores
        ]
    else:
        normalized_keyword_scores = [
            0.0 for _ in keyword_scores
        ]

    results = []

    for row, vector_score, keyword_score in zip(
        valid_rows,
        vector_scores,
        normalized_keyword_scores,
    ):
        combined_score = (
            VECTOR_WEIGHT * vector_score
            + KEYWORD_WEIGHT * keyword_score
        )

        results.append({
            "document_id": row["document_id"],
            "filename": row["filename"],
            "chunk_id": row["chunk_id"],
            "page_number": row["page_number"],
            "content": row["content"],
            "similarity": float(combined_score),
            "vector_similarity": float(vector_score),
            "keyword_score": float(keyword_score),
        })

    results.sort(
        key=lambda item: item["similarity"],
        reverse=True,
    )

    return results[:top_k]
