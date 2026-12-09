# Financial Research Copilot

A local RAG application for asking citation-backed questions about financial PDFs.
It extracts selected PDF pages, splits them into chunks, generates OpenAI
embeddings, stores vectors in Qdrant, and produces answers from the retrieved
passages.

## Current features

- Upload complete PDFs or select an optional page range
- Validate PDF structure and reject truncated uploads
- Extract text with page metadata
- Create overlapping text chunks
- Generate OpenAI embeddings in batches
- Persist vectors and source metadata in Qdrant
- Combine semantic and BM25 retrieval with reciprocal-rank fusion and reranking
- Track ingestion jobs as queued, processing, ready, or failed
- Recover interrupted jobs from SQLite after restart
- Delete or reprocess indexed documents
- Retrieve relevant passages for a question
- Generate answers using the configured OpenAI chat model
- Display document/page citations
- Select one ready document or search all indexed documents

## Architecture

```text
Browser
  |
  +-- PDF upload ---------------------------------------------+
  |                                                           |
  v                                                           v
FastAPI upload endpoint                              FastAPI query endpoint
  |                                                           |
  v                                                           v
PDF extraction -> chunking -> OpenAI embeddings        Question embeddings
                                |                             |
                                v                             v
                          Qdrant vector store <------ semantic retrieval
                                                              |
                                                              v
                                                       OpenAI chat model
                                                              |
                                                              v
                                                  answer + source citations
```

## Requirements

- Windows with PowerShell
- Python 3.11 or newer
- Docker Desktop
- Docker Compose
- An OpenAI API key

## Project structure

```text
financial_research_llm/
|-- backend/
|   |-- app/
|   |   |-- api/routes/       # Health, document, and query APIs
|   |   |-- core/             # Application configuration
|   |   |-- embeddings/       # OpenAI embedding client
|   |   |-- ingestion/        # PDF extraction, chunking, and pipeline
|   |   |-- llm/              # OpenAI answer generation
|   |   |-- schemas/          # API data models
|   |   `-- services/         # Qdrant, jobs, and research orchestration
|   |-- tests/                # Focused ingestion and retrieval tests
|   `-- requirements.txt
|-- frontend/
|   |-- index.html
|   `-- app.js
|-- data/
|   |-- raw/                  # Uploaded PDFs, grouped by document ID
|   |-- jobs/                 # Legacy jobs migrated automatically
|   `-- processed/
|-- compose.yaml
`-- read.md
```

## Setup

Open PowerShell in the repository root. If you are currently in its parent
directory, enter the project folder using its local name:

```powershell
cd financial_research_llm
```

The remaining commands intentionally use paths relative to that folder.

### 1. Create and activate the virtual environment

If `.venv` does not already exist:

```powershell
py -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activation script:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Install Python dependencies

```powershell
python -m pip install -r backend\app\requirements.txt
```

### 3. Configure the environment

Copy the example configuration:

```powershell
Copy-Item backend\app\.env.example backend\app\.env
```

Open `backend\app\.env` locally and set at least:

```dotenv
OPENAI_API_KEY=your-real-key
OPENAI_MODEL=your-chat-model
```

For local-only development, `APP_API_KEY` can remain blank. Without a key, the
API accepts document and query requests only from loopback clients. If the
backend may be reached from Docker or another network host, set a strong
`APP_API_KEY` and send it using the `X-API-Key` request header.

The following defaults can remain unchanged for local development:

```dotenv
APP_NAME=Financial Research Copilot
QDRANT_HOST=localhost
QDRANT_PORT=6333
COLLECTION_NAME=financial_docs
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
```

Important:

- Never commit `.env`.
- Never put the real API key in `.env.example`, frontend code, tests, or logs.
- If the embedding model or dimensions change, recreate the Qdrant collection
  before uploading documents. Existing vectors cannot use a different dimension.

## Start the application

The default Compose configuration starts only Qdrant. The FastAPI application
continues to run locally and uses the host Windows trust/configuration.

### Start Qdrant

```powershell
docker compose up -d qdrant
```

Qdrant ports are bound to `127.0.0.1`, so they are not reachable from other
machines by default.

Verify it:

```powershell
docker compose ps
Invoke-RestMethod http://localhost:6333/readyz
```

The Qdrant dashboard is available at:

```text
http://localhost:6333/dashboard
```

### Start FastAPI locally

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app `
  --app-dir backend `
  --host 127.0.0.1 `
  --port 8000 `
  --reload
