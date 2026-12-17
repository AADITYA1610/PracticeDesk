# Practice Desk
### Document Intelligence for Accountants

Practice Desk is a multi-tenant document intelligence platform designed for accounting practices. It allows firms to manage client workspaces, upload documents, extract structured invoice information, search documents and ask natural-language questions using evidence-backed AI responses.

The system combines asynchronous document processing, OCR, hybrid retrieval and LLM-powered question answering while enforcing firm-level and client-level access control.

## Key Features

### Firm and Client Management
- Create an accounting firm and register its owner.
- Invite users to an existing firm using secure invitation codes.
- Create multiple client workspaces.
- Assign accountants to specific client workspaces.
- Enforce firm membership and client assignment checks on the backend.

### Document Processing
- Upload PDF, PNG and JPEG documents.
- Support selectable-text and scanned PDFs.
- Extract text using PyMuPDF.
- Apply Tesseract OCR to scanned pages and images.
- Preserve page numbers, text blocks and bounding-box information.
- Process documents asynchronously.
- Track processing and indexing states.
- Detect duplicate file content within a client workspace.

### Invoice Intelligence
Extract structured invoice information:
- Vendor
- Invoice number
- Invoice date
- Currency
- Line-item descriptions
- Quantities
- Unit prices
- Line-item amounts
- Invoice total

Missing values remain distinct from zero. Extraction evidence and validation flags are retained.

### AI Assistant
- Ask questions about a selected document or workspace.
- Search using semantic and keyword-based retrieval.
- Generate evidence-grounded answers using Groq.
- Display source citations with document and page references.
- Abstain when available evidence is insufficient.
- Use an extractive fallback when the LLM provider is unavailable.
- Preserve workspace scope during retrieval and caching.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, JavaScript |
| Backend | Python, FastAPI |
| ORM | SQLAlchemy |
| Database | SQLite |
| Authentication | JWT, Argon2 |
| PDF extraction | PyMuPDF |
| OCR | Tesseract |
| Image processing | Pillow, OpenCV |
| Embedding model | Sentence Transformers |
| Retrieval | Semantic search + BM25 |
| LLM provider | Groq |
| LLM model | `openai/gpt-oss-20b` |
| Testing | Pytest, HTTPX |

## Architecture

The application consists of four independently running processes during local development:

1. FastAPI backend – handles authentication, authorization and API requests.
2. Document processing worker – extracts text, performs OCR and extracts invoice data.
3. Indexing worker – generates embeddings and indexes searchable document chunks.
4. React frontend – provides the user interface.

SQLite stores application records. Uploaded documents are stored in the local filesystem.

See:
- `HLD/High_Level_Design.md`
- `LLD/Low_Level_Design.md`

## Prerequisites

Install the following before running the application:

- Python 3.12 or compatible version.
- Node.js and npm.
- Git.
- Tesseract OCR.
- Internet access for downloading the embedding model and communicating with Groq.

### Tesseract OCR

Install Tesseract OCR for your operating system.

On Windows, the commonly used installation directory is:

`C:\Program Files\Tesseract-OCR`

Ensure Tesseract is available through PATH or configured for the Python Tesseract installation.

Verify installation:

```powershell
tesseract --version
```

The English language data should be available.

## Local Installation

### 1. Clone the repository

```bash
git clone https://github.com/AADITYA1610/PracticeDesk.git
cd PracticeDesk
```

### 2. Create a Python virtual environment

Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use the appropriate execution policy for your environment or activate the environment through your IDE.

### 3. Install Python dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy the example configuration:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the values.

```env
SECRET_KEY=replace-with-a-long-random-secret
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=openai/gpt-oss-20b
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
```

Generate a secure secret key:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use the generated value for `SECRET_KEY`.

The Groq API key is optional for local development if the extractive fallback is sufficient. Configure a valid key to enable LLM-generated answers.

Never commit `.env` or expose API credentials in the frontend.

### 5. Install frontend dependencies

Open another terminal:

```powershell
cd frontend
npm install
```

## Running the Application

The prototype uses separate processes. Start each process in its own terminal from the project root, except for the frontend.

### Terminal 1 – Backend API

```powershell
uvicorn backend.main:app --reload --port 8000
```

API base address:

`http://localhost:8000`

Interactive API documentation:

`http://localhost:8000/docs`

Health endpoint:

`http://localhost:8000/health`

### Terminal 2 – Document Processing Worker

```powershell
python -m processing.worker
```

This worker processes queued documents, performs extraction and OCR, stores page content and creates structured invoice records.

### Terminal 3 – Embedding Indexer

```powershell
python -m retrieval.indexer
```

