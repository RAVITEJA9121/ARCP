# AI Response Caching Platform

ARCP is a FastAPI MVP for a semantic response cache that sits between enterprise AI applications and local or network-hosted LLMs. It embeds incoming prompts, searches Postgres with pgvector for reusable answers, enforces tenant/department/project cache boundaries, and calls a configured local model when there is no valid cache hit.

## What Is Included

- `POST /v1/chat` semantic cache gateway.
- `POST /v1/cache/invalidate` TTL-friendly cache invalidation.
- `GET /v1/analytics/summary` basic request, hit-rate, and savings estimates.
- OpenAI-compatible and Ollama chat adapters.
- Gemini API chat adapter for hosted Gemma/Gemini models.
- OpenAI-compatible and Ollama embedding adapters.
- Postgres + pgvector + Ollama embedding Docker Compose setup.
- Alembic migration for cache entries and request logs.

## Configuration

Copy `.env.example` to `.env` and adjust for your local or in-network model hosts.

```bash
cp .env.example .env
```

For Gemma through an OpenAI-compatible server such as vLLM, LocalAI, or LM Studio:

```env
CHAT_PROVIDER=openai_compatible
CHAT_BASE_URL=http://host.docker.internal:8001
CHAT_MODEL=gemma
```

For Gemma through Ollama:

```env
CHAT_PROVIDER=ollama
CHAT_BASE_URL=http://host.docker.internal:11434
CHAT_MODEL=gemma
```

For Gemma through the Gemini API:

```env
CHAT_PROVIDER=gemini
CHAT_MODEL=gemma-4-31b-it
GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_API_METHOD=streamGenerateContent
GEMINI_THINKING_LEVEL=HIGH
GEMINI_ENABLE_GOOGLE_SEARCH=true
```

This maps to the Gemini `models/{model}:streamGenerateContent?key={GEMINI_API_KEY}` REST endpoint.

Embeddings default to the Docker-managed Ollama service. Compose pulls `nomic-embed-text` into the `ollama` container before starting the API:

```env
EMBEDDING_PROVIDER=ollama
EMBEDDING_BASE_URL=http://ollama:11434
EMBEDDING_MODEL=nomic-embed-text
```

If you already run an OpenAI-compatible embedding server, switch the provider:

```env
EMBEDDING_PROVIDER=openai_compatible
EMBEDDING_BASE_URL=http://host.docker.internal:8002
EMBEDDING_MODEL=your-embedding-model
```

## Run Locally With Docker

```bash
docker compose up --build
```

The API will be available at `http://localhost:8000`. The first run can take a few minutes while Docker downloads the Ollama image and pulls the embedding model.

## Smoke Test Without a Real LLM

Use the smoke overlay to run Postgres, the API, and a deterministic local mock AI server. This verifies the full cache path without requiring Gemma or an embedding server to be online.

```bash
docker compose -f docker-compose.yml -f docker-compose.smoke.yml up --build
```

In another terminal:

```bash
sh scripts/smoke_test.sh
```

## Example Request

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: demo-1" \
  -d '{
    "user_id": "u123",
    "tenant_id": "acme",
    "department": "engineering",
    "project_id": "platform",
    "prompt": "How do I deploy Django on AKS?",
    "metadata": {"document_fingerprint": "aks-runbook-v1"}
  }'
```

The first request should return `"source": "llm"`. A semantically similar later request in the same compatible scope can return `"source": "cache"`.

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
pytest
```

## Access Control Model

The MVP uses metadata RBAC:

- Tenant and department must match exactly.
- A request without `project_id` can only reuse unscoped cache entries.
- A request with `project_id` can reuse entries from that project plus department-level entries where `project_id` is `null`.

JWT/SSO validation is intentionally out of scope for this first build.

## pgvector Note

The MVP stores embeddings in a dimension-flexible `vector` column so you can switch local embedding models from environment configuration without rewriting the initial migration. For larger datasets, add a follow-up migration with a fixed-dimension vector column or expression index that matches the selected embedding model.
