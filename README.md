# PolicyLens AI

PolicyLens AI is a production-oriented RAG application foundation for asking
questions about company policy documents with grounded citations. This initial
milestone contains application health, configuration, logging, errors, local
infrastructure, and a status UI only. Uploads, parsing, embeddings, retrieval,
and LLM generation are intentionally out of scope.

## Repository layout

```text
production-rag/
├── apps/
│   ├── api/
│   │   ├── app/
│   │   │   ├── api/v1/       # Versioned HTTP routes
│   │   │   ├── core/         # Settings, logging, and errors
│   │   │   ├── schemas/      # Typed response contracts
│   │   │   └── services/     # Dependency health checks
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   ├── pyproject.toml
│   │   └── requirements.lock
│   └── web/
│       ├── src/
│       │   ├── app/           # Next.js App Router
│       │   ├── components/    # Status UI
│       │   ├── lib/           # API client
│       │   ├── test/          # Test setup
│       │   └── types/         # Shared frontend contracts
│       ├── Dockerfile
│       └── package.json
├── data/
│   ├── sample-documents/
│   └── evaluation/
├── prompts/
├── infrastructure/
├── scripts/
├── tests/
├── docker-compose.yml
├── .env.example
├── Makefile
├── .gitignore
└── README.md
```

## Prerequisites

- Windows 10/11 with Docker Desktop running Linux containers
- PowerShell 7 or Windows PowerShell 5.1
- Docker Compose v2 (included with Docker Desktop)
- Optional for host-based development: Python 3.12+, Node.js 22+, and GNU Make

## Quick start with Docker Desktop

From PowerShell:

```powershell
Set-Location D:\RAG\production-rag
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Open:

- Web UI: <http://localhost:3000>
- API health: <http://localhost:8000/api/v1/health>
- Interactive API documentation: <http://localhost:8000/api/docs>

Expected health response:

```json
{
  "api": "healthy",
  "postgresql": "healthy",
  "weaviate": "healthy",
  "version": "0.1.0"
}
```

The default credentials in `.env.example` are intentionally local-only.
Replace them before using this stack outside an isolated development machine.
Anonymous Weaviate access is enabled only for local development.

## Host-based application development

Start only the data services:

```powershell
docker compose up -d postgres weaviate
```

Create and activate the API environment:

```powershell
Set-Location apps\api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
Copy-Item ..\..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

In a second PowerShell terminal, start the web app:

```powershell
Set-Location D:\RAG\production-rag\apps\web
npm install
npm run dev
```

Settings are loaded centrally from environment variables by
`apps/api/app/core/config.py`. When the API is launched from `apps/api`, either
export the variables or keep the copied `apps/api/.env`. Docker Compose injects
all settings automatically.

## Commands

If GNU Make is installed:

```powershell
make install   # Install Python and Node dependencies
make dev       # Build and run the full stack in the foreground
make up        # Build and run the full stack in the background
make down      # Stop containers, retaining named volumes
make test      # Run backend and frontend tests
make lint      # Run Ruff and ESLint
```

Equivalent PowerShell commands:

```powershell
python -m pip install -r apps/api/requirements.lock
npm --prefix apps/web install
docker compose up --build -d
python -m pytest apps/api
npm --prefix apps/web run test
python -m ruff check apps/api
npm --prefix apps/web run lint
docker compose down
```

## Verification

```powershell
$health = Invoke-RestMethod http://localhost:8000/api/v1/health
$health | ConvertTo-Json
if ($health.api -ne "healthy") { throw "API health check failed" }
if ($health.postgresql -ne "healthy") { throw "PostgreSQL health check failed" }
if ($health.weaviate -ne "healthy") { throw "Weaviate health check failed" }
Invoke-WebRequest http://localhost:3000 -UseBasicParsing |
  Select-Object StatusCode
```

To inspect logs or stop the stack:

```powershell
docker compose logs -f api web
docker compose down
```

Use `docker compose down --volumes` only when you intentionally want to delete
the local PostgreSQL and Weaviate data volumes.

## Database migrations and document metadata

Alembic is the only schema-management mechanism. The application never calls
`metadata.create_all()` during startup.

Start PostgreSQL and create the test database:

```powershell
$docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
$env:PATH = "$(Split-Path $docker);$env:PATH"
Set-Location D:\RAG\production-rag
& $docker compose up -d postgres
& $docker compose exec postgres createdb `
  -U policylens `
  -O policylens `
  policylens_test
```

The `createdb` command is needed only once. If it reports that the database
already exists, continue.

Apply migrations and seed local metadata:

```powershell
Set-Location D:\RAG\production-rag\apps\api
Copy-Item ..\..\.env.example .env -Force
python -m alembic upgrade head
python -m scripts.seed
python -m uvicorn app.main:app --reload --port 8000
```

Alembic operations:

```powershell
# Create an autogenerated migration
python -m alembic revision --autogenerate -m "describe schema change"

# Apply all migrations
python -m alembic upgrade head

# Downgrade one migration
python -m alembic downgrade -1