The first execution may download the Sentence Transformers embedding model. The model is reused from the local cache in subsequent executions.

### Terminal 4 – Frontend

```powershell
cd frontend
npm run dev
```

Open the local URL printed by Vite, normally:

`http://localhost:5173`

The frontend uses the configured `/api` request path. Ensure the Vite development proxy is configured to forward API requests to the backend on port 8000.

## Typical User Workflow

1. Register a new firm or join an existing firm using an invitation.
2. Log in to the dashboard.
3. Create or select a client workspace.
4. Upload PDF, PNG or JPEG documents.
5. Monitor processing and indexing status.
6. Inspect extracted page content and invoice information.
7. Open the AI Assistant.
8. Ask questions about the selected workspace.
9. Inspect the supporting document and page citations.

## Processing States

The application tracks overall document state and separate extraction and indexing states.

Typical states include:

- Queued
- Processing
- Ready
- Failed

A document becomes searchable only after the required extraction and indexing work has completed successfully.

## API Overview

All protected endpoints require a bearer token.

### Authentication

| Method | Endpoint |
|---|---|
| POST | `/auth/register` |
| POST | `/auth/login` |
| GET | `/auth/me` |
| GET | `/auth/me/firms` |

### Client and Team Management

| Method | Endpoint |
|---|---|
| POST | `/firms/{firm_id}/clients` |
| GET | `/firms/{firm_id}/clients` |
| POST | `/firms/{firm_id}/clients/{client_id}/assign` |
| POST | `/firms/{firm_id}/invitations` |
| GET | `/firms/{firm_id}/invitations` |
| DELETE | `/firms/{firm_id}/invitations/{invitation_id}` |
| GET | `/firms/{firm_id}/members` |

### Documents and Search

| Method | Endpoint |
|---|---|
| POST | `/firms/{firm_id}/clients/{client_id}/documents` |
| GET | `/firms/{firm_id}/clients/{client_id}/documents` |
| GET | `/firms/{firm_id}/clients/{client_id}/documents/{document_id}` |
| GET | `/firms/{firm_id}/clients/{client_id}/documents/{document_id}/pages/{page_number}` |
| GET | `/firms/{firm_id}/clients/{client_id}/documents/{document_id}/invoice` |
| POST | `/firms/{firm_id}/clients/{client_id}/search` |
| POST | `/firms/{firm_id}/clients/{client_id}/ask` |

For complete request and response schemas, use the FastAPI interactive documentation at `/docs`.

## Testing

Run the automated test suite from the project root:

```powershell
python -m pytest -v -p no:cacheprovider
```

Run the optional live Groq integration test separately:

```powershell
python -m pytest -v -s tests/test_groq_live.py
```

The live test requires a configured `GROQ_API_KEY` and makes an actual external API request.

The automated suite covers areas including:

- Authentication and authorization.
- Firm and client isolation.
- Invitation workflows.
- Document upload and duplicate detection.
- PDF extraction and OCR.
- Processing and indexing lifecycle.
- Invoice extraction and evidence mapping.
- Hybrid search.
- RAG answers and abstention.
- Citation authorization.
- Cache reuse and invalidation.
- Groq provider configuration and fallback.

Test results should be regenerated from the final submitted commit.

## Security Notes

- Passwords are stored as Argon2 hashes.
- Authentication uses signed JWT access tokens.
- Invitation tokens are stored as SHA-256 hashes.
- Firm and client permissions are enforced by backend dependencies.
- Uploaded documents are stored using server-generated paths.
- File extension, signature and size are validated.
- LLM credentials remain server-side.
- `.env`, local databases, uploads and virtual environments must not be committed.
- Document content is treated as untrusted input during AI answer generation.

## Limitations

Practice Desk is a working prototype. The following production improvements remain relevant:

- Replace SQLite with managed PostgreSQL.
- Replace local file storage with private object storage.
- Introduce a distributed job queue.
- Add production monitoring and alerting.
- Perform load testing and validate capacity assumptions.
- Improve handling of complex handwriting and difficult document layouts.
- Add managed backup and disaster-recovery procedures.

The production-scale architecture and proposed improvements are documented in the HLD.

## External Services

Practice Desk uses Groq for optional LLM answer generation through its OpenAI-compatible API.

The application uses the open-source Sentence Transformers model `all-MiniLM-L6-v2` locally for embeddings.

The first model download requires internet access. Subsequent use can rely on the local model cache.

## Repository

GitHub: https://github.com/AADITYA1610/PracticeDesk

**Project:** Practice Desk – Document Intelligence for Accountants  
**Organization:** Unified Business Interface Private Limited

