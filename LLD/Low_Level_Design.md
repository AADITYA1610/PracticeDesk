# Practice Desk – Low-Level Design (LLD)

**Project:** Practice Desk – Document Intelligence for Accountants  
**Organization:** Unified Business Interface Private Limited  
**Document Type:** Low-Level Design  
**Version:** 1.0

---

## 1. Introduction

### 1.1 Purpose

This document describes the internal implementation of Practice Desk, including its database entities, REST API contracts, authorization mechanisms, document-processing lifecycle, indexing strategy, retrieval workflow, citation mapping and failure handling.

The document is intended to help developers understand, maintain and extend the application.

### 1.2 Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite, JavaScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| ORM | SQLAlchemy |
| Database | SQLite |
| Authentication | JWT |
| Password hashing | Argon2 |
| PDF extraction | PyMuPDF |
| OCR | Tesseract |
| Image processing | Pillow, OpenCV |
| Embeddings | Sentence Transformers |
| Embedding model | all-MiniLM-L6-v2 |
| Retrieval | Semantic search + BM25 |
| LLM | Groq GPT-OSS 20B |
| Testing | Pytest, HTTPX |

---

## 2. Project Structure

```text
PracticeDesk/
│
├── backend/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── dependencies.py
│   ├── security.py
│   ├── storage.py
│   └── rag_routes.py
│
├── processing/
│   ├── worker.py
│   └── invoice_extractor.py
│
├── retrieval/
│   ├── search.py
│   └── indexer.py
│
├── frontend/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── context/
│       └── services/
│
├── tests/
│   ├── test_rag.py
│   ├── test_groq_live.py
│   ├── test_real_invoice_fixtures.py
│   └── additional test modules
│
├── HLD/
├── LLD/
├── uploads/
├── requirements.txt
├── .env.example
└── README.md
```

The frontend and backend are maintained as separate application layers. Processing and indexing are independent background processes.

---

## 3. Database Design

### 3.1 Database Configuration

The prototype uses SQLite through SQLAlchemy.

Database configuration:

```python
DATABASE_URL = "sqlite:///./practicedesk.db"
```

SQLAlchemy provides database sessions through `SessionLocal` and the `get_db()` dependency.

The application initializes the ORM schema using `Base.metadata.create_all()`.

### 3.2 Entity Descriptions

#### Firm

Represents an independent accounting practice.

Important fields:

- `id`: Primary key.
- `name`: Firm name.
- `created_at`: Creation timestamp.

#### User

Stores registered application users.

Important fields:

- `id`: Primary key.
- `full_name`: User's name.
- `email`: Unique login email.
- `password_hash`: Argon2 password hash.
- `is_active`: Account status.

#### Membership

Connects users to firms.

Important fields:

- `id`: Primary key.
- `firm_id`: Associated firm.
- `user_id`: Associated user.
- `role`: Owner, admin, accountant or viewer.

A user can have memberships in multiple firms.

#### Client

Represents an individual client workspace.

Important fields:

- `id`: Primary key.
- `firm_id`: Parent firm.
- `name`: Client name.

Each client workspace belongs to exactly one firm.

#### ClientAssignment

Controls which firm members can access individual client workspaces.

Important fields:

- `id`: Primary key.
- `client_id`: Client workspace.
- `user_id`: Assigned user.

Owners and admins can access their firm's workspaces without individual assignments. Other members require explicit assignments.

#### FirmInvitation

Stores invitations to join an existing firm.

Important fields:

- `id`: Primary key.
- `firm_id`: Target firm.
- `email`: Invited email address.
- `role`: Assigned role.
- `token_hash`: SHA-256 hash of the invitation token.
- `expires_at`: Expiration timestamp.
- `used_at`: Consumption timestamp.
- `revoked_at`: Revocation timestamp.
- `created_by`: Inviting user.
- `created_at`: Creation timestamp.

Invitation codes are returned once and stored as hashes.

#### Document

Stores document metadata and processing state.

Important fields:

- `id`: Primary key.
- `firm_id`: Owning firm.
- `client_id`: Owning client.
- `uploaded_by`: Uploading user.
- `filename`: Original filename.
- `sha256`: Content checksum.
- `mime_type`: Validated file type.
- `size_bytes`: File size.
- `storage_path`: Server-side file location.
- `status`: Overall document status.
- `extraction_status`: Extraction state.
- `indexing_status`: Indexing state.
- `indexing_attempts`: Number of indexing attempts.
- `created_at`: Upload timestamp.

