# Practice Desk – High-Level Design (HLD)

**Project:** Practice Desk – Document Intelligence for Accountants  
**Organization:** Unified Business Interface Private Limited  
**Document Type:** High-Level Design  
**Version:** 1.0

---

## 1. Introduction

### 1.1 Purpose

Practice Desk is a multi-tenant document intelligence platform designed for accounting practices. It allows accounting firms to manage client workspaces, upload financial and business documents, extract structured information, and ask natural-language questions using evidence-backed AI responses.

The platform aims to reduce manual document review while ensuring that information belonging to different firms and clients remains isolated.

### 1.2 Objectives

The primary objectives are:

- Provide secure registration and authentication for accounting firms.
- Allow firms to create client workspaces and manage team access.
- Support PDF, PNG and JPEG document uploads.
- Extract text, tables and invoice information from uploaded documents.
- Process documents asynchronously.
- Support semantic and keyword-based document retrieval.
- Generate evidence-backed answers using an LLM.
- Provide page-level citations for extracted information and AI responses.
- Prevent unauthorized access across firms and client workspaces.

---

## 2. System Architecture

### 2.1 Architecture Overview

Practice Desk follows a modular client-server architecture.

The frontend communicates with a FastAPI backend through REST APIs. The backend handles authentication, authorization, document management, extraction coordination and retrieval requests.

Document extraction and indexing run as independent background processes so that users do not have to wait for lengthy processing operations.

The system uses SQLite for the current prototype, local file storage for uploaded documents, and a local embedding index for semantic retrieval.

### 2.2 Architecture Diagram

```mermaid
flowchart TB
    U[Accountants and Firm Users]

    subgraph Frontend
        UI[React + Vite Dashboard]
        AUTHUI[Authentication]
        DOCUI[Document Management]
        AIUI[AI Assistant]
        TEAMUI[Team Management]
    end

    subgraph Backend
        API[FastAPI REST API]
        SEC[Authentication and Authorization]
        DOC[Document Management]
        RAG[Retrieval and RAG Service]
        INV[Invoice Extraction API]
    end

    subgraph Processing
        QUEUE[Processing Jobs]
        WORKER[Document Processing Worker]
        OCR[PyMuPDF and Tesseract OCR]
        CHUNK[Page Storage and Chunking]
        INDEXER[Embedding Indexer]
    end

    subgraph Storage
        DB[(SQLite Database)]
        FILES[(Local Document Storage)]
        EMB[(Embedding Index)]
        CACHE[Scoped Response Cache]
    end

    LLM[Groq API - GPT-OSS 20B]

    U --> UI
    UI --> AUTHUI
    UI --> DOCUI
    UI --> AIUI
    UI --> TEAMUI

    AUTHUI --> API
    DOCUI --> API
    AIUI --> API
    TEAMUI --> API

    API --> SEC
    API --> DOC
    API --> RAG
    API --> INV

    SEC --> DB
    DOC --> DB
    DOC --> FILES
    DOC --> QUEUE

    QUEUE --> WORKER
    WORKER --> OCR
    OCR --> CHUNK
    CHUNK --> DB
    CHUNK --> INDEXER
    INDEXER --> EMB
    INDEXER --> DB

    RAG --> DB
    RAG --> EMB
    RAG --> CACHE
    RAG --> LLM
    LLM --> RAG

    RAG --> API
    API --> UI
```

---

## 3. Major System Components

### 3.1 Frontend

**Technology:** React, Vite, JavaScript and Tailwind CSS.

The frontend provides the user-facing dashboard.

Major modules:

- **Authentication:** Registration, login and firm joining through invitations.
- **Overview:** Displays firm information, client workspaces and document statistics.
- **Documents:** Uploads documents, displays processing status and provides access to extracted content.
- **AI Assistant:** Allows users to ask questions about documents and inspect supporting citations.
- **Team Management:** Allows authorized firm administrators to invite members and manage client assignments.

The frontend does not independently decide whether a user is authorized to access a document. All access decisions are enforced by the backend.

### 3.2 Backend API

**Technology:** Python and FastAPI.

The backend is responsible for:

- Authentication and JWT validation.
- Firm membership verification.
- Client workspace authorization.
- Document upload and metadata management.
- Background processing coordination.
- Invoice extraction access.
- Search and retrieval requests.
- AI response generation and citation delivery.

