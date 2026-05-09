# 思政分析服务（ideo）

面向课堂 ASR 文本的多能力分析服务，当前提供：

- 思政融入度分析（切片 + 词库粗筛 + LLM 精分析 + 三维评分）
- 黑名单检测
- 敏感词检测（可选 LLM 二次语义校验）
- 立场检测（按片段 1:1 自定义规则）
- 价值判断检测
- 思政红线检测（黑名单实体库 AND 命中 + 三种研判方式：规则直判 / LLM 立场 / LLM 上下文）

## 1. 当前代码状态

- 主要业务代码位于 `app/modules/*`
- LLM 基础设施位于 `app/infra/llm/*`
- API 版本聚合入口位于 `app/api/v2/router.py`
- 旧兼容层（`app/services/`、`app/api/v2/routes/`）不再使用
- 仓库当前无 `tests/` 目录，也没有单测命令

## 2. 快速开始

### 2.1 安装依赖

```bash
pip install -r requirements.txt
```

### 2.2 配置环境变量

复制并编辑 `.env`（可参考 `.env.example`）：

```bash
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-xxx
LLM_MODEL=gpt-4o-mini
```

可选：编辑项目根目录 `config.json` 配置低频变更业务参数（已分组）。

```json
{
  "business_limits": {
    "max_segments": 10000,
    "max_window_seconds": 600
  },
  "timeouts": {
    "request_timeout_seconds": 300,
    "ideology_eval_timeout_seconds": 300
  },
  "circuit_breaker": {
    "failure_threshold": 10,
    "timeout_seconds": 60
  }
}
```

### 2.3 启动服务

```bash
uvicorn app.main:app --reload --port 8003
```

- OpenAPI 文档：`http://localhost:8003/docs`
- 健康检查：`http://localhost:8003/health`

### 2.4 健康检查示例

```bash
curl http://localhost:8003/health
```

返回结构示例：

```json
{
  "status": "ok",
  "llm": {
    "circuit_breaker": "closed",
    "failure_count": 0
  },
  "lexicon": {
    "loaded": true,
    "categories_count": 6
  },
  "blacklist": {
    "loaded": true,
    "categories_count": 4
  }
}
```

## 3. 核心架构

### 3.1 请求链路

- `app/main.py`
  - 注册 `v2` 聚合路由（`app/api/v2/router.py`）
  - 注册 `RequestIDMiddleware`，每个请求返回 `X-Request-ID`
  - 生命周期内启动定时任务：每天 `02:00` 自动刷新词库/黑名单/敏感词库
  - 服务关闭时清理调度器与 LLM HTTP 客户端
- 路由版本规则
  - `app/api/v2/router.py` 统一维护版本前缀 `/v2`
  - `app/modules/*/router.py` 只维护业务前缀（不带 `/v2`）

### 3.2 思政分析主流程

1. 按 `window_seconds` 对 ASR 切片（无重叠贪婪累积）
2. 词库关键词粗筛（未命中直接跳过 LLM）
3. 命中片段调用 LLM（带命中关键词上下文）
4. 生成每片段结果：`has_ideology`、`naturalness`、`summary`、`evidence`、`highlights`
5. 计算评分：
   - D1 时间密度
   - D2 融入质量（高/中/低映射）
   - D3 维度广度（命中二级分类数）

### 3.3 LLM 基础设施

- OpenAI 兼容 `/chat/completions`
- 自动重试（指数退避）
- 熔断器（`closed/open/half_open`）
- 全局异步 `httpx.AsyncClient` 连接池复用
- 记录 LLM 与接口级 metrics

## 4. 项目结构（精简）

```text
app/
  main.py
  api/
    v1/
      router.py
  core/
    config.py
    exceptions.py
  middleware/
    request_id.py
  infra/llm/
    client.py
    metrics.py
    circuit_breaker.py
  modules/
    ideology_eval/
    ideology_redline/
    blacklist/
    sensitive/
    stance/
    value_judgment/
  prompts/
    ideology_eval.md
    ideology_redline_stance_check.md
    ideology_redline_context_check.md
    stance_check.md
    value_judgment.md
    sensitive_secondary_check.md
  data/
    ideology_lexicon.json
    ideology_redline_rules.json
    blacklist.json
    sensitive.json
config.json
```

## 5. 配置项

> 来源：`app/core/config.py`
> 加载优先级：环境变量 > `.env` > `config.json` > 代码默认值

### 5.1 LLM 与并发