The combination of client workspace and SHA-256 checksum is used for duplicate detection.

#### ProcessingJob

Represents asynchronous document-processing work.

Important fields:

- `id`: Primary key.
- `document_id`: Associated document.
- `status`: Job state.
- `attempts`: Number of processing attempts.
- `created_at`: Creation timestamp.

#### DocumentPage

Stores page-level extracted content.

Important fields:

- `id`: Primary key.
- `document_id`: Parent document.
- `page_number`: One-based page number.
- `extracted_text`: Page transcription.
- `extraction_method`: Native extraction or OCR.
- `blocks_json`: Text blocks and bounding-box information.
- `warnings`: Extraction warnings.
- `created_at`: Creation timestamp.

#### DocumentChunk

Stores smaller searchable sections of extracted text.

Important fields:

- `id`: Primary key.
- `document_id`: Parent document.
- `page_number`: Source page.
- `chunk_index`: Position within the document.
- `content`: Extracted text segment.

Chunks preserve document and page references for retrieval and citations.

#### InvoiceExtraction

Stores structured invoice extraction output.

Important fields:

- `id`: Primary key.
- `document_id`: Unique associated document.
- `data_json`: Structured extraction payload.
- `created_at`: Extraction timestamp.

The JSON payload contains invoice fields, line items, flags, summaries and evidence references.

### 3.3 Entity Relationship Diagram

```mermaid
erDiagram
    FIRM ||--o{ MEMBERSHIP : has
    USER ||--o{ MEMBERSHIP : joins
    FIRM ||--o{ CLIENT : owns
    CLIENT ||--o{ CLIENT_ASSIGNMENT : has
    USER ||--o{ CLIENT_ASSIGNMENT : assigned
    FIRM ||--o{ FIRM_INVITATION : issues
    USER ||--o{ FIRM_INVITATION : creates
    CLIENT ||--o{ DOCUMENT : contains
    FIRM ||--o{ DOCUMENT : owns
    USER ||--o{ DOCUMENT : uploads
    DOCUMENT ||--o{ PROCESSING_JOB : generates
    DOCUMENT ||--o{ DOCUMENT_PAGE : extracts
    DOCUMENT ||--o{ DOCUMENT_CHUNK : splits
    DOCUMENT ||--o| INVOICE_EXTRACTION : produces
```

---

## 4. Authentication and Authorization

### 4.1 Registration

Registration supports two modes.

**Create a firm**

1. Validate user details.
2. Check whether the email already exists.
3. Hash the password using Argon2.
4. Create the user.
5. Create a new firm.
6. Create an owner membership.
7. Commit the transaction.
8. Return a JWT access token.

**Join an existing firm**

1. Validate user details.
2. Check whether the email already exists.
3. Hash the password.
4. Hash the supplied invitation code using SHA-256.
5. Locate an invitation matching the email.
6. Verify that the invitation has not expired, been used or revoked.
7. Create the membership using the invited role.
8. Mark the invitation as used.
9. Commit and return a JWT.

Firm-name matching is never used as proof of membership.

### 4.2 Login

1. Normalize the supplied email.
2. Retrieve the corresponding user.
3. Verify the supplied password against the Argon2 hash.
4. Reject inactive accounts.
5. Generate a signed JWT.
6. Return the access token.

### 4.3 JWT Authentication

Protected endpoints use the `get_current_user` dependency.

The token identifies the authenticated user. Firm and client authorization are evaluated separately.

### 4.4 Client Authorization

The `get_authorized_client()` dependency performs the following checks:

1. Verify firm membership.
2. Verify that the requested client belongs to that firm.
3. Allow owner/admin access.
4. For other roles, verify an explicit client assignment.
5. Deny unauthorized requests.

This prevents users from accessing documents by simply changing client or firm identifiers in API requests.

---

## 5. REST API Contracts

All protected endpoints require a valid bearer token.

### 5.1 Authentication APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Create a firm or join using an invitation |
| POST | `/auth/login` | Authenticate a user |
| GET | `/auth/me` | Retrieve current user |
| GET | `/auth/me/firms` | List firm memberships |

Registration request:

```json
{
  "full_name": "Example User",
  "email": "user@example.com",
  "password": "secure-password",
  "mode": "create",
  "firm_name": "Example Accounting"
}
```