The API acts as the central authorization boundary between users and application data.

### 3.3 Authentication and Authorization

The application uses:

- JWT-based authentication.
- Password hashing using Argon2.
- Firm membership and role-based access.
- Client assignment checks.

Supported roles include owner, admin, accountant and viewer.

Owners and administrators can access their firm's client workspaces. Other members require an explicit client assignment.

Firm membership is established through registration or an owner-approved invitation. Matching a firm name does not automatically grant access.

### 3.4 Document Processing Worker

The processing worker handles document extraction asynchronously.

Its responsibilities include:

- Claiming queued processing jobs.
- Extracting selectable PDF text.
- Applying OCR to scanned pages and images.
- Preserving page order and text block coordinates.
- Recording extraction warnings.
- Creating page-level transcription records.
- Splitting extracted text into searchable chunks.
- Extracting structured invoice information.
- Updating processing states.

The worker is independent of the frontend request lifecycle.

### 3.5 Retrieval and Indexing

The indexing service converts document chunks into numerical embeddings.

**Embedding model:** `sentence-transformers/all-MiniLM-L6-v2`

The retrieval pipeline combines:

- Semantic similarity using vector embeddings.
- Keyword relevance using BM25.
- A weighted hybrid ranking strategy.

The current implementation uses a weighted combination of 65% semantic similarity and 35% keyword relevance.

Only documents that have completed extraction and indexing successfully are eligible for normal document search.

### 3.6 AI Answer Generation

The RAG service retrieves relevant passages and prepares evidence for answer generation.

**LLM provider:** Groq  
**Model:** `openai/gpt-oss-20b`

The LLM receives retrieved evidence rather than unrestricted access to the complete document collection.

The backend remains responsible for:

- Selecting authorized evidence.
- Limiting context to relevant passages.
- Constructing source citations.
- Handling insufficient evidence.
- Falling back to extractive answers when the LLM provider is unavailable.

The model does not independently create document permissions or citation references.

### 3.7 Storage

The current prototype uses:

| Storage requirement | Implementation |
|---|---|
| Application records | SQLite |
| Uploaded documents | Local filesystem |
| Extracted pages | SQLite |
| Document chunks | SQLite |
| Invoice extraction | SQLite |
| Embeddings | Local embedding index |
| Response reuse | Scoped application cache |

The production architecture can replace these components with managed infrastructure without changing the overall application responsibilities.

---

## 4. Multi-Tenant Architecture and Data Isolation

### 4.1 Tenant Structure

The application follows a hierarchical tenant model:

```text
Firm
 ├── Members
 ├── Client Workspace A
 │    ├── Documents
 │    ├── Extracted Pages
 │    ├── Invoice Data
 │    └── Searchable Chunks
 │
 └── Client Workspace B
      ├── Documents
      ├── Extracted Pages
      ├── Invoice Data
      └── Searchable Chunks
```

Each client workspace belongs to one firm.

### 4.2 Isolation Strategy

Every document and searchable record is associated with its firm and client identifiers.

The backend checks:

1. Whether the user is authenticated.
2. Whether the user belongs to the requested firm.
3. Whether the requested client belongs to that firm.
4. Whether the user's role permits access to that client.
5. Whether the requested document belongs to the authorized workspace.

These checks apply to document operations, extraction access and retrieval requests.

The system does not rely on frontend workspace selection as an authorization mechanism.

### 4.3 Chat Context Isolation

When a user switches client workspaces, subsequent retrieval requests are scoped to the newly selected firm and client.

The retrieval layer does not search across unrelated client workspaces.

Response caching also uses workspace-related scope information to prevent a cached response from being reused across unauthorized contexts.

---

## 5. Document Upload and Processing Workflow

### 5.1 Upload Workflow

1. An authenticated user selects a client workspace.
2. The frontend submits the document to the backend.
3. The backend validates file type, signature and size.
4. The document is associated with the authorized firm and client.
5. A SHA-256 checksum is calculated.
6. Duplicate content within the workspace is detected.
7. The document is stored.
8. A processing job is created.
9. The backend returns a document identifier and initial status.
10. The background worker processes the document.

### 5.2 Processing Workflow

