
import json
import logging
import os
import time

from datetime import datetime
from pathlib import Path

from sentence_transformers import SentenceTransformer
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    delete,
    insert,
    select,
    update,
    inspect,
    text,
)

from backend.database import Base, engine, SessionLocal
from backend.models import Document, DocumentChunk


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL",
    "sentence-transformers/all-MiniLM-L6-v2"
)

BATCH_SIZE = 32
POLL_INTERVAL = 3
MAX_RETRIES = 3

# This table is defined separately so we do not have to modify
# the existing models.py file.
embedding_table = Table(
    "document_embeddings",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "document_id",
        Integer,
        ForeignKey("documents.id"),
        nullable=False
    ),
    Column(
        "chunk_id",
        Integer,
        ForeignKey("document_chunks.id"),
        nullable=False
    ),
    Column("firm_id", Integer, nullable=False),
    Column("client_id", Integer, nullable=False),
    Column("page_number", Integer, nullable=False),
    Column("embedding", Text, nullable=False),
    Column("model_name", String(200), nullable=False),
    Column("created_at", DateTime, default=datetime.utcnow),
    UniqueConstraint("chunk_id", name="uq_embedding_chunk"),
)

Index(
    "ix_embedding_workspace",
    embedding_table.c.firm_id,
    embedding_table.c.client_id
)


def initialize_index_table(database_engine=engine):
    """Create index storage and apply the small additive SQLite migration."""
    # create_all does not add columns to an existing SQLite table. Keep this
    # additive migration here so existing local databases remain usable.
    inspector = inspect(database_engine)
    if inspector.has_table("documents"):
        columns = {column["name"] for column in inspector.get_columns("documents")}
        if "indexing_attempts" not in columns:
            with database_engine.begin() as connection:
                connection.execute(text(
                    "ALTER TABLE documents ADD COLUMN indexing_attempts INTEGER NOT NULL DEFAULT 0"
                ))

    embedding_table.create(bind=database_engine, checkfirst=True)


class EmbeddingGenerator:
    """Loads the embedding model once and reuses it."""

    def __init__(self, model_name=MODEL_NAME):
        logger.info("Loading embedding model: %s", model_name)
        self.model = SentenceTransformer(model_name)
        logger.info("Embedding model loaded successfully.")

    def encode(self, texts):
        return self.model.encode(
            texts,
            batch_size=BATCH_SIZE,
            normalize_embeddings=True,
            show_progress_bar=False
        )


def recover_interrupted_indexing(session_factory=SessionLocal):
    """
    Requeue documents left in Processing after an unexpected shutdown.
    This prototype assumes a single indexer process.
    """
    db = session_factory()

    try:
        documents = db.query(Document).filter(
            Document.extraction_status == "Ready",
            Document.indexing_status == "Processing"
        ).all()

        for document in documents:
            if (document.indexing_attempts or 0) < MAX_RETRIES:
                document.indexing_status = "Pending"
                document.status = "Processing"
            else:
                document.indexing_status = "Failed"
                document.status = "Failed"

        db.commit()

        if documents:
            logger.info(
                "Recovered %s interrupted indexing documents.",
                len(documents)
            )

    finally:
        db.close()


def claim_next_document(session_factory=SessionLocal):
    """Claim one extracted document awaiting indexing."""
    db = session_factory()

    try:
        candidate_id = db.query(Document.id).filter(
            Document.extraction_status == "Ready",
            Document.indexing_status == "Pending",
            Document.indexing_attempts < MAX_RETRIES,
        ).order_by(Document.created_at.asc(), Document.id.asc()).limit(1).scalar()

        if candidate_id is None:
            return None

        claimed = db.execute(
            update(Document)
            .where(
                Document.id == candidate_id,
                Document.extraction_status == "Ready",
                Document.indexing_status == "Pending",
                Document.indexing_attempts < MAX_RETRIES,
            )
            .values(
                indexing_status="Processing",
                status="Processing",
                indexing_attempts=Document.indexing_attempts + 1,
            )
        )

        if claimed.rowcount != 1:
            db.rollback()
            return None

        db.commit()
        return candidate_id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def index_document(
    document_id,
    embedder,
    session_factory=SessionLocal,
    database_engine=engine
):
    """Generate and persist embeddings for one document."""

    db = session_factory()

    try:
        document = db.query(Document).filter(
            Document.id == document_id
        ).first()

        if not document:
            raise ValueError("Document not found")

        if document.extraction_status != "Ready":
            raise ValueError("Document extraction is not Ready")

        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).order_by(
            DocumentChunk.page_number,
            DocumentChunk.chunk_index
        ).all()

        if not chunks:
            raise ValueError("No extracted text chunks found")

        texts = [chunk.content for chunk in chunks]
        vectors = embedder.encode(texts)

        if len(vectors) != len(chunks):
            raise ValueError("Embedding count does not match chunk count")

        rows = []

        for chunk, vector in zip(chunks, vectors):
            rows.append({
                "document_id": document.id,
                "chunk_id": chunk.id,
                "firm_id": document.firm_id,
                "client_id": document.client_id,
                "page_number": chunk.page_number,
                "embedding": json.dumps(
                    vector.tolist()
                    if hasattr(vector, "tolist")
                    else list(vector)
                ),
                "model_name": MODEL_NAME,
                "created_at": datetime.utcnow()
            })

        # Replace old embeddings only after new embeddings are ready.
        with database_engine.begin() as connection:
            connection.execute(
                delete(embedding_table).where(
                    embedding_table.c.document_id == document_id
                )
            )
            connection.execute(insert(embedding_table), rows)

        db.expire_all()

        document = db.query(Document).filter(
            Document.id == document_id
        ).first()

        document.indexing_status = "Ready"
        document.status = "Ready"
        db.commit()

        logger.info(
            "Indexed document %s: %s chunks",
            document_id,
            len(chunks)
        )

        return len(chunks)

    except Exception:
        db.rollback()

        # Preserve successful extraction status.
        document = db.query(Document).filter(
            Document.id == document_id
        ).first()

        if document:
            # Keep direct index_document() calls deterministic. The queue
            # processor below decides whether this failure should be retried.
            document.indexing_status = "Failed"
            document.status = "Failed"
            db.commit()

        logger.exception("Indexing failed for document %s", document_id)
        raise

    finally:
        db.close()


def process_next_document(
    embedder,
    session_factory=SessionLocal,
    database_engine=engine
):
    """Claim and index the next available document."""

    document_id = claim_next_document(session_factory)

    if document_id is None:
        return False

    try:
        index_document(
            document_id=document_id,
            embedder=embedder,
            session_factory=session_factory,
            database_engine=database_engine
        )
    except Exception:
        # Retry only through the queue processor. Extraction remains Ready;
        # search continues to exclude the document until indexing succeeds.
        db = session_factory()
        try:
            document = db.query(Document).filter(
                Document.id == document_id
            ).first()
            if document and (document.indexing_attempts or 0) < MAX_RETRIES:
                document.indexing_status = "Pending"
                document.status = "Processing"
            elif document:
                document.indexing_status = "Failed"
                document.status = "Failed"
            db.commit()
        finally:
            db.close()
        return True

    return True


def main():
    initialize_index_table()
    recover_interrupted_indexing()

    embedder = EmbeddingGenerator()

    logger.info("Practice Desk indexing worker started.")

    while True:
        try:
            processed = process_next_document(embedder)

            if not processed:
                time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Indexing worker stopped.")
            break

        except Exception:
            logger.exception("Unexpected indexing worker error.")
            time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