- `LLM_BASE_URL`
- `LLM_API_KEY`
- `LLM_MODEL`
- `LLM_MAX_CONCURRENCY`（默认 `20`）

### 5.2 LLM 重试与 HTTP（`config.json`）

- `llm_retry.max_retries`（默认 `3`）
- `llm_retry.retry_base_seconds`（默认 `1.0`）
- `llm_http_client.connect_timeout_seconds`（默认 `10.0`）
- `llm_http_client.read_timeout_seconds`（默认 `60.0`）
- `llm_http_client.write_timeout_seconds`（默认 `10.0`）
- `llm_http_client.pool_timeout_seconds`（默认 `5.0`）
- `llm_http_client.max_connections`（默认 `100`）
- `llm_http_client.max_keepalive_connections`（默认 `20`）

### 5.3 业务超时（`config.json` -> `timeouts`）

- `timeouts.request_timeout_seconds`（默认 `300.0`）
- `timeouts.ideology_eval_timeout_seconds`（默认 `300.0`）
- `timeouts.stance_timeout_seconds`（默认 `300.0`）
- `timeouts.value_judgment_timeout_seconds`（默认 `300.0`）
- `timeouts.sensitive_timeout_seconds`（默认 `300.0`）
- `timeouts.ideology_redline_timeout_seconds`（默认 `300.0`）

### 5.4 批处理与指标

- `batch.sensitive_secondary_batch_size`（默认 `20`）
- `batch.value_judgment_review_batch_size`（默认 `15`）
- `batch.value_judgment_initial_batch_size`（默认 `50`）
- `METRICS_MAX_RECORDS`（默认 `10000`）

### 5.5 熔断与远程源

- `circuit_breaker.failure_threshold`（默认 `10`）
- `circuit_breaker.timeout_seconds`（默认 `60`）
- `IDEOLOGY_LEXICON_SOURCE_URL`
- `BLACKLIST_SOURCE_URL`
- `SENSITIVE_SOURCE_URL`
- `IDEOLOGY_REDLINE_RULES_SOURCE_URL`（思政红线规则库远端，留空则只用本地 `app/data/ideology_redline_rules.json`）
- `ideology_redline_context_window_segments`（默认 `3`，`llm_context` 模式上下文取前后各 N 段切片）

### 5.6 业务输入上限（`config.json` -> `business_limits`）

- `business_limits.max_segments`（默认 `10000`）
- `business_limits.max_window_seconds`（默认 `600`）
- `business_limits.max_segment_text_length_short`（默认 `5000`，用于思政/黑名单/敏感词）
- `business_limits.max_segment_text_length_long`（默认 `10000`，用于立场/价值判断）

## 6. API 总览

### 6.1 系统接口

- `GET /health`

### 6.2 思政分析模块（`/v2/ideology-eval`）

- `POST /run` 思政融入度分析
- `GET /metrics` LLM 与接口指标
- `GET /circuit-breaker` 熔断器状态
- `POST /reload-config` 热重载配置
- `GET /lexicon` 获取词库
- `PUT /lexicon` 整体替换词库
- `POST /lexicon/webhook/reload` 从远程/本地刷新词库
- `POST /lexicon/categories/{l1_name}` 新增一级分类
- `DELETE /lexicon/categories/{l1_name}` 删除一级分类
- `POST /lexicon/categories/{l1_name}/children` 新增或更新二级分类
- `DELETE /lexicon/categories/{l1_name}/children/{l2_name}` 删除二级分类
- `POST /lexicon/categories/{l1_name}/children/{l2_name}/keywords` 添加关键词
- `DELETE /lexicon/categories/{l1_name}/children/{l2_name}/keywords` 删除关键词

### 6.3 黑名单模块（`/v2/blacklist`）

- `GET /v2/blacklist`
- `POST /v2/blacklist/check`
- `POST /v2/blacklist/webhook/reload`
- `POST /v2/blacklist/categories/{category_name}`
- `DELETE /v2/blacklist/categories/{category_name}`
- `POST /v2/blacklist/categories/{category_name}/keywords`
- `DELETE /v2/blacklist/categories/{category_name}/keywords`

### 6.4 敏感词模块（`/v2/sensitive`）

- `GET /v2/sensitive`
- `POST /v2/sensitive/check`
- `POST /v2/sensitive/webhook/reload`

### 6.5 立场检测模块（`/v2/ideology-stance`）

- `POST /v2/ideology-stance/check`