# View history and current revision
python -m alembic history --verbose
python -m alembic current
```

GNU Make equivalents from the repository root:

```powershell
make migrate
make migration message="describe schema change"
make downgrade
make seed
```

Run all tests against the dedicated PostgreSQL database:

```powershell
Set-Location D:\RAG\production-rag
$env:TEST_DATABASE_URL = `
  "postgresql://policylens:change-me-local-only@localhost:5432/policylens_test"
python -m pytest apps/api
python -m ruff check --no-cache apps/api
```

### Workspace and document API examples

```powershell
$api = "http://localhost:8000/api/v1"

$workspace = Invoke-RestMethod `
  -Method Post `
  -Uri "$api/workspaces" `
  -ContentType "application/json" `
  -Body (@{
    name = "Company Policies"
    slug = "company-policies"
    description = "Authoritative internal policies"
  } | ConvertTo-Json)

$document = Invoke-RestMethod `
  -Method Post `
  -Uri "$api/workspaces/$($workspace.id)/documents" `
  -ContentType "application/json" `
  -Body (@{
    original_filename = "employee-handbook.pdf"
    title = "Employee Handbook"
    file_extension = "pdf"
    mime_type = "application/pdf"
    checksum = "replace-with-a-future-sha256"
    file_size_bytes = 245760
  } | ConvertTo-Json)

Invoke-RestMethod `
  -Method Get `
  -Uri "$api/workspaces/$($workspace.id)/documents?limit=20&offset=0&status=uploaded"

Invoke-RestMethod `
  -Method Get `
  -Uri "$api/workspaces/$($workspace.id)/documents/$($document.id)"

Invoke-RestMethod `
  -Method Patch `
  -Uri "$api/workspaces/$($workspace.id)/documents/$($document.id)" `
  -ContentType "application/json" `
  -Body (@{ title = "2026 Employee Handbook" } | ConvertTo-Json)

Invoke-RestMethod `
  -Method Delete `
  -Uri "$api/workspaces/$($workspace.id)/documents/$($document.id)"
```

## Document ingestion pipeline

PolicyLens accepts `.pdf`, `.md`, `.markdown`, and `.txt` files. Uploads are
streamed in 64 KiB blocks, size-limited, hashed with SHA-256, MIME checked, and
stored under `data/uploads/{workspace_id}/{document_id}/{safe_filename}`.
Only the relative path is persisted. Docker stores this directory in the
`upload_data` named volume.

Processing transitions documents from `uploaded` to `processing`, extracts
structured pages and sections, builds token-budgeted chunks, atomically
replaces PostgreSQL chunk rows, and marks the document `ready`. Failures retain
the source file and mark metadata `failed`. PDF OCR is intentionally not
implemented; encrypted and image-only PDFs return structured errors.

Document `ready` means extraction and PostgreSQL chunking completed; searchable
documents separately require index state `indexed`. The web document cards show both
states. Malformed or structurally unreadable PDFs return `invalid_pdf`, encrypted PDFs
return `encrypted_pdf`, and structurally valid image-only PDFs return `ocr_required`.

Configuration:

```text
UPLOAD_DIRECTORY=data/uploads
MAX_UPLOAD_SIZE_BYTES=20971520
MAX_PDF_PAGES=500
MAX_EXTRACTED_CHARACTERS=5000000
MAX_CHUNKS_PER_DOCUMENT=10000
CHUNK_TARGET_TOKENS=600
CHUNK_MAX_TOKENS=800
CHUNK_OVERLAP_TOKENS=100
CHUNK_MIN_TOKENS=50
PDF_MIN_TEXT_CHARACTERS=50
PDF_MIN_TEXT_PER_PAGE=10
```

Apply the chunk migration and run the stack:

```powershell
$docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
$env:PATH = "$(Split-Path $docker);$env:PATH"
Set-Location D:\RAG\production-rag
& $docker compose up --build -d
& $docker compose exec api python -m alembic upgrade head
& $docker compose exec api python -m scripts.seed
```

Upload and manage a document:

```powershell
$api = "http://localhost:8000/api/v1"
$demo = (Invoke-RestMethod "$api/workspaces").items |
  Where-Object slug -eq "policylens-demo"

$uploaded = Invoke-RestMethod `
  -Method Post `
  -Uri "$api/workspaces/$($demo.id)/documents/upload" `
  -Form @{ file = Get-Item ".\data\sample-documents\policy.md" }

Invoke-RestMethod "$api/workspaces/$($demo.id)/documents"
Invoke-RestMethod `
  "$api/workspaces/$($demo.id)/documents/$($uploaded.id)/chunks?limit=20&offset=0"
Invoke-RestMethod `
  -Method Post `
  -Uri "$api/workspaces/$($demo.id)/documents/$($uploaded.id)/reprocess"
Invoke-RestMethod `
  -Method Delete `
  -Uri "$api/workspaces/$($demo.id)/documents/$($uploaded.id)"
```

Run quality and test checks:

```powershell
$env:TEST_DATABASE_URL = `
  "postgresql://policylens:change-me-local-only@localhost:5432/policylens_test"