Join request:

```json
{
  "full_name": "Example User",
  "email": "user@example.com",
  "password": "secure-password",
  "mode": "join",
  "invitation_code": "invitation-token"
}
```

### 5.2 Client Workspace APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/firms/{firm_id}/clients` | Create a client |
| GET | `/firms/{firm_id}/clients` | List accessible clients |
| POST | `/firms/{firm_id}/clients/{client_id}/assign` | Assign a member |
| GET | `/firms/{firm_id}/clients/{client_id}/access-check` | Verify client access |

Only owners and admins can create client workspaces and assign users.

### 5.3 Invitation and Member APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/firms/{firm_id}/invitations` | Create invitation |
| GET | `/firms/{firm_id}/invitations` | List active invitations |
| DELETE | `/firms/{firm_id}/invitations/{invitation_id}` | Revoke invitation |
| POST | `/firms/{firm_id}/members` | Add an existing registered member |
| GET | `/firms/{firm_id}/members` | List firm members |

Invitation roles are restricted to accountant and viewer.

### 5.4 Document APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/firms/{firm_id}/clients/{client_id}/documents` | Upload document |
| GET | `/firms/{firm_id}/clients/{client_id}/documents` | List documents |
| GET | `/firms/{firm_id}/clients/{client_id}/documents/{document_id}` | Retrieve document metadata |
| GET | `/firms/{firm_id}/clients/{client_id}/documents/{document_id}/pages/{page_number}` | Retrieve page evidence |
| GET | `/firms/{firm_id}/clients/{client_id}/documents/{document_id}/invoice` | Retrieve structured invoice data |

### 5.5 Search API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/firms/{firm_id}/clients/{client_id}/search` | Search authorized workspace documents |

Search request:

```json
{
  "query": "What is the invoice total?",
  "top_k": 5
}
```

Search results include:

- Document ID.
- Filename.
- Chunk ID.
- Page number.
- Extracted content.
- Combined similarity.
- Semantic similarity.
- Keyword score.
- Citation reference.

### 5.6 RAG APIs

The AI Assistant uses the RAG router included in the FastAPI application.

Its operations include:

- Accepting a natural-language question.
- Applying firm and client authorization.
- Retrieving relevant document evidence.
- Generating an answer or an insufficient-evidence response.
- Returning supporting citations.
- Reusing eligible cached results.

The exact route paths and request/response fields must be kept synchronized with the current `backend/rag_routes.py` implementation and its schemas.

---

## 6. Document Upload Implementation

### 6.1 Input Validation

The upload endpoint:

1. Verifies workspace authorization.
2. Extracts and normalizes the filename.
3. Reads the upload within the configured size limit.
4. Validates the file extension and content signature.
5. Calculates SHA-256.
6. Checks for an existing document with the same checksum in the workspace.

The current upload limit is 25 MB.

Supported formats:

- PDF
- PNG
- JPEG

### 6.2 Storage Path

Files are stored using a server-generated path:

```text
uploads/
  firm_{firm_id}/
    client_{client_id}/
      {sha256}{extension}
```

The original filename is retained as metadata.

### 6.3 Duplicate Handling

Duplicate detection uses:

```text
client_id + sha256
```

Consequently:

- Same bytes and same workspace: existing document is returned.
- Same filename but different bytes: a new document is created.
- Same bytes in a different workspace: a separate workspace-scoped record is permitted.

A database integrity check also handles simultaneous duplicate uploads.

### 6.4 Upload Response

A successful new upload returns:

```json
{
  "message": "Document uploaded and queued successfully",
  "duplicate": false,
  "document": {
    "id": 101,
    "firm_id": 1,
    "client_id": 2,
    "filename": "invoice.pdf",
    "mime_type": "application/pdf",
    "size_bytes": 125000,
    "status": "Queued",
    "extraction_status": "Pending",
    "indexing_status": "Pending",
    "created_at": "2026-12-17T10:00:00"
  },
  "job_id": 51
}
```

This response is illustrative. Actual identifiers and timestamps are generated by the application.

---

## 7. Document Processing Lifecycle

### 7.1 Job Creation

After successful validation and storage:

1. A Document record is created.
2. Its initial status is Queued.
3. Extraction and indexing statuses are Pending.
4. A ProcessingJob record is created.
5. The transaction is committed.
6. The API returns the document and job identifiers.

