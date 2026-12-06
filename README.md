# Contract AI Assistant

Enterprise-ready AI assistant for contract review built with Python, FastAPI, LangGraph,
LangChain, OpenAI GPT-5, Ollama, ChromaDB, PostgreSQL, Redis/RQ, Streamlit, and Docker.

## Capabilities

- PDF ingestion with embedded text extraction and OCR fallback for scanned pages.
- Deterministic clause segmentation and clause type classification.
- Optional GPT-5 or Ollama clause refinement through structured output.
- Agentic LangGraph workflows for ingestion, metadata, retrieval, risk, compliance,
  negotiation, comparison, and Q&A.
- Metadata-aware ChromaDB vector indexing for contract-aware Q&A.
- Contract-level legal due-diligence checklist with evidence, severity, recommendations,
  and reviewer dispositions. Findings are decision support, not legal advice.
- Downloadable per-contract PDF review report combining saved diligence findings, obligations,
  and deterministic risk/compliance checks.
- Obligation extraction and cross-contract obligation register with categories, responsible
  party, trigger, explicit due dates, recurrence, owner, status, confidence, and source text.
- Portfolio natural-language Q&A over recorded obligations, with source snippets and
  optional Ollama/OpenAI summarization.
- Local deterministic embeddings by default, with optional OpenAI embeddings.
- Ollama-first local AI analysis, with optional GPT-5 through OpenAI.
- Bearer-token API authentication, rate limiting, request IDs, JSON production logs,
  Prometheus-style `/metrics`, and audit events.
- PostgreSQL metadata storage with Alembic migrations; JSON storage remains available for
  local fallback.
- Redis/RQ background ingestion jobs with inline local fallback.
- Streamlit web UI for uploading, reviewing, comparing, and asking about contracts.
- React web UI for contract portfolio operations, served separately from the API.
- Rule-based offline analysis path for tests and local development.
- Docker and docker-compose deployment assets.
- CI for lint, tests, Docker build, dependency audit, and secret scanning.

## Architecture

```text
app/
  api/          FastAPI routes and dependency wiring
  core/         settings, logging, application errors
  graphs/       LangGraph workflow orchestration
  schemas/      Pydantic request and response models
  services/     PDF, clause parsing, GPT-5, comparison, risk rules
  storage/      JSON/Postgres metadata stores and ChromaDB vector repository
  ui/           Streamlit app and FastAPI client
frontend/       React + TypeScript workspace UI and production container
infra/azure/    Azure Container Apps Bicep starter
  workers/      RQ background task entrypoints
alembic/        PostgreSQL migration scripts
tests/          offline unit tests
```

## Quickstart

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

By default the app uses local embeddings and Ollama for LLM analysis:

```bash
ollama pull llama3.1:8b
```

Then run:

```bash
uvicorn app.main:app --reload
```

In another terminal, run the Streamlit UI:

```bash
streamlit run app/ui/streamlit_app.py
```

Open the main UI at `http://localhost:8501`.
The React workspace is available at `http://localhost:3000` when running Docker Compose.
In local development, start it from a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Enter the FastAPI base URL and bearer token in the connection
panel. The token is held in browser memory only; it is not embedded in the compiled JavaScript
or persisted in browser storage.

By default, `EMBEDDING_PROVIDER=local`, so uploads, clause review, rule-based risk analysis,
clause comparison, and excerpt-based Q&A can run without OpenAI credits. Set
`LLM_PROVIDER=openai` and `EMBEDDING_PROVIDER=openai` when you want GPT-5 and OpenAI embeddings.
The React header and Streamlit sidebar include an AI provider selector for Ollama, OpenAI,
Anthropic Claude, Google Gemini, Azure OpenAI, Groq, Mistral, Cohere, Amazon Bedrock,
DeepSeek, xAI Grok, and OpenRouter. Hosted provider credentials and default model IDs are
configured in the API `.env`; Streamlit also allows a per-session model/deployment ID override.
Provider availability, account access, and usage charges are controlled by each provider.
Scanned pages use local Tesseract OCR when OCR is enabled. Docker images include the OCR
executable; local Windows installs need Tesseract available on `PATH`. Tune `OCR_DPI`, or turn
off fallback with `OCR_ENABLED=false` if uploads are all digitally generated PDFs.

Local development uses `STORAGE_BACKEND=json`, `JOB_BACKEND=inline`, and `AUTH_ENABLED=false`
unless you change `.env`. For a public or enterprise deployment, set `AUTH_ENABLED=true` and
provide `API_AUTH_TOKEN`.

