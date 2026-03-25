# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development commands

- Install dependencies: `pip install -r requirements.txt`
- Run the API locally: `uvicorn app.main:app --reload --port 8003`
- Health check: `curl http://localhost:8003/health`
- Open the interactive API docs at `http://localhost:8003/docs`
- There is no separate build step defined in the repo.
- No lint configuration is checked in (`ruff`, `black`, `mypy`, etc. are not configured here).
- No automated tests are checked in. There is no documented single-test command because the repository currently has no `tests/` directory or pytest configuration.

## Architecture overview

This repository is a small FastAPI service that analyzes ASR transcript segments for课堂“思政融入度” and returns a scored JSON report.

- `app/main.py` creates the FastAPI app, registers the analysis and lexicon routers, and exposes `GET /health`.
- `app/api/v1/routes/analysis.py` exposes `POST /v1/analysis/run`. The request flow is:
  1. `app/services/slicer.py` converts ordered ASR segments into overlapping time windows using `WINDOW_SECONDS` and `STEP_SECONDS`.
  2. `app/services/lexicon_filter.py` performs keyword matching against the 3-level lexicon to provide hints to the LLM.
  3. All slices are sent to the LLM via `app/services/llm_client.py` with keyword hints (if any).
  4. `app/services/analyzer.py` limits concurrent LLM calls with a module-level semaphore based on `LLM_MAX_CONCURRENCY`. Slices are processed in batches (batch_size = LLM_MAX_CONCURRENCY) to prevent memory issues with large inputs.
  5. `app/services/analyzer.py` derives `dimensions` from matched level-1 lexicon categories after the LLM confirms `has_ideology=True`; dimensions are not taken from free-form LLM output.
  6. `app/services/scorer.py` computes D1 density, D2 quality, D3 breadth, and the weighted total from `ScoringConfig`.
- `app/models/schemas.py` contains the full request/response schema surface, including ASR input, per-slice analysis, lexicon models, and optional per-request scoring overrides.
- `app/core/config.py` is the single source of runtime configuration via `.env` / environment variables. Important settings include `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MAX_CONCURRENCY`, `WINDOW_SECONDS`, `STEP_SECONDS`, `CIRCUIT_BREAKER_FAILURE_THRESHOLD`, `CIRCUIT_BREAKER_TIMEOUT_SECONDS`, and `LEXICON_SOURCE_URL`. Configuration can be hot-reloaded via `POST /v1/analysis/reload-config` without restarting the server.
- `app/services/llm_client.py` targets an OpenAI-compatible `/chat/completions` API with automatic retry (max 3 attempts, exponential backoff). Exceptions are logged and classified (timeout, HTTP error, parse error). Uses a global `httpx.AsyncClient` with connection pooling (max 100 connections, 20 keepalive) and separate timeouts (connect: 10s, read: 60s). Circuit breaker triggers after `CIRCUIT_BREAKER_FAILURE_THRESHOLD` consecutive failures and auto-recovers after `CIRCUIT_BREAKER_TIMEOUT_SECONDS`. Response parsing is fault-tolerant (validates dict structure and required fields). If all retries fail, the slice degrades to `{"has_ideology": false}` instead of failing the whole analysis request.
- `prompts/ideology_analysis.md` is read on every LLM call, so prompt edits take effect without restarting the server.
- `app/services/lexicon_filter.py` loads lexicon data once at import time, preferring `LEXICON_SOURCE_URL` and otherwise using `app/data/lexicon.json`. Lexicon CRUD endpoints mutate module-level in-memory state only.
- `app/api/v1/routes/lexicon.py` provides lexicon CRUD endpoints. There is no database, queue, or background worker in the current architecture.
- `app/services/metrics.py` collects LLM call metrics (success rate, latency percentiles, error counts). Metrics are exposed via `GET /v1/analysis/metrics`.
- `app/services/circuit_breaker.py` implements circuit breaker pattern to prevent cascading failures. Status is exposed via `GET /v1/analysis/circuit-breaker`.

## Important implementation notes

- Lexicon changes made through the API are not persisted to disk and are lost on restart; the process reloads from the remote source or local seed file.
- The analysis path assumes input segments are time-ordered because `total_seconds` is computed from the first and last segment in the request.
- The README is useful for example payloads and endpoint usage, but trust the code for behavior details. In particular, the current lexicon implementation is in-memory only.