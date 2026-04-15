# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## Current Status (Important)

- Legacy compatibility layers under `app/services/` and `app/api/v1/routes/` have been removed.
- Active implementation paths are `app/modules/*` (business domains) and `app/infra/llm/*` (LLM infrastructure).
- The `tests/` directory and test-related helper files are removed from this repository snapshot.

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

- `app/main.py` creates the FastAPI app with request ID middleware and API rate limiting (60/min per IP). Registers analysis, blacklist, stance, value judgment, and sensitive routers. Exposes enhanced `GET /health` with detailed status. Configures daily scheduled task (02:00) to auto-reload lexicon, blacklist, and sensitive word list. The lifespan context manager handles startup (scheduler initialization) and shutdown (scheduler cleanup, HTTP client cleanup).
- `app/middleware/request_id.py` provides request tracking with unique UUID for each request. Logs request start/end with duration. Returns `X-Request-ID` in response headers.
- `app/modules/ideology/router.py` exposes思政分析和词库管理接口：
  - `POST /v1/ideology-analysis/run` - 思政融入度分析（输入限制：segments ≤ 10000 条，单个 segment 文本 ≤ 5000 字符，window_seconds ≤ 600）。返回包含 usage (token 统计)。
  - `GET /v1/ideology-analysis/metrics` - 获取服务调用统计（LLM 和各接口的成功率、延迟等）
  - `GET /v1/ideology-analysis/circuit-breaker` - 获取熔断器状态
  - `POST /v1/ideology-analysis/reload-config` - 热重载配置
  - `GET /v1/ideology-analysis/lexicon` - 获取词库
  - `PUT /v1/ideology-analysis/lexicon` - 替换整个词库
  - `POST /v1/ideology-analysis/lexicon/webhook/reload` - 重新加载词库
  - 以及完整的词库 CRUD 管理接口（一级分类、二级分类、关键词增删改）。CRUD 操作自动持久化到本地文件。
  The analysis request flow is:
  1. `app/modules/ideology/slicer.py` converts ordered ASR segments into non-overlapping slices using greedy accumulation. Single segments >= `window_seconds` become their own slice; short segments are merged until accumulated duration >= `window_seconds`. The `window_seconds` parameter (default 60) is specified per request in `ASRInput`.
  2. `app/modules/ideology/analyzer.py` performs two-stage analysis: (a) keyword pre-filtering via `lexicon_filter.filter_slice()` - slices with no keyword matches skip LLM and are marked `has_ideology=false`; (b) for slices with keyword matches, matched keywords with 3-level structure are passed to LLM for semantic analysis. Loads prompt from `app/prompts/ideology_analysis.md` on every call for hot updates.
  3. `app/infra/llm/client.py` is a generic LLM client that accepts `user_message`, `system_prompt`, and optional `context`. It throws `ServiceUnavailableException` on failure instead of degrading. The matched keyword context is passed as the `context` parameter.
  4. `app/modules/ideology/analyzer.py` limits concurrent LLM calls with a module-level semaphore based on `LLM_MAX_CONCURRENCY`. Slices are processed in batches to prevent memory issues with large inputs. If LLM call fails, the slice degrades to `has_ideology=false`.
  5. LLM returns structured JSON with `has_ideology`, `naturalness` (融合自然度: 高/中/低), `summary` (brief summary), `evidence` (reasoning), and `highlights` (text excerpts for frontend highlighting). The `dimensions` field is derived from matched keywords' level-2 categories.
  6. `app/modules/ideology/scorer.py` computes D1 density (merged ideology time / baseline), D2 quality (based on `naturalness`), D3 breadth (unique level-2 categories count), and weighted total from `ScoringConfig`.