The API does not wait for OCR or embedding generation.

### 7.2 Worker Execution

The processing worker independently claims queued jobs.

The worker performs:

1. File retrieval from storage.
2. PDF or image extraction.
3. OCR where required.
4. Page transcription generation.
5. Bounding-box and warning storage.
6. Chunk generation.
7. Invoice detection and extraction.
8. Database persistence.
9. Extraction status update.

### 7.3 Extraction Methods

**Native PDF extraction**

PyMuPDF extracts selectable text and text block positions. Text is organized into reading order.

**Scanned PDF extraction**

The PDF page is rendered as an image and passed to Tesseract OCR.

**Image extraction**

Tesseract processes PNG and JPEG images and returns recognized text with positional information.

### 7.4 Chunking

Extracted page text is divided into chunks.

Current configuration:

| Parameter | Value |
|---|---:|
| Chunk size | 1,200 characters |
| Overlap | 150 characters |
| Chunk boundary | Within page |
| Page numbering | One-based |

Page boundaries are retained so search results can be traced back to the original source.

### 7.5 Retry and Recovery

The processing and indexing components use bounded retries.

Interrupted processing jobs can be recovered by the worker's recovery logic.

Indexing attempts are tracked separately. A failed indexing operation must not be treated as a completed searchable document.

The current implementation is designed for local prototype execution with independently running worker processes. Production deployment requires durable distributed queue infrastructure and coordinated worker recovery.

---

## 8. Embedding and Indexing

### 8.1 Embedding Generation

The indexer uses:

`sentence-transformers/all-MiniLM-L6-v2`

The model generates a 384-dimensional embedding for each document chunk.

### 8.2 Embedding Record

The embedding index stores:

- Document ID.
- Chunk ID.
- Firm ID.
- Client ID.
- Page number.
- Embedding vector.
- Model name.
- Creation timestamp.

The model name is retained so that embeddings generated using different models can be distinguished.

### 8.3 Indexing Workflow

1. Identify a document requiring indexing.
2. Claim it using a conditional database update.
3. Retrieve its searchable chunks.
4. Generate embeddings.
5. Store embedding records.
6. Update indexing status.
7. Mark the document Ready when the complete workflow succeeds.

Only completed, eligible documents are included in normal retrieval.

---

## 9. Hybrid Search Implementation

### 9.1 Semantic Search

The query is converted into an embedding using the same embedding model.

Cosine similarity is calculated between the query vector and document chunk vectors.

### 9.2 Keyword Search

BM25 calculates keyword relevance using the indexed chunk text.

This improves retrieval for exact terms, identifiers and clause-specific language.

### 9.3 Score Combination

The current ranking strategy is:

```text
Final Score =
    0.65 × Semantic Similarity
  + 0.35 × Normalized BM25 Score
```

The combined results are ranked and limited to the requested top-k value.

The search request allows a top-k value between 1 and 10.

### 9.4 Search Authorization

The retrieval query filters on:

- Firm ID.
- Client ID.
- Document status.
- Extraction status.
- Indexing status.
- Embedding model.

This ensures that retrieval operates only on eligible documents within the authorized workspace.

---

## 10. RAG and Answer Generation

### 10.1 Request Processing

The RAG workflow performs:

1. Validate the authenticated user.
2. Verify firm membership and client assignment.
3. Validate the question and selected document scope.
4. Retrieve relevant document passages.
5. Prepare bounded evidence context.
6. Generate an answer using the configured LLM where applicable.
7. Validate the result.
8. Attach backend-generated citation references.
9. Return the response.

### 10.2 LLM Configuration

The prototype uses the Groq OpenAI-compatible API.

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

The API key remains on the backend and must never be exposed to the frontend or committed to source control.

### 10.3 Structured Invoice Answers

Invoice questions can use the structured InvoiceExtraction record.

This avoids relying exclusively on generative output for values such as invoice totals, invoice numbers and dates.

The structured response includes field-level evidence and line-item information.

### 10.4 Insufficient Evidence

When the available evidence does not establish an answer, the assistant returns an insufficient-evidence response.

The application distinguishes between:

- Retrieved context.
- Evidence supporting an answer.
- Citations associated with a supported answer.

The LLM must not invent missing supplier, manufacturer, GSTIN or contractual information.

### 10.5 Fallback Behaviour

If the external LLM provider is unavailable or fails to return a usable answer, the system can use its extractive answer path where applicable.