### 6.6 价值判断模块（`/v2/value-judgment`）

- `POST /v2/value-judgment/check`

### 6.7 思政红线检测模块（`/v2/ideology-redline`）

- `POST /v2/ideology-redline/check` 思政红线检测（命中实体库 AND + 三种研判方式）
- `GET /v2/ideology-redline/rules` 列表（支持 `enabled` / `risk_level` 过滤）
- `POST /v2/ideology-redline/rules` 新建思政红线规则
- `GET /v2/ideology-redline/rules/{rule_id}` 详情
- `PUT /v2/ideology-redline/rules/{rule_id}` 编辑思政红线规则（字段可选）
- `DELETE /v2/ideology-redline/rules/{rule_id}` 删除思政红线规则
- `POST /v2/ideology-redline/rules/{rule_id}/enable` 启用
- `POST /v2/ideology-redline/rules/{rule_id}/disable` 停用
- `POST /v2/ideology-redline/webhook/reload` 从远程/本地刷新思政红线规则库

## 7. 关键请求示例

### 7.1 思政分析

```bash
curl -X POST 'http://localhost:8003/v2/ideology-eval/run' \
  -H 'Content-Type: application/json' \
  -d '{
    "segments": [
      {"start_time": 0, "end_time": 25, "text": "今天我们讲北斗导航系统的自主创新"},
      {"start_time": 25, "end_time": 55, "text": "这背后体现了科技报国精神"}
    ],
    "window_seconds": 60
  }'
```

返回字段重点：

- `total_seconds`
- `ideology_seconds`
- `ideology_slices`
- `score`（`d1_density` / `d2_quality` / `d3_breadth` / `total`）
- `usage`
- `request_id`

### 7.2 黑名单检测

```bash
curl -X POST 'http://localhost:8003/v2/blacklist/check' \
  -H 'Content-Type: application/json' \
  -d '{
    "segments": [
      {"start_time": 0, "end_time": 15, "text": "示例文本"}
    ],
    "window_seconds": 60
  }'
```

### 7.3 敏感词检测（启用二次语义校验）

```bash
curl -X POST 'http://localhost:8003/v2/sensitive/check' \
  -H 'Content-Type: application/json' \
  -d '{
    "segments": [
      {"start_time": 0, "end_time": 10, "text": "示例文本"}
    ],
    "secondary_check": true
  }'
```

### 7.4 立场检测（每条片段自带规则）

```bash
curl -X POST 'http://localhost:8003/v2/ideology-stance/check' \
  -H 'Content-Type: application/json' \
  -d '{
    "sensitivity": "均衡模式",
    "segments": [
      {
        "start_time": 0,
        "end_time": 12,
        "text": "示例文本",
        "rule": {
          "name": "规则名",
          "definition": "规则释义"
        }
      }
    ]
  }'
```

### 7.5 价值判断

```bash
curl -X POST 'http://localhost:8003/v2/value-judgment/check' \
  -H 'Content-Type: application/json' \
  -d '{
    "course_name": "高等数学",
    "segments": [
      {"start_time": 0, "end_time": 20, "text": "示例文本"}
    ],
    "window_seconds": 60
  }'
```

### 7.6 思政红线检测

```bash
curl -X POST 'http://localhost:8003/v2/ideology-redline/check' \
  -H 'Content-Type: application/json' \
  -d '{
    "segments": [
      {"start_time": 0,   "end_time": 60,  "text": "示例文本一"},
      {"start_time": 60,  "end_time": 120, "text": "示例文本二"}
    ],
    "window_seconds": 60,
    "sensitivity": "均衡模式"
  }'
```

返回字段重点：

- `hits[].rule_name` / `risk_level` / `judgment_mode`
- `hits[].hit_categories` / `hit_keywords`（命中的实体库及关键词）
- `hits[].is_violation` / `confidence` / `evidence`（研判结论）
- `usage` / `request_id`

## 8. 输入限制与默认值

### 8.1 思政分析 `POST /v2/ideology-eval/run`

- `segments` 不能为空，最多 `10000`
- 单条 `segment.text` 最长 `5000`
- `window_seconds` 默认 `60`，最大 `600`

### 8.2 黑名单检测 `POST /v2/blacklist/check`

- `segments` 不能为空，最多 `10000`
- 单条 `segment.text` 最长 `5000`
- `window_seconds` 默认 `60`，最大 `600`

### 8.3 敏感词检测 `POST /v2/sensitive/check`