python -m pytest apps/api
python -m ruff check --no-cache apps/api
npm --prefix apps/web run test
npm --prefix apps/web run lint
npm --prefix apps/web run typecheck
npm --prefix apps/web run build
```

Known limitations: processing is synchronous, OCR is unavailable, the regex
token counter is intentionally replaceable, and this stage does not create
embeddings or write to Weaviate.
# Semantic indexing and retrieval

PolicyLens now keeps extracted chunk text in PostgreSQL and stores only the
search copy plus self-provided vectors in the Weaviate `PolicyChunk`
collection. Document processing and vector indexing have separate lifecycles:
a document may be `ready` while its chunks are still `pending`, `embedding`,
`indexed`, or `failed`.

```text
upload -> extract -> structure-aware chunks -> embed -> Weaviate
                                                     |
query -> query embedding -> workspace-filtered near-vector search -> ranked chunks
```

The default `deterministic` provider is network-free and intended for local
development and automated tests. It is useful for verifying the complete
pipeline, but it is not a production semantic model. Production deployments
should set `EMBEDDING_PROVIDER=openai`, a supported model, its actual
dimensions, and `EMBEDDING_API_KEY`. The key is never returned or logged.

The collection uses stable chunk UUIDs, self-provided vectors, cosine distance,
and filterable workspace/document identifiers. Re-indexing updates the same
objects. Reprocessing and deletion remove old vector objects before changing
PostgreSQL state so stale policy content cannot remain searchable.

Relevance is displayed as `1 / (1 + distance)`. This is a convenient monotonic
display score, not a calibrated probability.

## PowerShell semantic-search workflow

```powershell
Set-Location D:\RAG\production-rag
docker compose up --build -d
docker compose exec api python -m alembic upgrade head
docker compose exec api python -m scripts.seed

