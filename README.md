# KnowledgeOps API

[![CI](https://github.com/fafnirkyu/knowledgeops-api/actions/workflows/ci.yml/badge.svg)](https://github.com/fafnirkyu/knowledgeops-api/actions/workflows/ci.yml)

KnowledgeOps is a local-first retrieval-augmented generation backend built with FastAPI, PostgreSQL, pgvector, Redis, RQ, SQLAlchemy, and Docker. It accepts text and PDF documents, processes uploads asynchronously, divides content into deterministic overlapping chunks, generates multilingual embeddings, retrieves relevant passages with workspace-scoped cosine similarity search, and produces evidence-backed answers with validated citations.

Both retrieval and answer generation run locally by default. FastEmbed provides multilingual embeddings, while a configurable quantized Qwen model runs through llama.cpp. Outlines constrains the model to a Pydantic response schema, and application code separately validates every model-provided source identifier before returning trusted citation metadata from the database.

## Features

- Workspace create, list, retrieve, partial update, and delete operations
- Document creation, workspace-scoped listing, and retrieval
- Text-based PDF upload and extraction with a 10 MiB size limit
- Asynchronous PDF processing with Redis and RQ
- Dedicated background worker with independent database sessions
- Document lifecycle states: `pending`, `processing`, `ready`, and `failed`
- Validated status transitions with failure reporting and retry support
- Deterministic overlapping text chunking with source offsets
- Persistent, ordered document chunks with database constraints
- Local multilingual embeddings with FastEmbed and a configurable 384-dimensional model
- PostgreSQL vector storage and cosine similarity search through pgvector
- Workspace-scoped semantic search with ranked similarity scores
- Reusable embedding-provider interface with a cached runtime implementation
- Grounded question answering with a local Qwen2.5 3B model
- LangGraph answer orchestration with evidence-based routing and one retry for invalid citations
- Schema-constrained generation through Outlines and Pydantic
- Application-validated source identifiers and trusted citation metadata
- Fixed insufficient-context responses that do not expose model-written refusals
- Baseline-derived minimum evidence score before grounded generation
- Cached answer-provider lifecycle with serialized in-process generation
- Direct document-processing endpoint for development and testing
- PostgreSQL persistence through SQLAlchemy 2.x
- Versioned database migrations with Alembic
- Typed environment configuration with Pydantic Settings
- Dockerized FastAPI, worker, Redis, and PostgreSQL development environment
- Streamlit demo for PDF uploads, processing status, and cited answers
- Local MCP tools for document search and grounded answers with citations
- Automatic migrations during container startup
- Structured JSON logs for HTTP requests, PDF jobs, and grounded-answer evidence decisions
- Opt-in OpenTelemetry tracing from MCP tool calls through FastAPI and the answer workflow
- Tests across schemas, models, repositories, services, and APIs
- Bilingual retrieval evaluation dataset with transparent ranking metrics
- RAGAS cross-checks for ID-based precision and recall
- GitHub Actions CI with PostgreSQL migration verification

## Architecture

```mermaid
flowchart LR
    Client[API client] --> FastAPI[FastAPI routers]
    MCPClient[MCP client] --> MCPServer[KnowledgeOps MCP server]
    MCPServer --> FastAPI
    FastAPI --> PDF[PDF text extraction]
    FastAPI --> Redis[(Redis queue)]
    Redis --> Worker[RQ worker]
    Worker --> Services[Document-processing service]
    FastAPI --> Search[Semantic-search service]
    FastAPI --> Answer[LangGraph answer workflow]
    Answer --> Search
    Answer --> Prompt[Grounded prompt builder]
    Prompt --> Qwen[Local Qwen via llama.cpp and Outlines]
    Qwen --> Validation[Schema and citation validation]
    Services --> Chunker[Deterministic text chunker]
    Services --> Embeddings[Multilingual FastEmbed provider]
    Search --> Embeddings
    Services --> Repositories[Repository layer]
    Search --> Repositories
    Repositories --> ORM[SQLAlchemy ORM]
    ORM --> PostgreSQL[(PostgreSQL + pgvector)]
    Alembic[Alembic migrations] --> PostgreSQL
```

The API layer validates HTTP requests and translates domain errors into appropriate responses. Services coordinate processing behavior, repositories handle persistence, and SQLAlchemy models define the database relationships and constraints.

## Document lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> processing
    processing --> ready
    processing --> failed
    failed --> processing: retry
```

For PDF uploads, FastAPI extracts and validates the text, creates a `pending` document, enqueues only its UUID, and immediately returns `202 Accepted`. The RQ worker then creates its own database session and performs the following steps:

1. Transition the document from `pending` or `failed` to `processing`.
2. Split its content into deterministic overlapping chunks.
3. Generate one validated multilingual embedding for every chunk.
4. Persist each chunk with its index, source offsets, and vector.
5. Transition the document to `ready`.
6. On failure, roll back the active transaction, record the error, transition to `failed`, and re-raise the original exception.

## Grounded answer generation

LangGraph orchestrates the grounded-answer workflow behind `POST /workspaces/{workspace_id}/answer`. Each request carries its retrieved evidence through the graph. Conditional edges decide whether to generate an answer, return the fixed refusal, or retry generation.

1. Validate the question and requested retrieval limit.
2. Embed the question and retrieve workspace-scoped chunks with pgvector cosine distance.
3. Filter passages by the minimum evidence score. If no passage qualifies, return the fixed insufficient-context response without calling the model.
4. Assign temporary labels such as `S1` and `S2` to the qualifying passages and build a prompt that treats document text as untrusted evidence.
5. Generate a schema-constrained `GeneratedAnswer` with a local quantized Qwen model. If the model reports insufficient context, return the fixed refusal with an empty citation list.
6. Check citation IDs for missing, duplicate, or unknown labels. On the first validation failure, retry with the same passages and an explicit list of allowed labels. If citation validation fails again, return `502 Bad Gateway`.
7. Replace accepted labels with trusted chunk IDs, document IDs, content, and similarity scores from the retrieval results.

Outlines constrains the shape of the generated response; it does not establish factual correctness by itself. Grounding comes from retrieval, prompt rules, citation validation, and the refusal path. The current implementation reduces unsupported generation but does not claim to eliminate hallucinations.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Check API health |
| `POST` | `/workspaces` | Create a workspace |
| `GET` | `/workspaces` | List workspaces |
| `GET` | `/workspaces/{workspace_id}` | Retrieve one workspace |
| `PATCH` | `/workspaces/{workspace_id}` | Partially update a workspace |
| `DELETE` | `/workspaces/{workspace_id}` | Delete a workspace |
| `POST` | `/workspaces/{workspace_id}/documents` | Create a document in a workspace |
| `POST` | `/workspaces/{workspace_id}/documents/upload` | Upload a text-based PDF and enqueue background processing |
| `GET` | `/workspaces/{workspace_id}/documents` | List documents in a workspace |
| `GET` | `/documents/{document_id}` | Retrieve one document |
| `POST` | `/documents/{document_id}/process` | Process and persist document chunks |
| `POST` | `/workspaces/{workspace_id}/search` | Retrieve semantically similar chunks within a workspace |
| `POST` | `/workspaces/{workspace_id}/answer` | Generate a grounded answer with validated citations |

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` while the application is running.

## Quick start with Docker

Requirements:

- Docker Desktop or Docker Engine with Compose
- Git

Create the local environment file:

```powershell
Copy-Item .env.example .env
```

On macOS or Linux:

```bash
cp .env.example .env
```

Build and start Streamlit, the API, the worker, Redis, and PostgreSQL:

```bash
docker compose up --build -d
```

Compose waits for PostgreSQL and Redis to become healthy, applies all Alembic migrations, starts FastAPI on port `8000`, and runs an RQ worker for the `document-processing` queue. Open [Streamlit](http://127.0.0.1:8501) for the browser demo. The UI calls FastAPI at `http://api:8000` on the Compose network.

The API and worker use the shared Dockerfile, which includes C and C++ build tools so pip can compile `llama-cpp-python` when a compatible wheel is unavailable. The UI builds from its own Dockerfile. Building from source can take several minutes.

The first processing or search request downloads the configured FastEmbed model. The default multilingual model is approximately 250 MB and is cached for later use. The first answer request also downloads and initializes the configured GGUF answer model. The default Qwen2.5 3B Q5 model is approximately 2.4 GB, so the initial request is substantially slower than later requests.

Check the running services:

```bash
docker compose ps
```

Open the API documentation at `http://127.0.0.1:8000/docs`, or check API health:

```bash
curl http://127.0.0.1:8000/health
```

Stop the containers while preserving PostgreSQL data:

```bash
docker compose down
```

To also remove the local PostgreSQL and Redis volumes, use `docker compose down -v`.

## Example workflow

### Streamlit demo

1. Start the [Docker stack](#quick-start-with-docker). On a fresh database, create a workspace using `POST /workspaces` in [Swagger](http://127.0.0.1:8000/docs). Use `{"name": "Pine Harbor Demo"}` as the request body.
2. Open [Streamlit](http://127.0.0.1:8501), select the workspace, and upload the [Pine Harbor sample PDF](examples/pine-harbor-support-guide.pdf).
3. Click **Check status** until the page shows **Document ready**.
4. Ask **How long does a Pine Harbor password reset link last?** Expect **30 minutes**. Open the cited source to see the supporting passage. The first answer can take several minutes on CPU while the model downloads and initializes.

### Postman demo

Import the [KnowledgeOps API Smoke Test collection](examples/KnowledgeOps%20API%20Smoke%20Test.postman_collection.json). It defaults to `http://127.0.0.1:8000`. Run **List Workspaces** and set the collection's `workspace_id` to the workspace you want to use. In **Upload PDF**, select the bundled sample for the `file` form-data field and send the request. After `202 Accepted`, the script saves `document_id` for **Check Document Status**. Once the document reaches `ready`, send **Ask Grounded Question** and check the answer and citation.

### API workflow

Using the interactive documentation, the asynchronous PDF workflow is:

1. Create a workspace with `POST /workspaces`.
2. Upload a text-based PDF with `POST /workspaces/{workspace_id}/documents/upload`.
3. Receive `202 Accepted` with the new document in the `pending` state.
4. Poll `GET /documents/{document_id}` until the worker changes its status to `ready` or `failed`.
5. Search the workspace with `POST /workspaces/{workspace_id}/search` and a JSON body containing `query` and `limit`.
6. Ask a grounded question with `POST /workspaces/{workspace_id}/answer`.

The upload endpoint accepts text-based PDFs up to 10 MiB. Encrypted, malformed, scanned, and text-empty PDFs are rejected; OCR remains planned work. New documents begin in the `pending` state, and clients cannot directly set `status` or `processing_error`.

The JSON document endpoint and direct processing endpoint remain available for development, testing, and programmatic text ingestion.

Example search body:

```json
{
  "query": "How do I reset my password?",
  "limit": 5
}
```

The answer endpoint accepts the same request shape:

```json
{
  "query": "How do I reset my password?",
  "limit": 5
}
```

Its response contains the generated answer, an `insufficient_context` flag, and citations whose database metadata is supplied by the application rather than the language model.

## MCP integration

The optional KnowledgeOps Model Context Protocol (MCP) server gives compatible clients access to two workspace-scoped tools. Both accept `workspace_id` (a UUID), `query`, and an optional `limit` (default `3`).

| Tool | Returns |
| --- | --- |
| `search_documents` | Ranked passages with document and chunk IDs, source offsets, and similarity scores |
| `ask_question` | A grounded answer with validated citations, or an `insufficient_context` response with no citations |

The client launches [the MCP server](integrations/knowledgeops_mcp.py) as a local subprocess and exchanges MCP messages over standard input and output (stdio). The server forwards tool calls over HTTP to the running FastAPI service, reusing the same search and answer endpoints as the API and Streamlit demo.

1. Start the [Docker stack](#quick-start-with-docker). Follow the [Streamlit demo](#streamlit-demo) through **Document ready** to seed a workspace with the Pine Harbor sample PDF.
2. From the repository root, install the MCP dependencies in the Python environment that will launch the server.

   ```powershell
   python -m pip install -r requirements-mcp.txt
   ```

3. In your MCP client's local stdio server settings, set the command to the absolute path of that environment's Python executable and pass the absolute path to `integrations/knowledgeops_mcp.py` as its sole argument. The server defaults to `http://127.0.0.1:8000`. Set `KNOWLEDGEOPS_API_URL` in the server process environment if FastAPI is running at a different address.
4. Confirm the client lists both tools. Call `ask_question` with the workspace UUID, `query` set to `How long does a Pine Harbor password reset link last?`, and `limit` set to `1`. Expect **30 minutes** and a citation to the sample PDF. Call `search_documents` with the same arguments to see the ranked passage directly.

Keep the server and API in a trusted local environment. The API scopes queries to the supplied workspace UUID and currently has no workspace authentication.

## Observability

The Docker API and worker emit structured JSON logs using structlog. View recent records with:

```bash
docker compose logs --tail 50 api worker
```

HTTP request logs include `request_id`, `method`, `path`, `status_code`, and `duration_ms`. The middleware preserves a supplied `X-Request-ID` or generates a UUID and includes it in the response header when the request returns a response through the middleware. Use that ID to find the corresponding API log entry. An asynchronous upload's HTTP duration covers the upload and queue submission. The worker processes the job separately.

To smoke-test worker logging, upload a small text-based PDF through Swagger or Postman. The upload returns `202 Accepted` with a document ID. Send a fresh `GET /documents/{document_id}` until its status is `ready` or `failed`. In the worker logs, look for `document_processing_started` and `document_processing_completed` with the same `document_id`, then check the completion event's `chunk_count`. A processing failure produces a `document_processing_failed` event.

When retrieval returns no qualifying evidence, `answer_insufficient_evidence` records the workspace ID, number of retrieved results, best similarity score (or `null` for an empty result), and minimum score. The answer endpoint returns its insufficient-context response before invoking the model.

### Local tracing with OpenTelemetry and Jaeger

Tracing is opt-in. Set `KNOWLEDGEOPS_TRACING_ENABLED=1` in the process environment before starting the API or MCP server. Spans print to the console by default. The MCP server writes console spans to stderr because stdout carries MCP messages. Set `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` to send finished spans in batches to an OTLP/HTTP receiver.

From the repository root, start a local Jaeger container and PostgreSQL. Use the Python environment and `.env` from [local development](#local-development-without-the-api-container).

```powershell
docker run -d --rm --name knowledgeops-jaeger -p 127.0.0.1:16686:16686 -p 127.0.0.1:4318:4318 cr.jaegertracing.io/jaegertracing/jaeger:2.23.0
docker compose up -d db
python -m pip install -r requirements.txt
alembic upgrade head
$env:KNOWLEDGEOPS_TRACING_ENABLED = "1"
$env:OTEL_EXPORTER_OTLP_TRACES_ENDPOINT = "http://127.0.0.1:4318/v1/traces"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Use a workspace with the [Pine Harbor sample PDF](examples/pine-harbor-support-guide.pdf) in the `ready` state. In Postman, point the smoke-test collection's `base_url` to `http://127.0.0.1:8001`. Send **Ask Grounded Question** with the Pine Harbor password reset question, then with an unrelated question such as **What is the capital of Australia?**. Open [Jaeger](http://127.0.0.1:16686) and filter by service `knowledgeops-api` and operation `POST /workspaces/{workspace_id}/answer`.

- The supported question should show `answer.retrieve` and `answer.generate` under the HTTP span.
- A request with no qualifying evidence should show `answer.retrieve` with a qualifying source count of zero and skip generation.
- If the graph retries invalid citations, each generation attempt gets its own span. Generation spans record the attempt number, outcome, and citation count when available.

To trace both processes, install `requirements-mcp.txt` in the MCP client's Python environment. Configure the client to launch that Python executable with `-m integrations.knowledgeops_mcp` from the repository root. Pass the tracing flag and OTLP endpoint from the example above in the MCP subprocess environment, along with `KNOWLEDGEOPS_API_URL=http://127.0.0.1:8001`.

Call either MCP tool from the client. In Jaeger, select service `knowledgeops-mcp` and operation `tools/call ask_question` or `tools/call search_documents`. Open the matching trace and look for the `knowledgeops-api` HTTP span beneath `mcp.ask_question` or `mcp.search_documents`. The MCP server passes the active trace context in the outgoing HTTP headers.

Stop the local API with `Ctrl+C`. Stop the Jaeger container with `docker stop knowledgeops-jaeger`.

## Local development without the API container

Create and activate a Python 3.10 virtual environment, then install dependencies:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create `.env`, start PostgreSQL and Redis, and apply migrations:

```powershell
Copy-Item .env.example .env
docker compose up -d db redis
alembic upgrade head
```

Start the development server:

```powershell
uvicorn app.main:app --reload
```

The portable dependency configuration uses a CPU-compatible llama.cpp wheel. GPU acceleration requires a platform-specific llama.cpp build; for example, local development for this project was verified with the Vulkan wheel on an NVIDIA RTX 3070. `ANSWER_GPU_LAYERS=-1` enables full supported layer offload when the installed backend supports it.

In a second terminal with the virtual environment active, start the worker:

```powershell
rq worker document-processing --url redis://localhost:6379/0
```

Run the complete test suite:

```powershell
python -m pytest -q
```

## Project structure

```text
app/
  core/          Environment, logging, and tracing configuration
  db/            SQLAlchemy engine, session, and dependencies
  jobs/          Redis queue, worker startup, and background jobs
  middleware/    HTTP request logging and request IDs
  models/        ORM models and relationships
  repositories/  Persistence operations and status transitions
  routers/       FastAPI endpoints
  schemas/       Pydantic request and response models
  services/      Chunking, embeddings, processing, search, and grounded-answer workflows
alembic/         Versioned PostgreSQL migrations
tests/           Schema, model, repository, service, and API tests
evals/           Bilingual datasets, retrieval metrics, and baseline runner
examples/        Postman smoke-test collection and sample PDF
integrations/    Local MCP server for workspace search and cited answers
ui/              Streamlit demo and its container build
.github/         GitHub Actions CI workflow
compose.yaml     Local UI, API, worker, Redis, and PostgreSQL orchestration
Dockerfile       Shared API and worker container build
```

## Testing and CI

The test suite uses isolated in-memory SQLite databases for fast application tests. Expensive embedding and answer models are replaced with deterministic providers or mocks during automated tests. PostgreSQL-specific integration coverage runs against PostgreSQL 17 with pgvector, applies the complete Alembic migration history, and verifies real vector ranking plus workspace isolation.

Grounded-answer tests check that the graph skips generation when evidence is weak, retrieves passages once when retrying, and stops after two model calls if citations remain invalid.

A manual end-to-end smoke test also verified real FastEmbed retrieval, local Qwen generation, valid citations, and refusal of an unsupported question. On the development RTX 3070 system, a repeated warm answer request completed in approximately one second; this is a single hardware-specific observation rather than a formal benchmark.

Every push and pull request runs the CI workflow automatically.

### Retrieval evaluation

The optional evaluation dependencies are kept separate from the production runtime. Install them with:

```powershell
python -m pip install -r requirements-eval.txt
```

The baseline dataset contains English and Portuguese questions, stable logical source IDs, expected evidence, reference answers, and an unsupported question. The custom metrics report Hit@k, Precision@k, Recall@k, and reciprocal rank. A focused test cross-checks ID-based precision and recall against RAGAS 0.4.4; those RAGAS metrics currently use its legacy API because the collections API has no direct ID-based equivalent.

Start PostgreSQL, apply migrations, and run the real retrieval pipeline with:

```powershell
docker compose up -d db
alembic upgrade head
python -m evals.run_retrieval
```

The runner creates a temporary workspace, processes the dataset with the configured FastEmbed provider, executes every query through the production semantic-search service, prints per-case scores and aggregate JSON metrics, and deletes the temporary workspace afterward. Aggregate relevance metrics include only answerable cases; unsupported cases retain their ranked similarity scores for later threshold analysis.

The versioned top-two baseline contains five answerable cases and three unsupported cases across English and Portuguese. Its current results are:

| Metric | Result |
| --- | ---: |
| Hit@2 | 1.00 |
| Precision@2 | 0.60 |
| Recall@2 | 1.00 |
| Mean reciprocal rank | 1.00 |

Every answerable query ranked an expected source first, and the multi-source query returned both expected documents in its top two. The lowest top score among answerable cases was approximately `0.472`, while the highest top score among unsupported cases was approximately `0.141`. Based on that measured separation, grounded-answer generation provisionally requires a source score of at least `0.30`. Raw semantic-search results remain available for inspection; only weak evidence entering answer generation is filtered. This threshold is dataset-specific and should be reassessed as evaluation coverage grows.

## Design decisions

- **Explicit lifecycle transitions:** Invalid document states are rejected instead of silently overwritten.
- **Deterministic chunking:** Character-based windows make results repeatable and keep offsets aligned with the original source.
- **Source offsets:** Every stored chunk can be traced back to its exact location in the document.
- **Provider abstraction:** Processing and search depend on an embedding protocol rather than a specific model implementation.
- **Multilingual local inference:** The default FastEmbed model supports Portuguese and English without requiring a paid external API.
- **Cached model lifecycle:** FastAPI reuses one provider instance instead of loading the embedding model for every request.
- **Constrained local generation:** A quantized Qwen model runs locally, while Outlines constrains output to the `GeneratedAnswer` schema.
- **Trusted citation mapping:** The model emits temporary source labels only; UUIDs, content, and scores always come from retrieved application data.
- **Application-controlled refusal:** Unsupported questions return a fixed response with no citations instead of arbitrary model-written refusal text.
- **Evidence threshold before generation:** A provisional score floor derived from the bilingual baseline prevents weak retrieved passages from reaching the answer model while preserving raw search diagnostics.
- **Serialized local inference:** One cached answer model is protected by an in-process lock to avoid concurrent access to shared generation state on resource-constrained hardware.
- **Workspace-scoped retrieval:** Vector queries filter by workspace before ranking results, preventing cross-workspace leakage.
- **Layered responsibilities:** Routers handle HTTP, services coordinate workflows, and repositories own persistence.
- **Serializable background jobs:** Redis receives only document UUIDs; workers create their own database sessions and load current state from PostgreSQL.
- **Asynchronous upload contract:** PDF uploads return `202 Accepted` instead of holding an HTTP connection open during embedding inference.
- **Queue-failure cleanup:** If enqueueing fails after document creation, the pending row is removed and the API returns `503 Service Unavailable`.
- **Portable tests plus PostgreSQL verification:** SQLite keeps most tests fast, while CI exercises migrations and real pgvector operators.

## Roadmap

- OCR for scanned PDFs and additional file formats
- URL ingestion
- Word- or sentence-aware chunk boundaries
- Retrieval score thresholds and reranking
- Grounded-answer faithfulness, answer-quality, and citation-precision evaluation
- Dedicated inference service for multi-process or multi-host deployments
- Authentication and workspace ownership
- Processing metrics and dashboards
- Cloud deployment
