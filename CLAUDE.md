# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current Status (Important)

- Legacy compatibility layers under `app/services/*` and `app/api/v1/routes/*` have been removed.
- Active implementation paths are:
  - `app/api/v1/*` (API version aggregation)
  - `app/modules/*` (business domains)
  - `app/infra/llm/*` (LLM infrastructure)
- The repository currently has no `tests/` directory and no pytest configuration.
- Docker assets are under `docker/`:
  - `docker/Dockerfile`
  - `docker/docker-compose.yml`
  - `docker/DOCKER.md`

## Development Commands

- Install dependencies: `pip install -r requirements.txt`
- Run locally: `uvicorn app.main:app --reload --port 8003`
- Health check: `curl http://localhost:8003/health`
- OpenAPI: `http://localhost:8003/docs`
- Docker build: `docker build -f docker/Dockerfile -t ideology-analysis:latest .`
- Docker compose: `docker compose -f docker/docker-compose.yml up -d`
- No dedicated build step.
- No repository lint/format config (`ruff` / `black` / `mypy` are not configured).

## Architecture Overview

This project is a FastAPI service that provides ideology analysis, blacklist detection, sensitive-word detection, stance checking, and value judgment.

### 1) Application Entry

- `app/main.py`
  - Creates FastAPI app
  - Registers `RequestIDMiddleware`
  - Mounts `v1` router from `app/api/v1/router.py`
  - Starts daily scheduler jobs at 02:00 for lexicon/blacklist/sensitive reload
  - Cleans scheduler and shared LLM `httpx.AsyncClient` on shutdown
  - Exposes `GET /health`

### 2) API Versioning and Routing

- `app/api/v1/router.py`
  - Owns the version prefix (`/v1`)
  - Includes all domain routers from `app/modules/*/router.py`
- `app/modules/*/router.py`
  - Own only domain prefixes (for example `/ideology-analysis`, `/blacklist`), without `/v1`
  - External API paths are still `/v1/*` after aggregation

### 3) Domain Modules

- Ideology: `app/modules/ideology/*`
  - Slice -> keyword prefilter -> LLM semantic analysis -> score (D1/D2/D3)
- Blacklist: `app/modules/blacklist/*`
  - Slice first, then keyword matching; supports category/keyword CRUD
- Sensitive: `app/modules/sensitive/*`
  - Segment keyword matching; optional LLM secondary semantic check
- Stance: `app/modules/stance/*`
  - One segment bound to one rule (1:1), with sensitivity modes
- Value Judgment: `app/modules/value_judgment/*`
  - Merge by time window, LLM classify abnormal type (0-5), aggregate result

### 4) LLM Infrastructure

- `app/infra/llm/client.py`
  - OpenAI-compatible `/chat/completions`
  - Retry with exponential backoff
  - Circuit breaker integration
  - Shared async `httpx.AsyncClient` pool
  - Request-scoped usage tracking via `ContextVar`
- `app/infra/llm/metrics.py`
  - LLM and API-level metrics

### 5) Configuration

- Single entry: `app/core/config.py`
- Source priority: environment variables > `.env` > `config.json` > code defaults
- Main items:
  - `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`
  - `LLM_MAX_CONCURRENCY`
  - `llm_retry.*` / `llm_http_client.*` / `batch.*`
  - `circuit_breaker.*`
  - `LEXICON_SOURCE_URL` / `BLACKLIST_SOURCE_URL` / `SENSITIVE_SOURCE_URL`
  - `business_limits.*`

## Important Implementation Notes

- Lexicon and blacklist CRUD update in-memory state and persist to local `app/data/*.json`.
- Successful remote loads (lexicon/blacklist/sensitive) are written back to local files as backup.
- Sensitive module currently has no CRUD API.
- `ideology_slices` in analysis response include only slices with `has_ideology=true`.
- Prompt files are loaded per request (hot update):
  - `app/prompts/ideology_analysis.md`
  - `app/prompts/stance_check.md`
  - `app/prompts/value_judgment.md`
  - `app/prompts/sensitive_secondary_check.md`
- README + `docker/DOCKER.md` are primary human docs; behavior should be verified from code.