The Swagger API console is also available at `http://localhost:8000/docs` for testing raw API
requests.

On Windows PowerShell, you can run both apps without activating the virtual environment:

```powershell
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --reload
& ".\.venv\Scripts\python.exe" -m streamlit run app/ui/streamlit_app.py
```

## Docker

```bash
cp .env.example .env
docker compose up --build
```

The Streamlit UI will be available at `http://localhost:8501`.

The FastAPI backend will be available at `http://localhost:8000`, with API docs at
`http://localhost:8000/docs`.

Docker Compose runs six services:

- `postgres` on port `5432`
- `redis` on port `6379`
- `contract-ai-assistant-api` on port `8000`
- `contract-ai-assistant-worker` for Redis/RQ background jobs
- `contract-ai-assistant-ui` on port `8501`
- `contract-ai-assistant-web` on port `3000`

Compose overrides the app to use `STORAGE_BACKEND=postgres` and `JOB_BACKEND=rq`. If
`AUTH_ENABLED=true`, set `API_AUTH_TOKEN` in `.env`; Streamlit reads the same token through
`STREAMLIT_API_TOKEN`.

## API Examples

Upload and index a PDF:

```bash
curl -X POST "http://localhost:8000/contracts/upload?use_ai=false&contract_type=MSA" \
  -F "file=@sample-contract.pdf"
```

Queue a background upload:

```bash
curl -X POST "http://localhost:8000/contracts/upload-async?use_ai=false" \
  -F "file=@sample-contract.pdf"
```

Check a job:

```bash
curl "http://localhost:8000/jobs/{job_id}"
```

List extracted clauses:

```bash
curl "http://localhost:8000/contracts/{contract_id}/clauses"
```

Analyze risks with GPT-5:

```bash
curl -X POST "http://localhost:8000/contracts/{contract_id}/risks" \
  -H "Content-Type: application/json" \
  -d '{"use_llm": true}'
```

Compare clauses:

```bash
curl -X POST "http://localhost:8000/compare" \
  -H "Content-Type: application/json" \
  -d '{
    "source_clause": {"title": "Liability Cap", "text": "Each party liability is capped at fees paid in the prior twelve months."},
    "counterparty_clause": {"title": "Liability", "text": "Supplier liability is unlimited for all claims."},
    "preferred_position": "Mutual cap at twelve months fees.",
    "use_llm": true
  }'
```

Ask a contract question:

```bash
curl -X POST "http://localhost:8000/contracts/{contract_id}/ask" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is the liability cap?",
    "top_k": 5,
    "metadata_filters": {"contract_type": "MSA"}
  }'
```

List all contracts and filter obligations across the portfolio:

```bash
curl "http://localhost:8000/contracts"
curl "http://localhost:8000/obligations?category=renewal&status=open"
```

Get a contract's due-diligence checklist and save a reviewer decision:

```bash
curl "http://localhost:8000/contracts/{contract_id}/due-diligence"
curl -X PATCH "http://localhost:8000/contracts/{contract_id}/due-diligence/{finding_id}" \
  -H "Content-Type: application/json" \
  -d '{"reviewer_status":"needs_follow_up","reviewer_note":"Confirm governing law with counsel."}'
```

Download a PDF report with saved diligence findings, obligations, and rule-based risks:

```bash
curl -L "http://localhost:8000/contracts/{contract_id}/report" \
  -H "Authorization: Bearer $API_AUTH_TOKEN" \
  -o contract-review.pdf
```

Ask a natural-language question across the obligation register:

```bash
curl -X POST "http://localhost:8000/portfolio/ask" \
  -H "Content-Type: application/json" \
  -d '{"question":"Which suppliers have annual renewal obligations?","use_llm":false}'
```

The Streamlit **Due diligence** tab presents checklist findings and review controls. The
**Obligations** tab shows a filterable register for all stored contracts. **Portfolio Q&A**
searches that register and returns supporting clause excerpts; enable AI summarization to
use the currently selected Ollama/OpenAI provider. Dates are only populated when explicitly
identified in clause text; relative triggers such as "within 30 days" are retained as text
instead of being converted into an assumed calendar date. Review extracted records before
using them operationally.

When auth is enabled, include:

```bash
-H "Authorization: Bearer <API_AUTH_TOKEN>"
```

## Testing

```bash
python -m pytest
ruff check .
```