```mermaid
flowchart TD
    A[Document Uploaded] --> B[Validate File]
    B --> C{Valid?}
    C -->|No| F[Reject Upload]
    C -->|Yes| D[Check Workspace Duplicate]
    D --> E{Duplicate?}
    E -->|Yes| G[Return Existing Document]
    E -->|No| H[Store Document and Create Job]
    H --> I[Queued]
    I --> J[Processing]
    J --> K[Extract Text and OCR]
    K --> L{Extraction Successful?}
    L -->|No| M[Extraction Failed]
    L -->|Yes| N[Save Pages and Chunks]
    N --> O[Invoice Extraction]
    O --> P[Mark Extraction Ready]
    P --> Q[Index Document]
    Q --> R{Indexing Successful?}
    R -->|No| S[Retry or Mark Indexing Failed]
    R -->|Yes| T[Mark Document Ready]
```

### 5.3 Processing States

The application tracks:

- Queued
- Processing
- Ready
- Failed

Extraction and indexing also maintain separate statuses.

A document is searchable only when its extraction and indexing are complete.

### 5.4 Duplicate Handling

SHA-256 checksums identify identical file contents within a client workspace.

The same file uploaded again does not create another searchable document.

A different file with the same filename is treated as a separate document when its content differs.

### 5.5 Failure Recovery

The worker uses bounded retry behaviour.

The current indexing worker supports a limited retry count rather than an infinite retry loop.

Failed documents do not prevent other jobs from being processed.

Interrupted processing and indexing states have recovery logic. The current prototype uses local database and filesystem persistence.

---

## 6. Document Extraction and Evidence Traceability

### 6.1 Extraction Strategy

The system uses different extraction approaches depending on document characteristics.

**Selectable-text PDFs**

PyMuPDF extracts text blocks and their positions, with text ordering applied to support reading order.

**Scanned PDFs**

Pages are rendered as images and processed using Tesseract OCR.

**PNG and JPEG images**

Tesseract OCR extracts text and associated bounding boxes.

### 6.2 Structured Invoice Extraction

The invoice extraction component identifies:

- Vendor
- Invoice number
- Invoice date
- Currency
- Line-item description
- Quantity
- Unit price
- Line-item amount
- Invoice total

Missing values are not automatically treated as zero.

Validation flags can identify ambiguous values and discrepancies.

### 6.3 Evidence Mapping

Extracted page records retain:

- Document identifier.
- One-based page number.
- Extracted text.
- Extraction method.
- Text block coordinates.
- Extraction warnings.

Invoice fields and line items retain source evidence so that users can inspect the original document.

Search results retain document and page references for citation navigation.

---

## 7. Search and Retrieval Architecture

### 7.1 Retrieval Process

1. The user selects a client workspace.
2. The backend validates firm membership and client access.
3. The query is validated.
4. Eligible Ready documents are selected.
5. Semantic embeddings are generated for the query.
6. Semantic and keyword scores are calculated.
7. Results are combined and ranked.
8. Relevant passages are selected.
9. Evidence is passed to the answer-generation component.
10. The response is returned with source citations.

### 7.2 Hybrid Search

The prototype combines semantic and keyword scores:

**Combined score = 0.65 × semantic score + 0.35 × keyword score**

Semantic retrieval helps identify conceptually related passages, while keyword retrieval helps locate exact terms, identifiers and clause language.

### 7.3 Long-Document Retrieval

Documents are divided into chunks while retaining page references.

This allows the system to retrieve specific clauses from long agreements without sending the complete document as context for every question.

### 7.4 No-Answer Behaviour

When retrieved evidence does not sufficiently support an answer, the system returns an insufficient-evidence response rather than inventing facts.

Retrieved context and supporting citations are treated as separate concepts.

---

## 8. Caching Architecture

The application reuses eligible retrieval and response-generation work to reduce repeated computation.

Cache scope includes relevant firm and client context, query parameters and model-related information.

The cache implementation considers:

- Firm and client scope.
- Query and document filters.
- Retrieval configuration.
- Model and prompt version.
- Corpus/index state.

Cache reuse must not allow results to cross tenant boundaries.

### 8.1 Cache Invalidation

Cached evidence must be bypassed or invalidated when relevant inputs change, including:

- A document becoming newly indexed.
- Changes to searchable document state.
- Changes to query filters.
- Changes to the embedding or answer-generation model.
- Changes to the prompt version.

The cache has bounded lifetime and size controls.

---

## 9. Production Scalability Design

### 9.1 Design Assumptions

The following are planning assumptions for a future production deployment, not measured prototype capacity.