```

Open the application:

```text
http://127.0.0.1:8000/
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

## Optional: run the entire application in Docker

The repository includes an annotated `Dockerfile`, and `compose.yaml` contains a
fully commented `backend` service. These files are retained as a learning
reference while the backend continues to run locally by default.

To enable the full-container setup:

1. Open `compose.yaml`.
2. Uncomment the entire `backend` block and its indented fields.
3. Build and start the services:

```powershell
docker compose up --build -d
```

4. Stop the local Uvicorn process first if it is already using port `8000`.
5. Open `http://127.0.0.1:8000/`.

The Compose file explains each backend setting inline. The `Dockerfile`
explains how the Python base image, dependency layer, source copies, port, and
startup command work.

Security notes:

- `.dockerignore` prevents `.env`, `.venv`, runtime data, and repository
  metadata from being copied into the image.
- The commented Compose service reads `backend\app\.env` at runtime through
  `env_file`; the file is not baked into the image.
- Container networking uses `QDRANT_HOST=qdrant`, while local Python continues
  to use `QDRANT_HOST=localhost`.

## Process a PDF

1. Open the application in the browser.
2. Select a text-based PDF.
3. Optionally enter:
   - **Start page** to begin processing at that PDF page.
   - **End page** to stop processing at that PDF page.
4. Leave both fields blank to process the complete PDF.
5. Click **Upload and process**.
6. Wait until the document status becomes `ready`.

The selected page numbers refer to the uploaded PDF. If only one boundary is
provided, processing starts at the beginning or continues to the end as
appropriate.

Only text-based PDFs are currently supported. A scanned image-only PDF requires
OCR before it can be ingested.

## Ask a question

1. Choose a ready document from the **Document** selector, or select all ready
   documents.
2. Enter a question.
3. Click **Ask question**.
4. Review the generated answer and the cited passages.

Example questions:

```text
What are the main risks described in this document?
Summarize the discussion of interest-rate risk.
What factors affected revenue during the reporting period?
```

The answer is generated only from retrieved passages. If no sufficiently
relevant passages are found, the application reports that it cannot answer
from the indexed material.

## Useful API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Verify FastAPI can reach Qdrant |
| POST | `/documents` | Upload and process a PDF |
| GET | `/documents` | List document jobs |
| GET | `/documents/{document_id}` | Get a document's current status |
| POST | `/query` | Ask a question against indexed passages |

Example upload request:

```powershell
curl.exe -X POST http://127.0.0.1:8000/documents `
  -F "file=@.\path\to\report.pdf;type=application/pdf" `
  -F "page_start=10" `
  -F "page_end=25"
```

Example query request:

```powershell
Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/query `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"question":"Summarize the selected pages."}'
```

## Run tests

From the repository root:

```powershell
$env:PYTHONPATH = "$PWD\backend"
python -m unittest discover -s backend\tests -v
```

Tests mock OpenAI so running them does not consume API credits.

## Stop the application

Stop the FastAPI development server with `Ctrl+C`.

Stop Qdrant while preserving indexed data:

```powershell
docker compose down
```

To remove Qdrant's stored vectors as well:

```powershell
docker compose down -v
```

Warning: `-v` deletes the persistent Qdrant volume.

## Troubleshooting

### Qdrant is unavailable

Confirm Docker Desktop is running:

```powershell
docker compose ps
docker compose up -d qdrant
```

Then verify:

```powershell
Invoke-RestMethod http://localhost:6333/readyz
```

### Upload reports that the PDF is truncated

Download or export the PDF again and verify it opens in a PDF viewer. The file
must contain a complete PDF ending with the required EOF structure.

### No extractable text was found

The PDF may be image-only or encrypted. Convert it to text-based PDF, decrypt
it if you have authorization, or add an OCR stage.

### The question cannot be answered

Check that:

1. The document status is `ready`.
2. Qdrant is running.
3. The selected OpenAI chat and embedding models exist for the API key.
4. `OPENAI_API_KEY` and `OPENAI_MODEL` are configured in `.env`.
5. The terminal log for the FastAPI process shows the detailed server-side error.

Do not put the API key into the browser or frontend JavaScript.

## Current limitations and next improvements

- OCR is not implemented for scanned PDFs.
- Answers are not streamed yet.
- Authentication and public-deployment security are not implemented.
- Evaluation datasets and automated quality metrics are not implemented yet.

The next development priorities are evaluation, streaming answers, conversation
history, authentication, and production monitoring.