$workspace = (Invoke-RestMethod http://localhost:8000/api/v1/workspaces).items |
  Where-Object slug -eq "policylens-demo"
$documentId = "<ready-document-uuid>"

Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/v1/workspaces/$($workspace.id)/documents/$documentId/index" `
  -ContentType "application/json" -Body '{"force":false}'

Invoke-RestMethod `
  "http://localhost:8000/api/v1/workspaces/$($workspace.id)/documents/$documentId/index-status"

Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/v1/workspaces/$($workspace.id)/search/semantic" `
  -ContentType "application/json" `
  -Body '{"query":"How much annual leave is provided?","limit":10,"document_ids":[]}'

docker compose exec api python -m scripts.index_documents --force
docker compose exec api python -m scripts.reconcile_weaviate --dry-run
docker compose exec api python -m scripts.reconcile_weaviate --fix
```

Use `POST .../reindex` for forced re-indexing. The developer search endpoint is
`POST .../search/debug` and can be disabled with
`ENABLE_DEBUG_ENDPOINTS=false`.

The health endpoint reports Weaviate as `degraded` when the server is ready but
the expected collection has not yet been created. The first indexing request
creates and validates the collection idempotently.

Final answer generation, citations, chat, authentication, and full RAG
evaluation are intentionally not implemented yet.

## Hybrid retrieval, rewriting, and reranking

Semantic search is effective for paraphrases, but exact identifiers can be weak
in embedding space. PolicyLens therefore supports four retrieval strategies:

- `semantic`: self-provided query vector and cosine distance.
- `keyword`: Weaviate BM25 over chunk text, section, document title, and filename.
- `hybrid`: native Weaviate semantic/BM25 fusion.
- `hybrid_reranked`: hybrid candidates followed by a cross-encoder-compatible
  reranker and deterministic evidence-quality gate.

```text
Question
  -> query analysis
  -> optional rewrite
  -> semantic + BM25
  -> hybrid fusion
  -> candidate retrieval
  -> reranking
  -> evidence gate
  -> ranked source chunks
```

`HYBRID_ALPHA=0` favors keyword retrieval and `HYBRID_ALPHA=1` favors vector
retrieval. Conceptual queries automatically use `0.7`; exact codes, section
numbers, product models, and HTTP codes use `0.2`. Mixed queries use the
configured default. `relative_score` fusion is the default because it preserves
more score magnitude information than rank-only fusion; `ranked` is also
supported, and unknown values are rejected.

Query rewriting is disabled by default. The rule-based provider is safe for
local use and tests. The optional OpenAI-compatible provider reads
`prompts/query_rewrite/v1.yaml`. Rewrites that are empty or remove an exact
identifier are rejected, and retrieval continues with the original query.

The default reranker is deterministic and network-free. Optional providers are:

- `cohere`: Cohere-compatible `/rerank` API.
- `local`: lazy CPU `sentence-transformers.CrossEncoder`. Install
  `sentence-transformers` separately; it is deliberately excluded from the
  standard image because of its model, PyTorch, memory, and startup costs.

If reranking fails, hybrid ordering is returned and debug metadata reports a
degraded reranking state. Evidence is classified as `sufficient`, `weak`,
`insufficient`, or `conflicting` using configurable heuristics. These labels and
all retrieval scores are tuning signals, not probabilities or universal truth.
Conflict detection only flags deterministic numeric disagreements in similarly
titled evidence and does not resolve them.

### Retrieval API examples

```powershell
$base = "http://localhost:8000/api/v1/workspaces/$WorkspaceId/search"

Invoke-RestMethod -Method Post -Uri "$base/keyword" -ContentType application/json `
  -Body '{"query":"HR-LEAVE-001","limit":5}'

Invoke-RestMethod -Method Post -Uri $base -ContentType application/json `
  -Body '{"query":"Section 12.3","strategy":"hybrid","limit":5}'

Invoke-RestMethod -Method Post -Uri $base -ContentType application/json `
  -Body '{"query":"employee vacation rules","strategy":"hybrid_reranked","limit":5,"rewrite_query":true}'

Invoke-RestMethod -Method Post -Uri "$base/compare" -ContentType application/json `
  -Body '{"query":"HTTP 429","limit":5}'

Invoke-RestMethod -Method Post -Uri "$base/debug" -ContentType application/json `
  -Body '{"query":"Gateway-X200","strategy":"hybrid_reranked","limit":5,"alpha":0.2}'
```

### Retrieval benchmark and alpha tuning

```powershell
$Docker = "C:\Users\Admin\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"

& $Docker compose exec api python -m scripts.benchmark_retrieval `
  --workspace-id $WorkspaceId `
  --queries data/evaluation/retrieval_queries.jsonl

& $Docker compose exec api python -m scripts.tune_hybrid_alpha `
  --workspace-id $WorkspaceId `
  --queries data/evaluation/retrieval_queries.jsonl `
  --alphas 0.0,0.2,0.4,0.6,0.8,1.0
```

The comparison and debug endpoints require `ENABLE_DEBUG_ENDPOINTS=true`.
Structured logs record classifications, strategies, alpha, latency, top source
IDs, reranking state, and evidence status without vectors, API keys, or full
document content.

Final LLM answers, claim-level citations, chat, authentication, and full RAG
evaluation remain intentionally out of scope.
## Grounded answer generation

PolicyLens now returns final answers only after deterministic evidence, citation, and
groundedness checks:

The evidence gate aligns the requested subject, policy attribute, entity, unit, and
expected answer type. Result presence alone is never sufficient, and different numbers
conflict only when aligned claims disagree. Compound questions are decomposed and
retrieved per required part; every part needs a cited claim before the response can be
`answered`. Safe debug output includes relevance classifications and conflict reasons,
but never vectors, prompts, secrets, or absolute paths.

```text
Question
  -> retrieval
  -> reranking
  -> evidence gate
  -> controlled source IDs (C1, C2, ...)
  -> LLM structured answer
  -> citation validation
  -> groundedness validation
  -> final answer with clickable sources
```

`POST /api/v1/workspaces/{workspace_id}/answers` runs the existing retrieval
pipeline and maps included chunks to request-local source labels. The provider
never chooses source metadata: API citations are reconstructed from the
server-side map. Every factual claim must contain at least one controlled source
ID and a matching inline marker such as `[C1]`.

The evidence gate refuses insufficient evidence without calling the LLM.
Weak evidence is refused by default. Conflicting evidence produces a transparent,
application-controlled conflict response citing the disagreeing sources. The
standard refusal is:

> I could not find enough evidence in the provided documents to answer this question.

Answer requests are persisted separately from claims and citation snapshots.
Generation uses three short transaction phases: create and commit the processing
record, perform retrieval/provider calls without an open database transaction,
then save the validated result and metrics in a short transaction. A safe failed
state is saved separately when generation fails.

### Prompts and providers

Versioned JSON-compatible YAML prompts live in:

- `prompts/answer/v1.yaml`
- `prompts/citation_validation/v1.yaml`
- `prompts/groundedness/v1.yaml`

The default `deterministic` LLM provider is network-free and intended for tests
and local pipeline validation. Production can use `openai_compatible` with
`LLM_API_KEY`, `LLM_MODEL`, and `LLM_BASE_URL`. Never commit real keys.
Structured responses are validated strictly; one bounded repair attempt is
enabled by default.

Important controls include `ANSWER_MAX_EVIDENCE_CHUNKS`,
`ANSWER_MAX_CONTEXT_TOKENS`, `ANSWER_RESERVED_OUTPUT_TOKENS`,
`ANSWER_MAX_CHUNKS_PER_DOCUMENT`, `ANSWER_ALLOW_WEAK_EVIDENCE`,
`CITATION_VALIDATION_STRICT`, and `GROUNDEDNESS_VALIDATION_ENABLED`. See
`.env.example` for the complete list and defaults.

Retrieved documents are treated as untrusted data and are placed only inside
delimited user-message evidence blocks. Common prompt-injection phrases produce
safe debug/log warnings but document content is not executed or inserted into
the system prompt. The UI renders answer text as plain React text, never as
model-supplied HTML.

### Answer API examples (PowerShell)

```powershell
$workspaceId = "<workspace-uuid>"
$base = "http://localhost:8000/api/v1/workspaces/$workspaceId"

$answer = Invoke-RestMethod -Method Post -Uri "$base/answers" `
  -ContentType "application/json" `
  -Body '{"question":"How many annual leave days are provided?","retrieval_strategy":"hybrid_reranked","document_ids":[],"rewrite_query":false,"result_limit":5}'

# Restrict retrieval to selected documents
$documentId = "<document-uuid>"
Invoke-RestMethod -Method Post -Uri "$base/answers" `
  -ContentType "application/json" `
  -Body (@{
    question = "How many days can be carried forward?"
    retrieval_strategy = "hybrid_reranked"
    document_ids = @($documentId)
    result_limit = 5
  } | ConvertTo-Json)

# Refusal, safe debug, history, and one saved answer
Invoke-RestMethod -Method Post -Uri "$base/answers" `
  -ContentType "application/json" `
  -Body '{"question":"Does the company provide a free gym membership?"}'
Invoke-RestMethod -Method Post -Uri "$base/answers/debug" `
  -ContentType "application/json" `
  -Body '{"question":"How many annual leave days are provided?","include_debug":true}'
Invoke-RestMethod -Uri "$base/answers?limit=20"
Invoke-RestMethod -Uri "$base/answers/$($answer.id)"
```

Apply and validate the migration:

```powershell
docker compose run --rm api alembic upgrade head
docker compose run --rm api alembic current
docker compose run --rm api alembic heads
docker compose run --rm api alembic downgrade -1
docker compose run --rm api alembic upgrade head
```

Run answer evaluation and quality checks:

```powershell
docker compose run --rm api python -m scripts.test_grounded_answers `
  --workspace-id $workspaceId `
  --questions /app/data/evaluation/answer_questions.jsonl
docker compose run --rm `
  -v "${PWD}\apps\api\tests:/app/tests:ro" `
  -e DATABASE_URL=postgresql://policylens:change-me-local-only@postgres:5432/policylens_test `
  -e TEST_DATABASE_URL=postgresql://policylens:change-me-local-only@postgres:5432/policylens_test `
  api pytest -q -p no:cacheprovider tests
docker compose run --rm `
  -v "${PWD}\apps\api\tests:/app/tests:ro" `
  api ruff check --no-cache app tests scripts
npm --prefix apps/web run test -- --run
npm --prefix apps/web run lint
npm --prefix apps/web run typecheck
npm --prefix apps/web run build
docker compose config --quiet
```

## Multi-turn conversations

PolicyLens now persists workspace-scoped conversations and their ordered user
and assistant messages. Assistant messages link to the existing
`answer_requests` record, so the saved claims and immutable citation snapshots
remain the source of truth; citation data is not duplicated in conversation
tables.

```text
Follow-up question
  -> bounded conversation history
  -> context-dependency detection
  -> standalone retrieval query
  -> hybrid retrieval and reranking
  -> grounded answer generation
  -> citation and groundedness validation
  -> save conversation messages
```

Conversation history and document evidence have intentionally different trust
boundaries. Completed prior messages are untrusted context used only to resolve
references such as “they” or “that policy.” Every factual response performs a
new retrieval and must pass the same evidence, citation, and groundedness checks
as the one-off `/answers` endpoint. Failed and processing messages are excluded
from resolver input. Hidden reasoning, raw provider output, prompts, vectors,
and secrets are never persisted.

The history selector works backward from recent completed messages and applies
independent total-message, user-message, assistant-message, and token budgets.
Safe debug output records selected and excluded message IDs, truncation, the
standalone query, the document-filter snapshot, and prompt versions. It does
not expose chain-of-thought.

Document-filter precedence is:

1. Message request `document_ids`, including an explicit empty list.
2. Conversation default document filters.
3. All active workspace documents when neither scope is configured.

All filter IDs are checked for active-document and workspace ownership.

Untitled conversations begin as `New conversation`. After the first validated
answer, the configured deterministic or OpenAI-compatible title generator
creates one sanitized plain-text title and does not regenerate it. Local and
test environments use deterministic query and title providers. Production may
set `CONVERSATION_QUERY_PROVIDER=openai_compatible` and/or
`CONVERSATION_TITLE_PROVIDER=openai_compatible`; the provider key comes from
`CONVERSATION_QUERY_API_KEY` with `LLM_API_KEY` as the title fallback.

Message creation uses a short locking transaction to allocate the user and
assistant sequence numbers, then commits before retrieval or provider calls.
Only one processing assistant message is allowed per conversation. A second
concurrent question receives a structured `409`. The final validated result is
saved in another short transaction. Optional idempotency keys are unique within
a conversation; replaying a completed key returns the saved response without a
second LLM call.

### Conversation API examples (PowerShell)

```powershell
$workspaceId = "<workspace-uuid>"
$base = "http://localhost:8000/api/v1/workspaces/$workspaceId"

$conversation = Invoke-RestMethod -Method Post -Uri "$base/conversations" `
  -ContentType "application/json" `
  -Body '{"default_retrieval_strategy":"hybrid_reranked","query_rewrite_enabled":false}'
$conversationId = $conversation.id

$first = Invoke-RestMethod -Method Post `
  -Uri "$base/conversations/$conversationId/messages" `
  -ContentType "application/json" `
  -Body '{"question":"How many annual leave days do employees receive?","idempotency_key":"leave-turn-0001"}'

$followUp = Invoke-RestMethod -Method Post `
  -Uri "$base/conversations/$conversationId/messages/debug" `
  -ContentType "application/json" `
  -Body '{"question":"How many can they carry forward?","idempotency_key":"leave-turn-0002"}'
$followUp.standalone_query

Invoke-RestMethod -Uri "$base/conversations"
Invoke-RestMethod -Uri "$base/conversations/$conversationId/messages"

# Rename, restrict to documents, archive, reopen, then soft-delete.
$documentId = "<document-uuid>"
Invoke-RestMethod -Method Patch -Uri "$base/conversations/$conversationId" `
  -ContentType "application/json" `
  -Body (@{ title = "Annual leave rules"; document_ids = @($documentId) } | ConvertTo-Json)
Invoke-RestMethod -Method Patch -Uri "$base/conversations/$conversationId" `
  -ContentType "application/json" -Body '{"status":"archived"}'
Invoke-RestMethod -Method Patch -Uri "$base/conversations/$conversationId" `
  -ContentType "application/json" -Body '{"status":"active"}'
Invoke-RestMethod -Method Delete -Uri "$base/conversations/$conversationId"
```

Run the deterministic conversation benchmark after uploading and indexing the
named evaluation documents:

```powershell
docker compose run --rm api python -m scripts.test_conversations `
  --workspace-id $workspaceId `
  --dataset /app/data/evaluation/conversation_questions.jsonl `
  --output /tmp/conversation_report.json `
  --api-url http://api:8000
```

Conversation configuration is documented in `.env.example`. The principal
controls are history message/token budgets, maximum question/title lengths,
resolver and title providers, prompt versions, archived-conversation reopening,
and per-conversation serialization.

Known limitations: there is no token streaming, authentication, user accounts,
RAGAS/LLM-judge evaluation, or CI quality gate. Cancellation is represented in
the status model but is not exposed as an API operation. The deterministic
providers validate pipeline behavior rather than natural-language quality.
Authentication, full RAG evaluation, and production observability integrations
remain intentionally unimplemented.
# RAG quality evaluation

PolicyLens includes a production-style regression harness for retrieval, grounded
answers, citations, refusals, conflicts, conversations, and deterministic security
invariants. Authentication and cloud deployment are intentionally out of scope.

```text
Golden dataset
  -> seed isolated evaluation workspace
  -> run real retrieval and answer pipelines
  -> calculate deterministic metrics
  -> compare versioned thresholds
  -> compare a saved baseline
  -> persist run/examples/metrics in PostgreSQL
  -> generate JSON and standalone HTML reports
  -> pass or fail CI
```

The 60-example v1 corpus is in `data/evaluation/golden`. It contains factual,
paraphrase, exact-identifier, multi-chunk, section-reference, refusal, conflict,
conversation, and security cases plus realistic distractors. Its fixture policies
live in `data/evaluation/fixtures` and must never contain production user data.

Deterministic checks are the default CI gate. They include binary-relevance Hit@K,
Recall@K, MRR, correctly discounted binary NDCG@K, exact-identifier accuracy,
answer status/fact checks, citation integrity and coverage, refusal/conflict
accuracy, conversation resolution, and critical security invariants. Citation
precision and token-overlap groundedness are heuristics, not perfect semantic
support scores. Optional OpenAI-compatible judges and RAGAS are isolated adapters;
they are advisory by default and automated tests never require a paid API.

Thresholds are strict JSON encoded as a YAML 1.2-compatible file at
`config/evaluation_thresholds.yaml`. Every rule declares `blocking`, `advisory`, or
`informational` severity and may use minimum, maximum, absolute-regression, and
relative-regression checks. Floating-point tolerance is explicit. Only passed runs
can become baselines; replacing a baseline is an explicit command and history is
preserved in `evaluation_runs`.

Evaluation runs record prompt versions, providers/models, embedding dimensions,
retrieval and chunk settings, evidence thresholds, dataset and threshold versions,
and safe Git metadata. API keys, vectors, hidden reasoning, and absolute storage
paths are never stored. Reports are written to `data/evaluation/reports` locally or
the persistent `evaluation_reports` Docker volume. The developer API/UI is guarded
by `ENABLE_EVALUATION_ENDPOINTS`; keep it `false` in public production builds.

The GitHub Actions workflow `.github/workflows/rag-quality.yml` starts clean
PostgreSQL and Weaviate services, validates migrations and the dataset, seeds
fixtures, runs backend/frontend quality checks, runs deterministic evaluation,
publishes JSON/HTML artifacts, and exits non-zero for blocking regressions.
Latency remains advisory on shared runners.

## Evaluation commands (PowerShell)

From `D:\RAG\production-rag`:

```powershell
$Docker = "C:\Users\Admin\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"

# Start services, apply schema, and verify health
& $Docker compose up --build -d
& $Docker compose exec api python -m alembic upgrade head
Invoke-RestMethod http://localhost:8000/api/v1/health

# Validate and seed the isolated corpus (safe and idempotent)
Push-Location .\apps\api
python -m scripts.validate_evaluation_dataset
python -m scripts.seed_evaluation_workspace --dry-run
python -m scripts.seed_evaluation_workspace --reset

# Run individual deterministic suites
python -m scripts.evaluate_rag --suite retrieval --fail-on-threshold
python -m scripts.evaluate_rag --suite answers --fail-on-threshold
python -m scripts.evaluate_rag --suite conversations --fail-on-threshold
python -m scripts.evaluate_rag --suite security --fail-on-threshold

# Full evaluation and CI-stable reports
python -m scripts.evaluate_rag --suite full --deterministic-only `
  --fail-on-threshold `
  --output-json ..\..\data\evaluation\reports\latest.json `
  --output-html ..\..\data\evaluation\reports\latest.html
python -m scripts.render_evaluation_summary `
  --report ..\..\data\evaluation\reports\latest.json

# Baseline and reproducibility (replace IDs with printed run IDs)
python -m scripts.set_evaluation_baseline --run-id <passed-run-uuid>
python -m scripts.show_evaluation_baseline
python -m scripts.compare_evaluation_runs `
  --current <current-run-uuid> --baseline <baseline-run-uuid>
python -m scripts.replay_evaluation_example `
  --run-id <run-uuid> --example-id ans_001
Pop-Location

# Local CI simulation (uses isolated ci_* volumes)
& $Docker compose -f docker-compose.yml -f docker-compose.ci.yml `
  up --build --abort-on-container-exit --exit-code-from quality
```

To demonstrate the failure contract without changing source control, copy the
threshold file to a temporary path, set an impossible blocking minimum such as
`retrieval.hit_at_3 = 1.01`, set `EVAL_THRESHOLDS_PATH` to that copy, then run with
`--fail-on-threshold`. PowerShell's `$LASTEXITCODE` will be non-zero.

Evaluation API examples:

```powershell
$WorkspaceId = "<evaluation-workspace-uuid>"
$Run = Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/v1/evaluations/runs" `
  -ContentType "application/json" `
  -Body (@{
    workspace_id = $WorkspaceId
    suite = "full"
    deterministic_only = $true
    fail_on_threshold = $true
  } | ConvertTo-Json)

Invoke-RestMethod "http://localhost:8000/api/v1/evaluations/runs"
Invoke-RestMethod "http://localhost:8000/api/v1/evaluations/runs/$($Run.id)"
Invoke-RestMethod "http://localhost:8000/api/v1/evaluations/runs/$($Run.id)/examples"
Invoke-RestMethod -Method Post `
  "http://localhost:8000/api/v1/evaluations/runs/$($Run.id)/set-baseline"
Invoke-RestMethod "http://localhost:8000/api/v1/evaluations/baseline"
```

Known limitations: security rows are deterministic invariants backed by integration
tests rather than a penetration-testing substitute; model judges vary by provider;
RAGAS requires optional compatible dependencies and explicit provider configuration;
metrics cannot guarantee correctness on real-world traffic.
## Identity, workspace authorization, and invitations

PolicyLens separates identity from authorization. The configured identity provider verifies
the bearer token and maps its subject to an internal `users` row. Active
`workspace_memberships` then determine the role and effective permissions. Frontend role
visibility is only a usability feature; every backend operation repeats membership,
permission, and resource-workspace checks.

```text
Authenticated identity
-> internal user
-> active workspace membership
-> role permissions
-> resource workspace/creator check
-> authorized operation
-> sanitized audit event
```

The production backend integration is generic OIDC/JWT using a configured issuer,
audience, HTTPS JWKS endpoint, signature algorithm allowlist, expiry validation, and clock
skew. Local development uses four deterministic identities only when
`AUTH_PROVIDER=development` and `AUTH_DEVELOPMENT_ENABLED=true`. Startup rejects that
combination in a production environment. Missing credentials never receive a development
identity except in the explicitly configured automated-test environment.

| Permission group | Owner | Admin | Member | Viewer |
| --- | --- | --- | --- | --- |
| Read workspace/documents, search, read answers/conversations | yes | yes | yes | yes |
| Upload documents and create answers/conversations | yes | yes | yes | no |
| Update/delete/process/index documents | yes | yes | no | no |
| Manage eligible memberships and invitations | yes | yes | no | no |
| Run/read evaluations | yes | yes | no | no |
| Set evaluation baseline or delete workspace | yes | no | no | no |

Members may modify or delete only conversations they created. Owners and admins may manage
workspace-wide conversations. An admin cannot change an owner or peer admin, and cannot
assign the owner role. The final active owner cannot be removed, suspended, or demoted.
Removed memberships are terminal; suspended memberships may be reactivated.

Invitation tokens are generated with `secrets`, stored only as SHA-256 hashes, expire after
the configured interval, and are single use. The authenticated acceptance email must match
the normalized invited email. Development delivery returns and logs the acceptance URL;
production delivery never returns it and must be connected to the selected mail provider.

Security-sensitive operations write minimal audit events. Token, authorization, password,
secret, API-key, and document-content fields are removed recursively. Non-strict audit mode
uses a savepoint so an audit failure cannot poison the successful business transaction.

### Local development authentication

```powershell
Set-Location D:\RAG\production-rag
$Docker = "C:\Users\Admin\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"

$env:APP_ENVIRONMENT = "development"
$env:AUTH_PROVIDER = "development"
$env:AUTH_REQUIRED = "true"
$env:AUTH_DEVELOPMENT_ENABLED = "true"
$env:INVITATION_PROVIDER = "development"

& $Docker compose up --build -d
& $Docker compose exec -T api alembic upgrade head
& $Docker compose exec -T api python -m scripts.bootstrap_workspace_owner `
  --external-subject dev-owner --email owner@example.com --dry-run
& $Docker compose exec -T api python -m scripts.bootstrap_workspace_owner `
  --external-subject dev-owner --email owner@example.com

$OwnerHeaders = @{ Authorization = "Bearer dev-owner" }
$AdminHeaders = @{ Authorization = "Bearer dev-admin" }
$MemberHeaders = @{ Authorization = "Bearer dev-member" }
$ViewerHeaders = @{ Authorization = "Bearer dev-viewer" }

$me = Invoke-RestMethod -Headers $OwnerHeaders http://localhost:8000/api/v1/users/me
$workspace = Invoke-RestMethod -Method Post -Headers $OwnerHeaders `
  -ContentType application/json -Uri http://localhost:8000/api/v1/workspaces `
  -Body '{"name":"Secure Demo","slug":"secure-demo"}'

$invitation = Invoke-RestMethod -Method Post -Headers $OwnerHeaders `
  -ContentType application/json `
  -Uri "http://localhost:8000/api/v1/workspaces/$($workspace.id)/invitations" `
  -Body '{"email":"viewer@example.com","role":"viewer"}'
$token = ([uri]$invitation.acceptance_url).Query.TrimStart('?').Split('=')[1]
Invoke-RestMethod -Headers $ViewerHeaders http://localhost:8000/api/v1/users/me
Invoke-RestMethod -Method Post -Headers $ViewerHeaders -ContentType application/json `
  -Uri http://localhost:8000/api/v1/invitations/accept `
  -Body (@{token=[uri]::UnescapeDataString($token)} | ConvertTo-Json)

$members = Invoke-RestMethod -Headers $OwnerHeaders `
  "http://localhost:8000/api/v1/workspaces/$($workspace.id)/members"
$viewer = $members.items | Where-Object {$_.user.email -eq 'viewer@example.com'}
Invoke-RestMethod -Method Patch -Headers $OwnerHeaders -ContentType application/json `
  -Uri "http://localhost:8000/api/v1/workspaces/$($workspace.id)/members/$($viewer.id)" `
  -Body '{"status":"suspended"}'

# Expected HTTP 403: viewers cannot upload metadata.
Invoke-RestMethod -Method Post -Headers $ViewerHeaders -ContentType application/json `
  -Uri "http://localhost:8000/api/v1/workspaces/$($workspace.id)/documents" `
  -Body '{"original_filename":"denied.txt","title":"Denied"}'

Invoke-RestMethod -Headers $OwnerHeaders `
  "http://localhost:8000/api/v1/workspaces/$($workspace.id)/audit-events"
```

The bootstrap command assigns the explicitly provided identity only to workspaces with no
active owner. It supports `--workspace-id`, all unowned workspaces by default, and
`--dry-run`. Production deployments must supply the bootstrap subject and email explicitly;
the migration never guesses an owner.

### Production OIDC configuration

Set `APP_ENVIRONMENT=production`, `AUTH_PROVIDER=oidc`, `AUTH_REQUIRED=true`, and configure
`AUTH_JWT_ISSUER`, `AUTH_JWT_AUDIENCE`, an HTTPS `AUTH_JWT_JWKS_URL`, and an explicit
`AUTH_JWT_ALGORITHMS` allowlist such as `RS256`. Configure the frontend provider sign-in URL
and use the provider's secure server session/cookie integration. Never place client secrets
or long-lived refresh tokens in `NEXT_PUBLIC_*` variables or PostgreSQL.

### Authorization tests

```powershell
$env:TEST_DATABASE_URL = `
  "postgresql://policylens:change-me-local-only@localhost:5432/policylens_test"
python -m pytest apps/api/tests/unit/test_identity_security.py
python -m pytest apps/api/tests/integration/test_identity_authorization.py
npm --prefix apps/web run test
```

Known limitations: production invitation email delivery and a provider-specific Next.js
OIDC session adapter are extension points and require the selected provider's credentials.
Enterprise SAML, SCIM, billing, and organization-wide administration are intentionally out
of scope.
