# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## Current Status (Important)

- 历史兼容层 `app/services/*`、`app/api/v1/routes/*` 已移除。
- 当前有效实现目录：`app/api/v2/*`（版本路由聚合） + `app/modules/*`（业务域） + `app/infra/llm/*`（LLM 基础设施）。
- 仓库当前没有 `tests/` 目录，也没有 pytest 配置。
- Docker 相关文件已收拢到 `docker/` 目录：
  - `docker/Dockerfile`
  - `docker/docker-compose.yml`
  - `docker/DOCKER.md`

## Development Commands

- 安装依赖：`pip install -r requirements.txt`
- 本地启动：`uvicorn app.main:app --reload --port 8003`
- 健康检查：`curl http://localhost:8003/health`
- OpenAPI：`http://localhost:8003/docs`
- Docker build：`docker build -f docker/Dockerfile -t ideology-eval:latest .`
- Docker compose：`docker compose -f docker/docker-compose.yml up -d`
- 无单独 build 步骤。
- 无仓库内 lint/format 配置（`ruff`/`black`/`mypy` 等未配置）。

## Architecture Overview

本项目是一个 FastAPI 服务，核心能力包括：思政分析、黑名单检测、敏感词检测、立场检测、价值判断。

### 1) Application Entry

- `app/main.py`
  - 注册 `v2` 路由聚合：`app/api/v2/router.py`
  - 注册 `RequestIDMiddleware`
  - 启动定时任务（每天 02:00）刷新词库、黑名单、敏感词库
  - 关闭时清理 scheduler 与 LLM `httpx.AsyncClient`
  - 提供 `GET /health`（返回熔断状态、词库/黑名单加载状态）
- 注意：限流代码（`slowapi`）当前是注释状态，默认未启用。

- 路由版本说明：
  - 各业务模块 `app/modules/*/router.py` 只维护业务前缀（不带 `/v2`）
  - 对外统一通过 `app/api/v2/router.py` 挂载为 `/v2/*`

### 2) Request Tracking

- `app/middleware/request_id.py`
  - 每请求生成/透传 `X-Request-ID`
  - 请求结束时在响应头返回 `X-Request-ID`

### 3) Ideology Eval Module (`/v2/ideology-eval`)

- 路由：`app/modules/ideology_eval/router.py`
  - `POST /run`
  - `GET /metrics`
  - `GET /circuit-breaker`
  - `POST /reload-config`
  - `GET/PUT /lexicon`
  - `POST /lexicon/webhook/reload`
  - 词库 CRUD（一级/二级/关键词）

- 主流程：
  1. `app/shared/slicing.py` 做无重叠贪婪切片（`app/modules/ideology_eval/slicer.py` 为兼容导出层）。
  2. `app/modules/ideology_eval/analyzer.py` 先做词库粗筛；未命中切片跳过 LLM。
  3. 命中切片调用 `app/infra/llm/client.py`，并发受 `LLM_MAX_CONCURRENCY` 信号量限制。
  4. LLM 返回 `has_ideology / naturalness / summary / evidence / highlights`。
  5. `dimensions` 由命中关键词的二级分类推导，不依赖 LLM 自由输出。
  6. `app/modules/ideology_eval/scorer.py` 计算 D1/D2/D3 与总分。

- 输入限制（usecase 实现）：
  - `segments <= 10000`
  - 单段文本长度 `<= 5000`
  - `window_seconds <= 600`

### 4) Blacklist Module (`/v2/blacklist`)

- 路由：`app/modules/blacklist/router.py`
  - `GET /`
  - `POST /check`
  - `POST /webhook/reload`
  - 分类/关键词 CRUD
- 检测逻辑：先切片后关键词匹配（`app/modules/blacklist/usecase.py` + `repository.py`）。

### 5) Sensitive Module (`/v2/sensitive`)

- 路由：`app/modules/sensitive/router.py`
  - `GET /`
  - `POST /check`
  - `POST /webhook/reload`
- 能力：
  - 默认逐 segment 关键词匹配（不切片）
  - `secondary_check=true` 时启用 LLM 二次语义验证
- 数据源：支持 `SENSITIVE_SOURCE_URL` 远端加载，失败降级本地 `app/data/sensitive.json`。

### 6) Stance Module (`/v2/ideology-stance`)

- 路由：`app/modules/stance/router.py`
  - `POST /check`
- 特性：每个 segment 绑定一条 rule（1:1），支持敏感度档位：
  - `高灵敏度` / `均衡模式` / `低灵敏度`

### 7) Value Judgment Module (`/v2/value-judgment`)

- 路由：`app/modules/value_judgment/router.py`
  - `POST /check`
- 流程：
  - 按 `window_seconds` 合并短句
  - 调用 LLM 判定异常类型（0-5）
  - 返回分类型聚合结果与 usage

### 8) LLM Infrastructure

- `app/infra/llm/client.py`
  - OpenAI 兼容 `/chat/completions`
  - 自动重试（指数退避）
  - 熔断器集成（`app/infra/llm/circuit_breaker.py`）
  - 全局异步连接池（`httpx.AsyncClient`）
  - 使用 `ContextVar` 统计请求级 usage
- `app/infra/llm/metrics.py`
  - 记录 LLM 与服务接口成功率、延迟、错误计数

### 9) Configuration

- 单一配置入口：`app/core/config.py`
- 配置来源优先级：环境变量 > `.env` > `config.json` > 代码默认值
- 约定：
  - 环境相关、会变化参数放 `.env`
  - 不常变化业务参数放 `config.json`
- 关键项：
  - `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`
  - `LLM_MAX_CONCURRENCY`
  - `llm_retry.max_retries` / `llm_retry.retry_base_seconds`
  - `llm_http_client.*` / `batch.*`
  - `circuit_breaker.failure_threshold` / `circuit_breaker.timeout_seconds`
  - `IDEOLOGY_LEXICON_SOURCE_URL` / `BLACKLIST_SOURCE_URL` / `SENSITIVE_SOURCE_URL`
  - 各接口 timeout 与 batch size
  - 输入限制：`business_limits.max_segments` / `business_limits.max_window_seconds` / `business_limits.max_segment_text_length_*`

## Important Implementation Notes

- 词库与黑名单 CRUD 不仅改内存，也会持久化到本地文件（`app/data/*.json`）。
- 远端词库/黑名单/敏感词加载成功后会写回本地文件作为备份。
- 敏感词模块当前无 CRUD API。
- 思政分析结果中的 `ideology_slices` 仅返回 `has_ideology=true` 的切片。
- 黑名单检测是独立接口，不并入思政分析响应。
- 切片按输入顺序处理；`total_seconds` 基于全体 segment 的 `max(end)-min(start)` 计算。
- 提示词文件按请求读取，支持热更新：
  - `app/prompts/ideology_eval.md`
  - `app/prompts/stance_check.md`
  - `app/prompts/value_judgment.md`
  - `app/prompts/sensitive_secondary_check.md`
- 项目文档以 `README.md` 与 `docker/DOCKER.md` 为入口，行为以代码为准。