The unit tests avoid live OpenAI and ChromaDB calls by using deterministic fakes.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | Use `production` for deployed services. |
| `AUTH_ENABLED` | `false` | Require bearer tokens for all endpoints except `/health`. |
| `API_AUTH_TOKEN` | empty | Shared bearer token for API access. Required when auth is enabled in production. |
| `RATE_LIMIT_PER_MINUTE` | `60` | In-memory per-client route limit. Set `0` to disable. |
| `LLM_PROVIDER` | `ollama` | Use `ollama` locally or `openai` for GPT-5. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL for local runs. |
| `OLLAMA_CHAT_MODEL` | `llama3.1:8b` | Ollama chat model used for AI analysis. |
| `OPENAI_API_KEY` | empty | Required only for GPT-5 analysis and OpenAI embeddings. |
| `OPENAI_MODEL` | `gpt-5` | Chat model used by LangChain. |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-large` | Embedding model used for ChromaDB indexing. |
| `EMBEDDING_PROVIDER` | `local` | Use `local` without OpenAI credits or `openai` for OpenAI embeddings. |
| `LOCAL_EMBEDDING_DIMENSIONS` | `384` | Vector size for local deterministic embeddings. |
| `CHROMA_PERSIST_DIRECTORY` | `data/chroma` | Local ChromaDB persistence path. |
| `CONTRACTS_DIRECTORY` | `data/contracts` | JSON metadata and extracted clause storage. |
| `UPLOADS_DIRECTORY` | `data/uploads` | Uploaded PDF storage path. |
| `STORAGE_BACKEND` | `json` | Use `json` locally or `postgres` for production metadata. |
| `DATABASE_URL` | `sqlite:///data/contracts.db` | SQLAlchemy database URL. Compose uses PostgreSQL. |
| `DATABASE_AUTO_CREATE` | `true` | Create SQL tables on startup for local/Compose runs. |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis URL for RQ jobs. |
| `JOB_BACKEND` | `inline` | Use `inline` local background tasks or `rq` Redis-backed jobs. |
| `RQ_QUEUE_NAME` | `contract-ai-assistant` | RQ queue name. |
| `MAX_UPLOAD_MB` | `25` | Upload size limit. |
| `ALLOWED_PDF_CONTENT_TYPES` | PDF MIME list | Accepted upload MIME types. |
| `STREAMLIT_API_BASE_URL` | `http://localhost:8000` | FastAPI URL used by Streamlit. |
| `STREAMLIT_API_TOKEN` | empty | Bearer token sent by Streamlit when API auth is enabled. |

## Database Migrations

Alembic migration files are included for the PostgreSQL metadata layer:

```bash
alembic upgrade head
```

After pulling an update that adds a migration, run `alembic upgrade head` before starting
the API/worker against an existing PostgreSQL database. In particular, the obligation and
due-diligence features require migration `0002_obligations_due_diligence`.

For local Docker Compose demos, `DATABASE_AUTO_CREATE=true` creates the tables automatically.
Use Alembic-managed migrations for shared or production databases.

## Codespaces

In GitHub Codespaces:

```bash
pip install -r requirements-dev.txt
cp .env.example .env
```

Run the API in one terminal:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run Streamlit in another terminal if you want that UI:

```bash
python -m streamlit run app/ui/streamlit_app.py --server.address 0.0.0.0 --server.port 8501
```

Run the React UI in another terminal:

```bash
cd frontend && npm run dev -- --port 3000
```

Forward ports `8000`, `8501`, and `3000`; for React development, run `cd frontend && npm install && npm run dev -- --port 3000`. In the React connection panel, use the forwarded HTTPS URL for port 8000, not `localhost`, and enter the API bearer token if authentication is enabled. Swagger is for API testing; Streamlit and React are user interfaces.

For Codespaces, the forwarded React origin is different from `localhost:3000`. Start the API
with that origin allowed (restart the API after changing this value):

```bash
export ALLOWED_ORIGINS="https://${CODESPACE_NAME}-3000.app.github.dev,http://localhost:3000"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

If the forwarded URL format differs for your Codespace, use the exact port-3000 origin shown
by the Ports panel. Do not make the API port public just to bypass CORS.

## React workspace

The React app in `frontend/` is an additional portfolio interface for contracts, due diligence,
obligations, contract Q&A, portfolio Q&A, risk analysis, clause comparison, and PDF ingestion.
It calls the existing FastAPI endpoints directly. For authenticated use, enter the API bearer
token after opening the app; do not put it in a `VITE_*` variable because Vite variables are
compiled into browser-visible JavaScript.

### AI provider setup

Copy the relevant credentials into the API `.env` (not the React frontend):

- OpenAI: `OPENAI_API_KEY` and optional `OPENAI_MODEL` (defaults to `gpt-5`).
- Anthropic: `ANTHROPIC_API_KEY`; Google Gemini: `GOOGLE_API_KEY`.
- Azure OpenAI: `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, and
  `AZURE_OPENAI_API_VERSION`; set the Azure deployment name in `AI_PROVIDER_MODELS`.