| Metric | Planning assumption |
|---|---:|
| Registered accountants | 5,000 |
| Concurrent active users | 500 |
| Average new documents per day | 5,000 |
| Average pages per document | 10 |
| Daily incoming pages | 50,000 |
| Average queries per user per day | 10 |
| Daily queries | 50,000 |

Actual capacity would be established through load testing and production monitoring.

### 9.2 Components to Scale Independently

**Frontend**

Deploy multiple stateless frontend instances behind a CDN.

**API service**

Run multiple FastAPI instances behind a load balancer.

**Database**

Move from SQLite to managed PostgreSQL with connection pooling, backups and read replicas where appropriate.

**Document storage**

Use object storage for uploaded documents, with access-controlled object references.

**Processing workers**

Run multiple independent workers for OCR and extraction.

**Indexing workers**

Scale embedding generation separately from OCR processing.

**Retrieval**

Scale search infrastructure independently as query traffic increases.

### 9.3 Queue and Backlog Monitoring

Production monitoring should track:

- Number of queued jobs.
- Oldest queued job age.
- Processing duration.
- Extraction failure rate.
- Indexing failure rate.
- Retry count.
- Worker availability.
- Average and percentile query latency.
- Search result quality.
- LLM request latency and failure rate.

An increasing queue age or job backlog indicates that additional processing capacity may be required.

### 9.4 Fair Resource Allocation

To prevent one busy firm from consuming all processing resources:

- Apply per-firm upload and processing limits.
- Limit concurrent OCR jobs per firm.
- Use fair scheduling across firms.
- Apply maximum document size and page limits.
- Separate OCR and indexing worker pools.
- Introduce queue prioritization where required.

### 9.5 Dependency Failure Handling

If OCR is unavailable, jobs should remain recoverable and report an extraction failure or retry state.

If the embedding model or indexing service is unavailable, documents should not be marked searchable.

If the LLM provider is unavailable, the application can use its extractive fallback where appropriate.

External API requests should use timeouts, bounded retries and failure monitoring.

---

## 10. Storage and Cost Trade-offs

| Component | Prototype choice | Production option |
|---|---|---|
| Relational database | SQLite | PostgreSQL |
| File storage | Local filesystem | Object storage |
| Embedding model | Local MiniLM | Managed or scalable embedding service |
| Vector storage | Local embedding table | pgvector or vector database |
| OCR | Local Tesseract | Scalable OCR workers or managed OCR |
| LLM | Groq API | Managed LLM provider with usage controls |
| Background processing | Independent workers | Distributed queue and worker pools |

The prototype uses relatively inexpensive local components to keep development and demonstration accessible.

Production infrastructure should be selected according to throughput, availability, storage requirements and operational cost.

---

## 11. Security Considerations

The system follows these security principles:

- Passwords are stored as hashes.
- JWT secrets are kept in environment configuration.
- External API credentials remain server-side.
- Firm and client authorization is checked on the backend.
- Document access is restricted to authorized workspaces.
- Uploaded file types and signatures are validated.
- File size limits are enforced.
- Duplicate detection is workspace-scoped.
- Retrieved document content is treated as untrusted data.
- Citation links must pass the same authorization checks as document access.
- Secrets and confidential documents must not be committed to public source control.

---

## 12. Limitations and Future Improvements

The current implementation is a working prototype rather than a production-scale deployment.

Potential improvements include:

1. Replace SQLite with managed PostgreSQL.
2. Move document storage to private object storage.
3. Introduce a distributed job queue.
4. Add per-firm queue quotas and fair scheduling.
5. Improve extraction of complex tables and handwritten annotations.
6. Introduce richer evaluation of retrieval relevance and citation precision.
7. Add production observability and alerting.
8. Add load testing and capacity validation.
9. Introduce managed backups and disaster recovery.
10. Add stronger operational controls for external AI provider availability and cost.

---

## 13. Conclusion

Practice Desk provides an end-to-end document intelligence workflow for accounting practices.

Its architecture separates user interaction, API authorization, document processing, indexing and AI-assisted retrieval.

The prototype demonstrates asynchronous document handling, structured invoice extraction, hybrid retrieval, evidence-backed answers and tenant-aware access controls.

The proposed production architecture provides a path toward supporting thousands of accountants while maintaining document isolation, processing reliability and controlled infrastructure costs.

**End of High-Level Design.**