- `segments` 不能为空，最多 `10000`
- 单条 `segment.text` 最长 `5000`
- `secondary_check` 默认 `false`

### 8.4 立场检测 `POST /v2/ideology-stance/check`

- `segments` 不能为空，最多 `10000`
- 单条 `segment.text` 最长 `10000`
- `sensitivity`：`高灵敏度` / `均衡模式` / `低灵敏度`
- 每条 segment 必须携带 `rule.name` 与 `rule.definition`

### 8.5 价值判断 `POST /v2/value-judgment/check`

- `segments` 不能为空，最多 `10000`
- 单条 `segment.text` 最长 `10000`
- `window_seconds` 默认 `60`，最大 `600`

### 8.6 思政红线检测 `POST /v2/ideology-redline/check`

- `segments` 不能为空，最多 `10000`
- 单条 `segment.text` 最长 `5000`
- `window_seconds` 默认 `60`，最大 `600`
- `sensitivity` 默认 `均衡模式`，取值 `高灵敏度` / `均衡模式` / `低灵敏度`，仅作用于 `llm_stance` / `llm_context`
- AND 命中范围：仅同一切片内 `set(rule.category_names) ⊆ hit_categories` 全命中才触发研判

## 9. 数据源与持久化规则

### 9.1 词库（Lexicon）

- 启动时优先读取 `IDEOLOGY_LEXICON_SOURCE_URL`，失败则降级本地 `app/data/ideology_lexicon.json`
- 远程加载成功后会保存到本地 seed 文件
- CRUD 与替换接口会更新内存并持久化到本地文件

### 9.2 黑名单（Blacklist）

- 启动时优先读取 `BLACKLIST_SOURCE_URL`，失败则降级本地 `app/data/blacklist.json`
- 远程加载成功后会保存到本地 seed 文件
- CRUD 会持久化到本地文件

### 9.3 敏感词库（Sensitive）

- 启动时优先读取 `SENSITIVE_SOURCE_URL`，失败则降级本地 `app/data/sensitive.json`
- `POST /v2/sensitive/webhook/reload` 可重载
- 当前未提供敏感词 CRUD 接口

### 9.4 思政红线规则库（Ideology Redline Rules）

- 启动时优先读取 `IDEOLOGY_REDLINE_RULES_SOURCE_URL`，失败则降级本地 `app/data/ideology_redline_rules.json`
- 远程加载成功后会保存到本地 seed 文件
- CRUD（新建 / 编辑 / 删除 / 启停）会立即持久化到本地文件，无需重启
- `POST /v2/ideology-redline/webhook/reload` 可手动重载；每天 02:00 自动重载

## 10. 可观测性与错误码

### 10.1 指标接口

- `GET /v2/ideology-eval/metrics`
  - LLM 总调用、成功率、平均/分位延迟、错误类型统计
  - 各业务接口调用统计（总数、成功率、延迟）

### 10.2 熔断器状态

- `GET /v2/ideology-eval/circuit-breaker`
  - `state`: `closed` / `open` / `half_open`
  - `failure_count`
  - `last_failure_time`

### 10.3 统一业务异常格式

```json
{
  "detail": {
    "code": "E1001",
    "message": "错误信息"
  }
}
```

常用错误码：

- `E1001` 参数错误（400）
- `E1004` 资源不存在（404）
- `E2001` LLM 不可用（503）
- `E2002` 熔断开启（503）
- `E3001` 请求超时（504）
- `E9999` 内部错误（500）

## 11. 热更新与运维说明

### 11.1 热更新

- 以下 prompt 文件是“按请求读取”，修改后无需重启：
  - `app/prompts/ideology_eval.md`
  - `app/prompts/ideology_redline_stance_check.md`
  - `app/prompts/ideology_redline_context_check.md`
  - `app/prompts/stance_check.md`
  - `app/prompts/value_judgment.md`
  - `app/prompts/sensitive_secondary_check.md`

### 11.2 配置热重载

- 调用 `POST /v2/ideology-eval/reload-config`
- 会刷新 settings，并重置部分运行时状态（如并发信号量、metrics 容量）

### 11.3 请求追踪

- 每次请求自动生成或透传 `X-Request-ID`
- 响应头返回同名字段，便于链路追踪

### 11.4 关于限流

- 代码中预留了 `slowapi` 限流逻辑，但当前默认注释未启用

## 12. 备注

- `README` 示例以当前代码行为为准。
- 若需要 Docker 启动方式，请参考 `docker/DOCKER.md`。