- Groq: `GROQ_API_KEY`; Mistral: `MISTRAL_API_KEY`; Cohere: `COHERE_API_KEY`.
- Amazon Bedrock: use an AWS role/profile or set `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN`, and `AWS_DEFAULT_REGION`.
- DeepSeek: `DEEPSEEK_API_KEY`; xAI: `XAI_API_KEY`; OpenRouter: `OPENROUTER_API_KEY`.

Set `AI_PROVIDER_MODELS` to a JSON object keyed by provider ID (`anthropic`, `google`,
`azure_openai`, `groq`, `mistral`, `cohere`, `bedrock`, `deepseek`, `xai`, `openrouter`).
Use model IDs and Azure deployment names available to your account. Restart the API after
changing `.env`. Ollama and OpenAI continue to use `OLLAMA_CHAT_MODEL` and `OPENAI_MODEL`.
Selecting a provider does not grant account access or usage credits; hosted providers may
charge for requests. Ollama remains local and does not require a hosted-provider key.

## Azure Container Apps starter

The Bicep template deploys the application tier and Log Analytics workspace. PostgreSQL,
Redis, and an Azure Files share must exist first and be reachable from the Container Apps
environment. The template parameters include database/Redis URLs, the API token, model key,
storage account key, and optional private registry credentials. Copy
`infra/azure/main.parameters.example.json` to the ignored file
`infra/azure/main.parameters.local.json`, replace every placeholder, then deploy:

```bash
az deployment group create \
  --resource-group <your-resource-group> \
  --template-file infra/azure/main.bicep \
  --parameters @infra/azure/main.parameters.local.json
```

Treat that local parameter file as a secret: use a restricted workstation or generate it from
Azure Key Vault in your deployment pipeline, never commit it. Build and publish immutable API
and frontend image tags before deploying. Run `alembic upgrade head` against the database
before sending traffic to the API. The template keeps the API and worker at one replica
because the current ChromaDB repository is local-file-backed; use Azure AI Search or another
shared vector service before scaling the API horizontally.

## Production Notes

- Store secrets in a managed secret store, not in `.env`.
- Set `AUTH_ENABLED=true`, provide `API_AUTH_TOKEN`, and place the API behind TLS.
- Use `STORAGE_BACKEND=postgres`, managed PostgreSQL, managed Redis, and persistent Chroma storage.
- Treat GPT-5 output as decision support and keep human legal review in the workflow.
- The Azure Container Apps starter is in `infra/azure/main.bicep`. It deploys TLS-only
  Container Apps for the API, RQ worker, and React UI, plus a Log Analytics workspace. It
  expects existing PostgreSQL, Redis, and Azure Files resources; supply their connection
  values as secure deployment parameters and use private networking/firewalls for those
  dependencies. The file share is mounted at `/app/data` for local Chroma and uploaded PDFs.
- Keep the API at one replica while using the embedded Chroma store. For horizontal scale,
  move vectors and uploaded files to managed shared services (for example Azure AI Search
  and Blob Storage) and update the repository adapters first.
- Build and push versioned API and frontend images, apply `alembic upgrade head` to the
  managed PostgreSQL database, then deploy the Bicep template. Never commit a parameter
  file containing credentials. For public access, configure private database/Redis networking,
  TLS, key rotation, backups, a threat model, and organization-specific authentication before
  opening the app to real contract data.
- Azure service references: [Container Apps](https://learn.microsoft.com/azure/container-apps/),
  [Azure Files mounts](https://learn.microsoft.com/azure/container-apps/storage-mounts),
  [PostgreSQL Flexible Server](https://learn.microsoft.com/azure/postgresql/flexible-server/),
  and [Azure Managed Redis](https://learn.microsoft.com/azure/redis/overview).
- Keep Ollama for local/private deployments; use OpenAI/Azure OpenAI for public hosted deployments.
- The current OpenAI adapter targets the OpenAI API. Azure OpenAI endpoint and managed-identity
  authentication need a provider-adapter update before using Azure OpenAI.
- Add Azure AD/Auth0 when multi-user organization access is required.
