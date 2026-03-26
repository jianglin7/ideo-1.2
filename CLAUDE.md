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

This repository is a small FastAPI service that analyzes ASR transcript segments for课堂”思政融入度” and returns a scored JSON report.

- `app/main.py` creates the FastAPI app, registers the analysis and lexicon routers, exposes `GET /health`, and configures a daily scheduled task (02:00) to auto-reload lexicon from remote source. The lifespan context manager handles startup (scheduler initialization) and shutdown (scheduler cleanup, HTTP client cleanup).
- `app/api/v1/routes/analysis.py` exposes `POST /v1/analysis/run`. The request flow is:
  1. `app/services/blacklist_filter.py` checks original ASR segments against blacklist keywords (two-level structure: category > keywords) and returns hits with timestamp and text.
  2. `app/services/slicer.py` converts ordered ASR segments into non-overlapping slices using greedy accumulation. Single segments >= `window_seconds` become their own slice; short segments are merged until accumulated duration >= `window_seconds`. The `window_seconds` parameter (default 120) is specified per request in `ASRInput`.
  2. `app/services/analyzer.py` performs two-stage analysis: (a) keyword pre-filtering via `lexicon_filter.filter_slice()` - slices with no keyword matches skip LLM and are marked `has_ideology=false`; (b) for slices with keyword matches, matched keywords with 3-level structure are passed to LLM for semantic analysis.
  3. `app/services/llm_client.py` targets an OpenAI-compatible `/chat/completions` API. The matched keyword context is appended to the user message (e.g., “检测到以下思政关键词：\n- 自主研发（家国情怀 > 大国重器）”).
  4. `app/services/analyzer.py` limits concurrent LLM calls with a module-level semaphore based on `LLM_MAX_CONCURRENCY`. Slices are processed in batches to prevent memory issues with large inputs.
  5. LLM returns structured JSON with `has_ideology`, `naturalness` (融合自然度: 高/中/低), `summary` (brief summary), `evidence` (reasoning), and `highlights` (text excerpts for frontend highlighting). The `dimensions` field is derived from matched keywords' level-2 categories.
  6. `app/services/scorer.py` computes D1 density (merged ideology time / baseline), D2 quality (based on `naturalness`), D3 breadth (unique level-2 categories count), and weighted total from `ScoringConfig`.
- `app/models/schemas.py` contains the full request/response schema surface, including ASR input (with `window_seconds` parameter), per-slice analysis (with `naturalness`, `summary`, `highlights`), lexicon models, and optional per-request scoring overrides.
- `app/core/config.py` is the single source of runtime configuration via `.env` / environment variables. Important settings include `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MAX_CONCURRENCY`, `CIRCUIT_BREAKER_FAILURE_THRESHOLD`, `CIRCUIT_BREAKER_TIMEOUT_SECONDS`, and `LEXICON_SOURCE_URL`. Configuration can be hot-reloaded via `POST /v1/analysis/reload-config` without restarting the server.
- `app/services/llm_client.py` targets an OpenAI-compatible `/chat/completions` API with automatic retry (max 3 attempts, exponential backoff). Exceptions are logged and classified (timeout, HTTP error, parse error). Uses a global `httpx.AsyncClient` with connection pooling (max 100 connections, 20 keepalive) and separate timeouts (connect: 10s, read: 60s). Circuit breaker triggers after `CIRCUIT_BREAKER_FAILURE_THRESHOLD` consecutive failures and auto-recovers after `CIRCUIT_BREAKER_TIMEOUT_SECONDS`. Response parsing is fault-tolerant (validates dict structure and required fields). If all retries fail, the slice degrades to `{"has_ideology": false}` instead of failing the whole analysis request. HTTP client is properly closed on application shutdown via `close_http_client()`.
- `prompts/ideology_analysis.md` is read on every LLM call, so prompt edits take effect without restarting the server. The prompt no longer includes a lexicon summary; matched keywords are passed dynamically in the user message.
- `app/services/lexicon_filter.py` loads lexicon data once at startup, preferring `LEXICON_SOURCE_URL` and otherwise using `app/data/lexicon.json`. Provides `filter_slice()` for keyword pre-filtering and `reload_from_source()` for manual/scheduled refresh with error handling (returns current lexicon on failure to prevent service interruption). Lexicon CRUD endpoints mutate module-level in-memory state only.
- `app/services/blacklist_filter.py` loads blacklist data once at startup, preferring `BLACKLIST_SOURCE_URL` and otherwise using `app/data/blacklist.json`. Provides `filter_segments()` for detecting blacklist keywords in original ASR segments and `reload_from_source()` for manual/scheduled refresh with error handling. Thread-safe with RLock.
- `app/api/v1/routes/lexicon.py` provides lexicon CRUD endpoints and `POST /v1/lexicon/webhook/reload` for remote-triggered lexicon refresh. There is no database, queue, or background worker in the current architecture.
- `app/api/v1/routes/blacklist.py` provides `GET /v1/blacklist` to retrieve blacklist data and `POST /v1/blacklist/webhook/reload` for remote-triggered blacklist refresh.
- `app/api/v1/routes/stance.py` provides `POST /v1/stance/check` for stance checking based on LLM semantic analysis. Takes text, rules (name + definition), and sensitivity level (high/balanced/low) as input, returns violation detection results with confidence levels.
- `app/services/stance_checker.py` performs LLM-based stance checking against custom rules with configurable sensitivity levels.
- `app/services/metrics.py` collects LLM call metrics (success rate, latency percentiles, error counts). Metrics are exposed via `GET /v1/analysis/metrics`.
- `app/services/circuit_breaker.py` implements circuit breaker pattern to prevent cascading failures with thread-safe state management using `threading.Lock`. Status is exposed via `GET /v1/analysis/circuit-breaker`.

## Important implementation notes

- Lexicon changes made through the API are not persisted to disk and are lost on restart; the process reloads from the remote source or local seed file.
- The analysis path assumes input segments are time-ordered because `total_seconds` is computed from the first and last segment in the request.
- The README is useful for example payloads and endpoint usage, but trust the code for behavior details. In particular, the current lexicon implementation is in-memory only.