- `app/models/schemas.py` contains the full request/response schema surface, including ASR input (with `window_seconds` parameter, no `course_id`), per-slice analysis (with `naturalness`, `summary`, `highlights`), lexicon models, blacklist models, stance checking models, and optional per-request scoring overrides. The `AnalysisReport` does not include `blacklist_hits`.
- `app/core/config.py` is the single source of runtime configuration via `.env` / environment variables. Important settings include `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MAX_CONCURRENCY`, `CIRCUIT_BREAKER_FAILURE_THRESHOLD`, `CIRCUIT_BREAKER_TIMEOUT_SECONDS`, `LEXICON_SOURCE_URL`, and `BLACKLIST_SOURCE_URL`. Configuration can be hot-reloaded via `POST /v1/ideology-analysis/reload-config` without restarting the server.
- `app/infra/llm/client.py` is a generic LLM client that targets an OpenAI-compatible `/chat/completions` API with automatic retry (max 3 attempts, exponential backoff). Accepts `user_message`, `system_prompt`, and optional `context` parameters. Throws `ServiceUnavailableException` on failure instead of degrading. Uses a global `httpx.AsyncClient` with connection pooling (max 100 connections, 20 keepalive) and separate timeouts (connect: 10s, read: 60s). Circuit breaker triggers after `CIRCUIT_BREAKER_FAILURE_THRESHOLD` consecutive failures and auto-recovers after `CIRCUIT_BREAKER_TIMEOUT_SECONDS`. Response parsing is fault-tolerant (validates dict structure and required fields). HTTP client is properly closed on application shutdown via `close_http_client()`.
- `app/prompts/ideology_analysis.md` is read on every LLM call, so prompt edits take effect without restarting the server. The prompt no longer includes a lexicon summary; matched keywords are passed dynamically in the user message.
- `app/modules/ideology/repository.py` loads lexicon data once at startup, preferring `LEXICON_SOURCE_URL` and otherwise using `app/data/lexicon.json`. When remote load succeeds, the data is persisted to local file. Provides `filter_slice()` for keyword pre-filtering and `reload_from_source()` for manual/scheduled refresh with error handling (returns current lexicon on failure to prevent service interruption). Lexicon CRUD endpoints mutate module-level in-memory state only (not persisted to disk).
- `app/modules/blacklist/repository.py` loads blacklist data once at startup, preferring `BLACKLIST_SOURCE_URL` and otherwise using `app/data/blacklist.json`. When remote load succeeds, the data is persisted to local file. Provides `filter_slices()` for detecting blacklist keywords in slices and `reload_from_source()` for manual/scheduled refresh with error handling. Thread-safe with RLock. Includes CRUD functions: `add_category()`, `delete_category()`, `add_keywords()`, `delete_keywords()` (in-memory only, not persisted to disk).
- `app/modules/sensitive/repository.py` loads sensitive word data from local file `app/data/sensitive.json` only (no remote URL). Provides `filter_slices()` for detecting sensitive keywords per segment (no slicing/merging) and `reload_from_source()` for manual/scheduled refresh. Thread-safe with RLock. No CRUD operations.
- `app/modules/blacklist/router.py` provides blacklist detection and management:
  - `GET /v1/blacklist` - 获取完整黑名单
  - `POST /v1/blacklist/check` - 黑名单检测接口（合并短片段后检测）
  - `POST /v1/blacklist/webhook/reload` - 重新加载黑名单
  - 以及完整的黑名单 CRUD 管理接口（分类、关键词增删）
- `app/modules/sensitive/router.py` provides sensitive word detection:
  - `GET /v1/sensitive` - 获取完整敏感词库
  - `POST /v1/sensitive/check` - 敏感词检测（逐条 segment 匹配，不合并短片段，无 window_seconds 参数）
  - `POST /v1/sensitive/webhook/reload` - 重新加载敏感词库
- `app/modules/stance/router.py` provides `POST /v1/ideology-stance/check` for stance checking based on LLM semantic analysis. Uses 1:1 mapping - each segment has its own rule (name + definition). Takes sensitivity level (high/balanced/low) as input, returns violation detection results with confidence levels and evidence.
- `app/modules/value_judgment/router.py` provides `POST /v1/value-judgment/check` for value judgment analysis:
  - Accepts `course_name`, `segments` (list of TextSegment with start_time, end_time, text), and optional `window_seconds` (default 60s)
  - Merges short segments into longer chunks based on time window using `build_part_lines()`
  - Sends merged text (without time info) to LLM for analysis
  - LLM returns abnormal_type (1-5) and reason; type 0 indicates LLM refusal
  - Returns merged text with start_time, end_time, abnormal_type, and reason
  - Loads prompt from `app/prompts/value_judgment.md` on every call for hot updates
- `app/modules/stance/usecase.py` performs LLM-based stance checking against custom rules with configurable sensitivity levels. Loads prompt from `app/prompts/stance_check.md` on every call for hot updates. Uses the generic `llm_client.call_llm()` interface.
- `app/infra/llm/metrics.py` collects LLM call metrics (success rate, latency percentiles, error counts). Metrics are exposed via `GET /v1/ideology-analysis/metrics`.
- `app/infra/llm/circuit_breaker.py` implements circuit breaker pattern to prevent cascading failures with thread-safe state management using `threading.Lock`. Status is exposed via `GET /v1/ideology-analysis/circuit-breaker`.

## Important implementation notes

- Lexicon and blacklist changes made through CRUD APIs are in-memory only and not persisted to disk. They are lost on restart; the process reloads from the remote source or local seed file.
- When remote lexicon/blacklist loads successfully, the data is automatically persisted to local file (`app/data/lexicon.json` or `app/data/blacklist.json`) as a backup.
- The analysis path assumes input segments are time-ordered because `total_seconds` is computed from the first and last segment in the request.
- Blacklist detection is a separate interface (`POST /v1/blacklist/check`) and is not included in the ideology analysis response.
- Stance checking uses 1:1 mapping - each segment must specify its own rule to check against.
- Input validation: ideology analysis accepts max 10000 segments, each segment max 5000 characters; stance checking accepts max 10000 characters per segment.
- The README is useful for example payloads and endpoint usage, but trust the code for behavior details.