This allows supported document evidence to remain useful even during an external provider outage.

---

## 11. Citation Mapping

### 11.1 Citation Structure

Each search result retains:

- Document ID.
- Filename.
- Page number.
- Evidence excerpt.
- Authorized page endpoint.

### 11.2 Citation Endpoint

The page evidence endpoint follows:

```text
/firms/{firm_id}/clients/{client_id}
/documents/{document_id}/pages/{page_number}
```

The page number starts at 1.

### 11.3 Citation Security

Opening a citation triggers backend authorization checks.

The backend verifies:

1. User authentication.
2. Firm membership.
3. Client assignment or administrative role.
4. Document ownership by the selected firm and client.
5. Document extraction readiness.
6. Page existence.

A citation URL is not a substitute for access control.

---

## 12. Cache Design

### 12.1 Purpose

Caching avoids repeating eligible retrieval and answer-generation work for repeated queries.

### 12.2 Cache Scope

Cache identity includes relevant contextual information such as:

- Firm and client scope.
- Authenticated user or applicable authorization scope.
- Query.
- Document selection/filter.
- Model and prompt version.
- Corpus or index fingerprint.

### 12.3 Invalidation

Cached results must not be reused when the underlying searchable corpus or relevant configuration changes.

Invalidation or bypass conditions include:

- A new document becoming indexed.
- Document readiness changes.
- Document selection changes.
- Retrieval configuration changes.
- Embedding model changes.
- LLM model changes.
- Prompt version changes.

Cache reuse and fresh computation are tested through automated RAG tests.

---

## 13. Error Handling

| Condition | Expected behaviour |
|---|---|
| Unsupported file type | Reject upload |
| Oversized file | Reject upload |
| Invalid file signature | Reject upload |
| Duplicate content | Return existing document |
| Corrupted PDF | Mark processing failure |
| OCR failure | Record extraction failure or warning |
| Embedding failure | Retry indexing within configured limit |
| Unauthorized client access | Return HTTP 403 |
| Missing document | Return HTTP 404 |
| Invalid page number | Return HTTP 400 |
| LLM provider unavailable | Use eligible extractive fallback |
| Insufficient evidence | Return abstention |
| Database unavailable | Return service error |

---

## 14. Testing Strategy

The project uses Pytest and HTTPX for automated testing.

Test categories include:

### 14.1 Authentication and Authorization

- User registration.
- Firm membership.
- Invitation creation and consumption.
- Invalid or expired invitations.
- Unassigned same-firm member access denial.
- Cross-firm access denial.

### 14.2 Document Processing

- Selectable PDF extraction.
- Scanned PDF OCR.
- Image extraction.
- Corrupted file handling.
- Duplicate upload detection.
- Worker recovery.
- Failure isolation.

### 14.3 Invoice Extraction

- Vendor extraction.
- Invoice number extraction.
- Date and currency extraction.
- Line-item extraction.
- Total validation.
- Evidence mapping.
- Workspace authorization.

### 14.4 Retrieval and RAG

- Semantic retrieval.
- Keyword retrieval.
- Workspace-scoped retrieval.
- Long-document questions.
- Citation correctness.
- Insufficient-evidence handling.
- Cache reuse.
- Cache invalidation.
- LLM fallback.

### 14.5 Live Provider Integration

An optional live test verifies that the configured Groq API key and model can produce a usable response.

The live test is separate from mocked regression tests because it depends on external API availability and account quota.

---

## 15. Known Implementation Boundaries

The current application is a prototype and has the following operational boundaries:

- SQLite is used instead of a distributed production database.
- Local filesystem storage is used instead of object storage.
- Background workers are separate processes rather than a managed distributed queue.
- OCR and embedding generation are performed using local dependencies.
- LLM answer generation depends on the external Groq API.
- Production-scale load and concurrency have not been established through a full load test.

These boundaries are documented to distinguish implemented functionality from proposed production improvements.

---

## 16. Conclusion

The low-level design describes how Practice Desk implements its core workflows.

The application combines tenant-aware authentication, document upload, asynchronous extraction, structured invoice processing, hybrid retrieval and LLM-assisted question answering.

Document and page identifiers are retained throughout processing so that extracted information and AI responses can be traced back to their original sources.

The separation between API requests, processing workers and indexing workers supports reliable document handling while keeping the user-facing application responsive.

**End of Low-Level Design.**