# 思政融入度检测系统 — 项目说明文档

## 目录

1. [项目概述](#1-项目概述)
2. [快速开始](#2-快速开始)
3. [项目结构](#3-项目结构)
4. [配置说明](#4-配置说明)
5. [核心流程](#5-核心流程)
6. [API 接口文档](#6-api-接口文档)
7. [打分算法](#7-打分算法)
8. [词库管理](#8-词库管理)
9. [黑名单管理](#9-黑名单管理)
10. [敏感词检测](#10-敏感词检测)
11. [立场研判](#11-立场研判)
12. [价值观判断](#12-价值观判断)
13. [LLM 提示词](#13-llm-提示词)
14. [扩展与定制](#14-扩展与定制)

---

## 1. 项目概述

本系统面向高校课堂，对 ASR（自动语音识别）转写文本进行**思政融入度**自动分析，输出量化评估报告。

### 整体流程

```
ASR 转写 JSON
      │
      ▼
  贪婪累积切片
  (window_seconds 可按请求指定，默认 60s)
  长 segment 独立成片，短 segment 累积合并
      │
      ▼
  关键词粗筛
  (三级词库匹配，未命中跳过 LLM)
      │
      ▼
  命中切片 LLM 精分析
  (传入命中关键词的三级结构，Semaphore 限流，熔断保护)
      │
      ▼
  三维打分
  D1 密度（合并重叠区间）/ D2 质量（融合自然度）/ D3 广度（二级分类去重）
      │
      ▼
  AnalysisReport JSON（思政分析结果）
```

**注意：** 黑名单检测已独立为单独接口 `POST /v1/blacklist/check`

### 三个评估维度

| 维度 | 含义 | 满分条件（默认基线） |
|------|------|----------------------|
| D1 时间密度 | 思政切片累计时长占基线的比例 | 累计思政时长 ≥ 180 秒 |
| D2 融入质量 | LLM 对每个思政切片的融合自然度评级均值 | 所有切片均评为"高" |
| D3 维度广度 | 命中的不同**二级分类**数量 | 覆盖 ≥ 2 个二级分类 |

---

## 2. 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 开发依赖（可选）

```bash
pip install -r requirements-test.txt
pip install black ruff mypy
```

### 配置环境变量

编辑 `.env`：

```bash
LLM_BASE_URL=https://api.openai.com/v1   # 兼容 OpenAI 格式的任意端点
LLM_API_KEY=sk-your-key-here
LLM_MODEL=gpt-4o-mini
LLM_MAX_CONCURRENCY=20

# window_seconds 现在是请求参数，不在配置文件中设置
```

### 启动服务

```bash
uvicorn app.main:app --reload --port 8003
```

启动后访问交互文档：`http://localhost:8003/docs`

### 健康检查

```bash
curl http://localhost:8003/health
# {"status":"ok"}
```

### 代码质量检查（推荐）

```bash
black --check app tests
ruff check app tests
mypy app
```

---

## 3. 项目结构

```
ideo/
├── app/
│   ├── main.py                      # FastAPI 入口，注册各业务域路由
│   ├── core/
│   │   ├── config.py                # 全局配置（pydantic-settings）
│   │   ├── exceptions.py            # 统一异常定义
│   │   └── logging.py               # 日志初始化
│   ├── middleware/
│   │   └── request_id.py            # 请求 ID 追踪中间件
│   ├── models/
│   │   └── schemas.py               # 对外请求/响应模型
│   ├── modules/                     # 业务域模块（推荐新增代码放这里）
│   │   ├── ideology/
│   │   │   ├── router.py            # 思政分析路由
│   │   │   ├── analyzer.py          # 思政分析编排
│   │   │   ├── slicer.py            # 切片策略
│   │   │   ├── scorer.py            # 打分逻辑
│   │   │   └── repository.py        # 词库存取
│   │   ├── blacklist/
│   │   │   ├── router.py
│   │   │   └── repository.py
│   │   ├── sensitive/
│   │   │   ├── router.py
│   │   │   └── repository.py
│   │   ├── stance/
│   │   │   ├── router.py
│   │   │   └── usecase.py
│   │   └── value_judgment/
│   │       ├── router.py
│   │       └── pipeline.py
│   ├── infra/
│   │   └── llm/                     # LLM 基础设施层
│   │       ├── client.py            # 通用 LLM 客户端
│   │       ├── metrics.py           # 指标采集
│   │       ├── circuit_breaker.py   # 熔断器
│   │       └── executor.py          # 原始对话封装
│   ├── api/v1/routes/               # 兼容层（历史 import 路径，转发到 modules）
│   ├── services/                    # 兼容层（历史 import 路径，转发到 modules/infra）
│   ├── utils/
│   │   └── helpers.py               # 工具函数（时间窗口合并等）
│   └── data/
│       ├── lexicon.json             # 词库种子数据
│       ├── blacklist.json           # 黑名单种子数据
│       └── sensitive.json           # 敏感词库种子数据
├── prompts/
│   ├── ideology_analysis.md         # 思政分析提示词（热更新）
│   ├── sensitive_secondary_check.md # 敏感词二次语义校验提示词（热更新）
│   ├── stance_check.md              # 立场研判提示词（热更新）
│   └── value_judgment.md            # 价值观判断提示词（热更新）
├── ARCHITECTURE.md                  # 分层依赖约束与模块落点规范
├── pyproject.toml                   # black/ruff/mypy 统一配置
├── logs/                            # 日志目录（自动创建）
│   └── app.log                      # 应用日志（自动轮转）
├── .env                             # 环境变量（不提交 git）
├── requirements.txt
└── requirements-test.txt
```

> 新功能默认放到 `app/modules/*` 和 `app/infra/*`；`app/api/v1/routes/*`、`app/services/*` 仅保留兼容，不再新增业务逻辑。

---

## 4. 配置说明

所有配置通过 `.env` 文件或环境变量注入，由 `app/core/config.py` 统一管理。

### 完整配置项

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `LLM_BASE_URL` | `https://api.openai.com/v1` | LLM API 基础地址，兼容任意 OpenAI 格式端点 |
| `LLM_API_KEY` | `""` | API 密钥 |
| `LLM_MODEL` | `gpt-4o-mini` | 使用的模型名称 |
| `LLM_MAX_CONCURRENCY` | `20` | LLM 并发请求上限（Semaphore） |
| `CIRCUIT_BREAKER_FAILURE_THRESHOLD` | `10` | 触发熔断的连续失败次数 |
| `CIRCUIT_BREAKER_TIMEOUT_SECONDS` | `60` | 熔断恢复等待时间（秒） |
| `LEXICON_SOURCE_URL` | `""` | 词库远程源地址（可选） |
| `BLACKLIST_SOURCE_URL` | `""` | 黑名单远程源地址（可选） |

**注意：** `window_seconds` 现在是请求参数（默认 60s），不在配置文件中设置

### 使用私有部署的 LLM

```bash
# vLLM / Ollama 兼容端点
LLM_BASE_URL=http://localhost:8000/v1
LLM_API_KEY=none
LLM_MODEL=qwen2.5-7b-instruct
```

---

## 5. 核心流程

### 5.1 贪婪累积切片（slicer.py）

将 ASR segments 按贪婪累积策略切片，而非滑动窗口。每个切片是不重叠的。

**切片策略：**
- 单个 segment 时长 ≥ `window_seconds`：独立成片
- 短 segment：累积合并直到总时长 ≥ `window_seconds`

**示例：** segments = [30s, 40s, 80s, 50s, 120s]，window=60s

```
切片 1: [30s + 40s] = 70s（累积到 ≥60s）
切片 2: [80s] = 80s（单个 ≥60s）
切片 3: [50s + 120s] = 170s（累积到 ≥60s）
```

不重叠设计避免重复计算，提高处理效率。

### 5.2 词库粗筛（lexicon_filter.py + analyzer.py）

系统采用**关键词字符串匹配**策略进行粗筛，命中的关键词传递给 LLM 进行语义分析。

**匹配流程：**

1. **关键词粗筛**：在切片文本中查找词库关键词（字符串包含匹配）
2. **LLM 语义分析**：将命中的关键词及其层级信息传递给 LLM，由 LLM 判断是否真正包含思政内容
3. **维度推导**：根据命中关键词的二级分类，自动推导 `dimensions` 字段

**粗筛优势：**
- 未命中任何关键词的切片直接跳过 LLM，标记为 `has_ideology=false`
- 大幅减少 LLM 调用次数，提升处理效率
- 命中关键词作为 hint 传递给 LLM，提高分析准确性

### 5.3 LLM 精排（analyzer.py + llm_client.py）

命中关键词的切片会经过 LLM 分析。命中的关键词连同层级信息作为 context 注入，帮助 LLM 理解：

```
检测到以下思政关键词：
- 北斗导航（家国情怀 > 大国重器）
- 工匠精神（职业素养 > 工匠精神）
```

**可靠性保障：**
- 切片按批次处理（批次大小 = `LLM_MAX_CONCURRENCY`），避免大量协程同时创建导致内存问题
- LLM 调用失败自动重试最多 3 次，指数退避（1s → 2s → 4s）
- 单个切片失败降级为 `has_ideology=False`，不影响其他切片
- 熔断保护：连续失败达到阈值后自动熔断，等待恢复
- `llm_client.py` 是通用客户端，失败时抛出 `ServiceUnavailableException`

**性能优化：**
- 全局 HTTP 连接池复用（最大 100 连接，保持 20 个长连接）
- 分离超时配置：连接 10s，读取 60s
- 所有指标通过 `GET /v1/ideology-analysis/metrics` 查询

### 5.4 维度推导

`dimensions` 字段**从命中关键词的二级分类推导**，而非依赖 LLM 自由发挥，保证结果与词库定义一致：

```python
# has_ideology=True 时
dimensions = list({m.level2 for m in matched})
# 例如：["大国重器", "工匠精神"]
```

---

## 6. API 接口文档

### 6.1 思政分析接口

#### `POST /v1/ideology-analysis/run`

提交 ASR 转写 JSON，返回思政融入度分析报告。打分配置通过 `scoring` 字段随请求传入，不传则使用默认值。

**输入限制：**
- segments 数量 ≤ 10000 条
- 单个 segment 文本长度 ≤ 5000 字符

**请求参数说明：**
- `segments`（必填）：ASR 转写的文本片段列表
- `window_seconds`（可选）：切片窗口大小，默认 60 秒
- `scoring`（可选）：打分配置，不传则使用默认值

**请求体：**

```json
{
  "segments": [
    {"start_time": 0.0,   "end_time": 8.5,  "text": "同学们好，今天我们来学习数据结构中的树形结构。"},
    {"start_time": 8.5,   "end_time": 20.0, "text": "树结构在计算机科学中非常重要，就像我们中华民族的家谱一样，体现了传承与联系。"},
    {"start_time": 20.0,  "end_time": 45.0, "text": "二叉树的定义是每个节点最多有两个子节点..."},
    {"start_time": 45.0,  "end_time": 70.0, "text": "华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。"},
    {"start_time": 70.0,  "end_time": 120.0,"text": "接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。"}
  ],
  "window_seconds": 60,
  "scoring": {
    "weight_density": 50.0,
    "weight_quality": 30.0,
    "weight_breadth": 20.0,
    "density_baseline_sec": 180.0,
    "breadth_baseline_count": 2
  }
}
```

`scoring` 字段可省略，各字段也可单独覆盖默认值：

```json
{
  "segments": [...],
  "scoring": {"weight_quality": 50.0}
}
```

**响应体：**

```json
{
  "total_seconds": 120.0,
  "ideology_seconds": 120.0,
  "ideology_slices": [
    {
      "start_time": 0.0,
      "end_time": 120.0,
      "text": "同学们好，今天我们来学习数据结构中的树形结构。树结构在计算机科学中非常重要，就像我们中华民族的家谱一样，体现了传承与联系。二叉树的定义是每个节点最多有两个子节点。华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。",
      "has_ideology": true,
      "naturalness": "中",
      "dimensions": ["大国重器", "工匠精神"],
      "summary": "结合鸿蒙系统和工匠精神讲解数据结构",
      "evidence": "结合鸿蒙系统讲解科技强国，并以工匠精神引导编程态度，与专业内容有一定融合",
      "highlights": ["科技强国战略", "工匠精神"]
    }
  ],
  "score": {
    "d1_density": 66.67,
    "d2_quality": 60.0,
    "d3_breadth": 100.0,
    "total": 72.0
  }
}
```

**响应字段说明：**
- `naturalness`：融合自然度（高/中/低）
- `dimensions`：命中的二级分类列表
- `summary`：简要总结
- `highlights`：高亮文本片段

---

#### `GET /v1/ideology-analysis/metrics`

获取 LLM 调用监控指标，用于观测系统健康状况。

**响应示例：**

```json
{
  "llm_calls_total": 150,
  "llm_calls_success": 145,
  "llm_calls_failed": 5,
  "success_rate": 96.67,
  "latency_avg_ms": 1250.5,
  "latency_p50_ms": 1180.0,
  "latency_p99_ms": 2300.0,
  "error_counts": {
    "timeout": 3,
    "http_429": 2
  }
}
```

**字段说明：**
- `llm_calls_total`: 总调用次数
- `llm_calls_success`: 成功次数
- `llm_calls_failed`: 失败次数
- `success_rate`: 成功率（百分比）
- `latency_avg_ms`: 平均延迟（毫秒）
- `latency_p50_ms`: P50 延迟（毫秒）
- `latency_p99_ms`: P99 延迟（毫秒）
- `error_counts`: 各类错误的计数

---

#### `GET /v1/ideology-analysis/circuit-breaker`

获取熔断器状态，用于监控系统保护机制。

**响应示例：**

```json
{
  "is_open": false,
  "failure_count": 3,
  "last_failure_time": 1711158321.5
}
```

**字段说明：**
- `is_open`: 熔断器是否开启（true 表示已熔断）
- `failure_count`: 当前连续失败次数
- `last_failure_time`: 最后一次失败的时间戳

---

#### `POST /v1/ideology-analysis/reload-config`

热更新配置，无需重启服务即可应用 `.env` 文件的修改。

**响应示例：**

```json
{
  "status": "ok",
  "message": "配置已重新加载"
}
```

---

### 6.2 词库接口

词库存储在**进程内存**中，服务启动时从远端 URL 或本地种子文件加载。通过以下接口动态管理，但修改仅在内存中生效，重启后恢复。远程加载成功时会自动持久化到本地文件。

**所有词库接口路径前缀：** `/v1/ideology-analysis/lexicon`

#### `POST /v1/ideology-analysis/lexicon/webhook/reload`

Webhook 接口：远端词库更新时调用此接口刷新本地缓存。

**响应示例：**

```json
{
  "categories": [...]
}
```

---

#### `GET /v1/ideology-analysis/lexicon`

获取完整三级词库树。

**响应示例：**

```json
{
  "categories": [
    {
      "name": "家国情怀",
      "children": [
        {
          "name": "大国重器",
          "keywords": ["航天工程", "高铁", "北斗导航", "自主研发", "卡脖子"]
        },
        {
          "name": "社会责任",
          "keywords": ["扶贫担当", "志愿服务", "公共利益"]
        }
      ]
    },
    {
      "name": "职业素养",
      "children": [
        {
          "name": "工匠精神",
          "keywords": ["工匠精神", "精益求精", "匠心", "极致"]
        }
      ]
    }
  ]
}
```

---

#### `PUT /v1/ideology-analysis/lexicon`

全量替换词库（适合从外部系统批量导入）。

**请求体：**

```json
{
  "categories": [
    {
      "name": "家国情怀",
      "children": [
        {"name": "大国重器", "keywords": ["北斗导航", "高铁", "航天工程"]},
        {"name": "文化自信", "keywords": ["为人师表", "教书育人", "因材施教"]}
      ]
    }
  ]
}
```

---

#### `POST /v1/ideology-analysis/lexicon/categories/{l1_name}`

新增一级分类（已存在时忽略）。

```bash
curl -X POST http://localhost:8003/v1/ideology-analysis/lexicon/categories/劳动教育
```

---

#### `DELETE /v1/ideology-analysis/lexicon/categories/{l1_name}`

删除整个一级分类及其下所有内容。

```bash
curl -X DELETE http://localhost:8003/v1/ideology-analysis/lexicon/categories/劳动教育
```

---

#### `POST /v1/ideology-analysis/lexicon/categories/{l1_name}/children`

在指定一级分类下新增二级分类，或向已有二级分类合并关键词。

**示例：** 在"家国情怀"下新增"劳动精神"二级分类

```bash
curl -X POST http://localhost:8003/v1/ideology-analysis/lexicon/categories/家国情怀/children \
  -H "Content-Type: application/json" \
  -d '{"name": "劳动精神", "keywords": ["劳动最光荣", "劳模精神", "劳动创造价值"]}'
```

---

#### `DELETE /v1/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}`

删除整个二级分类及其下所有关键词。

```bash
curl -X DELETE http://localhost:8003/v1/ideology-analysis/lexicon/categories/家国情怀/children/劳动精神
```

---

#### `POST /v1/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}/keywords`

向已有二级分类追加关键词（自动去重）。

```bash
curl -X POST \
  http://localhost:8003/v1/ideology-analysis/lexicon/categories/家国情怀/children/大国重器/keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["天宫空间站", "歼-20", "国产大飞机"]}'
```

---

#### `DELETE /v1/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}/keywords`

从二级分类中删除指定关键词。

```bash
curl -X DELETE \
  http://localhost:8003/v1/ideology-analysis/lexicon/categories/家国情怀/children/大国重器/keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["卡脖子"]}'
```

---

### 6.3 敏感词检测接口

**所有敏感词接口路径前缀：** `/v1/sensitive`

#### `POST /v1/sensitive/check`

敏感词检测接口，按 **segment 原子粒度** 逐条检测，不进行 `window_seconds` 合并。

**请求体：**

```json
{
  "segments": [
    {"start_time": 0.0, "end_time": 10.0, "text": "课堂内容..."},
    {"start_time": 10.0, "end_time": 20.0, "text": "继续内容..."}
  ],
  "secondary_check": false
}
```

- `secondary_check=false`：仅关键词匹配
- `secondary_check=true`：命中后触发 LLM 二次语义验证（上下文取前后各 2 条 segment）

**响应体示例：**

```json
{
  "request_id": "abc-123",
  "hits": [
    {
      "start_time": "0.0",
      "end_time": "10.0",
      "text": "片段文本内容",
      "keywords": [
        {"category": "分类名称", "keyword": "命中的关键词"}
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

#### `GET /v1/sensitive`

获取完整敏感词库（来源：`app/data/sensitive.json`）。

#### `POST /v1/sensitive/webhook/reload`

从本地文件重新加载敏感词库。

---

## 7. 打分算法

### 三维得分公式

```
D1（时间密度）= min(ideology_sec / density_baseline_sec, 1.0) × 100

D2（融入质量）= mean(quality_score[i] for i in ideology_slices) × 100
               质量映射：高 → 1.0，中 → 0.6，低 → 0.2

D3（维度广度）= min(unique_level2_count / breadth_baseline_count, 1.0) × 100
               unique_level2_count = 所有思政切片命中的不同二级分类数量

total = (D1×w1 + D2×w2 + D3×w3) / (w1 + w2 + w3)
```

### 计算示例

一节课分析结果：
- 思政切片 3 个，累计时长 240 秒
- 质量评级：高、中、高
- 命中二级分类：大国重器、工匠精神、创新驱动（3 个）
- 默认配置：密度基线 180s，广度基线 2，权重 50/30/20

```
D1 = min(240 / 180, 1.0) × 100 = 100.0
D2 = mean([1.0, 0.6, 1.0]) × 100 = 86.67
D3 = min(3 / 2, 1.0) × 100 = 100.0

total = (100×50 + 86.67×30 + 100×20) / 100 = 96.0
```

---

## 8. 词库管理

词库在服务启动时从远端 URL（`LEXICON_SOURCE_URL`）或本地种子文件 `app/data/lexicon.json` 加载到内存。

### 词库刷新机制

系统提供两种词库刷新方式：

1. **启动时加载**：服务启动时自动从远端或本地加载词库，远程加载成功时自动持久化到本地文件
2. **Webhook 触发刷新**：远端词库更新后，调用 `POST /v1/ideology-analysis/lexicon/webhook/reload` 立即刷新

**配置远端词库源：**

```bash
# .env 文件
LEXICON_SOURCE_URL=http://java-service:8080/api/ideology/lexicon
```

留空则仅使用本地种子文件。

**手动触发刷新：**

```bash
curl -X POST http://localhost:8003/v1/ideology-analysis/lexicon/webhook/reload
```

### 三级结构说明

```
一级分类（家国情怀）
  └── 二级分类（大国重器）    ← D3 广度统计单位，语义分组，注入 LLM hint
        └── 三级关键词        ← 实际用于字符串匹配
              北斗导航
              高铁
              航天工程
              自主研发
              卡脖子
```

- **一级分类**：思政主题的顶层维度
- **二级分类**：细化语义分组，D3 广度得分按此层去重统计，命中时以 `关键词（一级 > 二级）` 格式注入 LLM
- **三级关键词**：实际参与字符串匹配的词条，支持动态增删

### 内置词库（4 个一级，10 个二级）

| 一级分类 | 二级分类 | 示例关键词 |
|----------|----------|------------|
| 家国情怀 | 文化自信 | 为人师表、教书育人、因材施教 |
| 家国情怀 | 社会责任 | 扶贫担当、志愿服务、公共利益 |
| 家国情怀 | 大国重器 | 航天工程、高铁、北斗导航、卡脖子 |
| 理想信念 | 爱国主义 | 爱国主义、民族精神、民族复兴 |
| 理想信念 | 政治认同 | 党的领导、制度自信、人民至上 |
| 理想信念 | 核心价值观 | 社会主义核心价值观、富强、民主、诚信 |
| 职业素养 | 工匠精神 | 工匠精神、精益求精、匠心、极致 |
| 职业素养 | 职业道德 | 职业道德、敬业精神、团结协作 |
| 科技创新 | 创新驱动 | 创新驱动、科技强国、自主创新 |
| 科技创新 | 绿色发展 | 绿色发展、生态文明、碳中和 |
| 科技创新 | 全球视野 | 人类命运共同体、一带一路、开放合作 |

---

## 9. 黑名单管理

黑名单用于检测课堂中的高危实体内容，采用二级结构（实体库 > 关键词）。

### 黑名单刷新机制

系统提供两种黑名单刷新方式：

1. **启动时加载**：服务启动时自动从远端或本地加载黑名单，远程加载成功时自动持久化到本地文件
2. **Webhook 触发刷新**：远端黑名单更新后，调用 `POST /v1/blacklist/webhook/reload` 立即刷新

**配置远端黑名单源：**

```bash
# .env 文件
BLACKLIST_SOURCE_URL=http://java-service:8080/api/blacklist
```

留空则仅使用本地种子文件 `app/data/blacklist.json`。

**手动触发刷新：**

```bash
curl -X POST http://localhost:8003/v1/blacklist/webhook/reload
```

### 二级结构说明

```
实体库（政治敏感）
  └── 关键词
        党
        法轮功
```

- **实体库**：黑名单分类（如政治敏感、暴力恐怖、违法违规）
- **关键词**：实际用于字符串匹配的敏感词

### 检测机制

黑名单检测在切片上执行，使用与思政分析相同的切片逻辑（贪婪累积合并）。检测流程：

1. 对 ASR segments 进行切片（window_seconds 默认 60 秒）
2. 在切片文本中匹配黑名单关键词
3. 返回命中记录，包含：
   - 时间范围（start_time/end_time）
   - 切片文本内容
   - 命中的关键词列表（每个包含实体库名称和关键词）

### API 接口

#### `GET /v1/blacklist`

获取完整黑名单数据。

**响应示例：**

```json
{
  "categories": [
    {
      "name": "政治敏感",
      "keywords": ["敏感词1", "敏感词2"]
    },
    {
      "name": "暴力恐怖",
      "keywords": ["暴力词1", "暴力词2"]
    }
  ]
}
```

#### `POST /v1/blacklist/check`

黑名单检测接口：检测 ASR 片段是否命中黑名单关键词。

**请求体：**

```json
{
  "segments": [
    {"start_time": 0.0, "end_time": 30.0, "text": "这是一段课堂内容..."},
    {"start_time": 30.0, "end_time": 60.0, "text": "继续讲解专业知识..."}
  ],
  "window_seconds": 60
}
```

**响应体：**

```json
{
  "hits": [
    {
      "start_time": 0.0,
      "end_time": 60.0,
      "text": "这是一段课堂内容...继续讲解专业知识...",
      "keywords": [
        {"category": "政治敏感", "keyword": "敏感词1"},
        {"category": "暴力恐怖", "keyword": "暴力词2"}
      ]
    }
  ]
}
```

#### `POST /v1/blacklist/webhook/reload`

Webhook 接口：远端黑名单更新时调用此接口刷新本地缓存。

#### `POST /v1/blacklist/categories/{category_name}`

添加黑名单分类。

```bash
curl -X POST http://localhost:8003/v1/blacklist/categories/违法违规
```

#### `DELETE /v1/blacklist/categories/{category_name}`

删除黑名单分类。

```bash
curl -X DELETE http://localhost:8003/v1/blacklist/categories/违法违规
```

#### `POST /v1/blacklist/categories/{category_name}/keywords`

添加关键词到指定分类。

```bash
curl -X POST http://localhost:8003/v1/blacklist/categories/政治敏感/keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["新增敏感词1", "新增敏感词2"]}'
```

#### `DELETE /v1/blacklist/categories/{category_name}/keywords`

从指定分类删除关键词。

```bash
curl -X DELETE http://localhost:8003/v1/blacklist/categories/政治敏感/keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["要删除的词"]}'
```

---

## 10. 敏感词检测

敏感词检测用于检测课堂内容中的敏感词汇，词库从本地文件加载，支持 webhook 触发更新。

### 与黑名单的区别

| 对比项 | 黑名单 | 敏感词 |
|--------|--------|--------|
| 检测粒度 | 先按 `window_seconds` 合并切片再检测 | 按原始 segment 逐条检测（不合并） |
| 词库来源 | 远端 URL 或本地文件 | 仅本地文件 |
| 词库管理 | 支持 CRUD | 仅支持更新（webhook reload） |
| LLM 二次验证 | 不支持 | 支持（`secondary_check=true`） |

### API 接口

#### `POST /v1/sensitive/check`

敏感词检测接口，对每条 segment 逐一匹配，不合并短句。

**请求参数：**

| 参数名 | 类型 | 必填 | 默认值 | 说明 |
|--------|------|------|--------|------|
| segments | array | 是 | - | ASR 转录片段列表（最多10000条，每条最多5000字符） |
| secondary_check | boolean | 否 | false | 是否启用 LLM 二次语义验证 |

**请求体：**

```json
{
  "segments": [
    {"start_time": 0.0, "end_time": 10.0, "text": "课堂内容..."},
    {"start_time": 10.0, "end_time": 20.0, "text": "继续内容..."}
  ],
  "secondary_check": false
}
```

**响应体：**

```json
{
  "request_id": "abc-123",
  "hits": [
    {
      "start_time": "0.0",
      "end_time": "10.0",
      "text": "片段文本内容",
      "keywords": [
        {"category": "分类名称", "keyword": "命中的关键词"}
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

**二次验证说明：**

`secondary_check: true` 时，对每个命中片段调用 LLM 进行语义判断：
- 取命中片段前后各 2 条 segment 作为上下文
- LLM 判断该词在当前语境下是否真正构成敏感内容
- 判定为误报的命中会从结果中过滤掉
- 并发数受 `LLM_MAX_CONCURRENCY` 配置控制
- `usage` 字段统计本次 LLM token 消耗

#### `GET /v1/sensitive`

获取完整敏感词库。

#### `POST /v1/sensitive/webhook/reload`

从本地文件 `app/data/sensitive.json` 重新加载敏感词库。

**词库文件格式：**

```json
{
  "categories": [
    {
      "name": "分类名称",
      "keywords": ["词1", "词2", "词3"]
    }
  ]
}
```

---

## 11. 立场研判

立场研判功能基于大模型的语义分析能力，根据自定义规则判断文本内容是否存在违规表述。

### 功能特点

- **自定义规则**：每个 segment 对应一个规则（1:1 映射）
- **语义理解**：基于 LLM 深度理解文本含义，而非简单关键词匹配
- **敏感度调节**：支持三种敏感度模式
  - 高灵敏度：宁可错报，不可漏报
  - 均衡模式：标准语义匹配
  - 低灵敏度：仅拦截极端确凿违规
- **置信度评估**：返回判定置信度（高/中/低）

### API 接口

#### `POST /v1/ideology-stance/check`

对文本进行立场研判，返回各 segment 的检测结果。每个 segment 必须指定自己的检测规则（1:1 映射）。

**输入限制：**
- segments 数量 ≤ 10000 条
- 单个 segment 文本长度 ≤ 10000 字符

**请求体：**

```json
{
  "segments": [
    {
      "start_time": 120.5,
      "end_time": 135.8,
      "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
      "rule": {
        "name": "历史虚无主义传播",
        "definition": "检测讲授历史事件或英雄人物时，是否存在戏谑、解构、抹黑或偏离官方定性的言论。"
      }
    },
    {
      "start_time": 200.0,
      "end_time": 220.0,
      "text": "市场经济体制下，个人利益最大化是合理的追求。",
      "rule": {
        "name": "价值观偏离",
        "definition": "检测是否存在违背社会主义核心价值观的表述。"
      }
    }
  ],
  "sensitivity": "均衡模式"
}
```

**请求参数说明：**
- `segments`（必填）：待检测片段列表，每个片段包含文本和对应的检测规则
- `sensitivity`（可选）：敏感度，默认"均衡模式"

**响应体：**

```json
{
  "results": [
    {
      "start_time": 120.5,
      "end_time": 135.8,
      "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
      "rule_name": "历史虚无主义传播",
      "is_violation": false,
      "confidence": "高",
      "evidence": "文本客观陈述历史事实，未发现戏谑、解构或抹黑表述。"
    },
    {
      "start_time": 200.0,
      "end_time": 220.0,
      "text": "市场经济体制下，个人利益最大化是合理的追求。",
      "rule_name": "价值观偏离",
      "is_violation": true,
      "confidence": "中",
      "evidence": "过度强调个人利益最大化，可能与集体主义价值观存在偏离。"
    }
  ]
}
```

---

## 11. 价值观判断

价值观判断功能用于检测课堂内容中的价值观异常，包括思政异常、拜金主义、道德伦理异常等。

### 功能特点

- **时间窗口合并**：将短句按指定时间窗口合并（默认 60 秒）
- **LLM 语义分析**：基于大模型判断异常类型和原因
- **异常分类**：支持 5 种异常类型（1-5）+ 1 种 LLM 拒绝类型（0）
- **完整文本返回**：返回合并后的完整文本，而非片段

### API 接口

#### `POST /v1/value-judgment/check`

对课堂内容进行价值观判断。

**输入限制：**
- segments 数量 ≤ 10000 条
- 单个 segment 文本长度 ≤ 10000 字符

**请求体：**

```json
{
  "course_name": "马克思主义基本原理",
  "segments": [
    {"start_time": 12.85, "end_time": 62.98, "text": "今天我们学习..."},
    {"start_time": 62.98, "end_time": 120.0, "text": "继续讲解..."}
  ],
  "window_seconds": 60
}
```

**请求参数说明：**
- `course_name`（必填）：课程名称
- `segments`（必填）：文本片段列表
- `window_seconds`（可选）：短句合并时间窗口，默认 60 秒

**响应体：**

```json
{
  "model": "gpt-4o-mini",
  "result": {
    "abnormal": true,
    "info": [
      {
        "abnormal_type": 1,
        "description": "检测到思政异常，共1处。",
        "content": [
          {
            "text": "合并后的完整文本内容...",
            "start_time": 12.85,
            "end_time": 248.0,
            "reason": "存在历史虚无主义表述"
          }
        ]
      }
    ]
  }
}
```

**响应字段说明：**
- `abnormal`：是否存在异常（boolean）
- `abnormal_type`：异常类型（1-5 为具体异常，0 为 LLM 拒绝）
  - 1: 思政异常
  - 2: 拜金主义/物质至上类异常
  - 3: 道德伦理异常
  - 4: 批判性思维异常
  - 5: 知识传递与学术规范异常
  - 0: LLM 拒绝分析
- `content`：异常内容列表
  - `text`：合并后的完整文本
  - `start_time`/`end_time`：时间范围
  - `reason`：异常原因

---

## 12. LLM 提示词

系统提示词位于 `prompts/` 目录，每次 LLM 调用时动态读取，**修改文件后无需重启服务即可生效**。

- `prompts/ideology_analysis.md` - 思政分析提示词
- `prompts/stance_check.md` - 立场研判提示词

### LLM 输入格式（思政分析）

```
system: <ideology_analysis.md 内容>

context:
检测到以下思政关键词：
- 工匠精神（职业素养 > 工匠精神）
- 科技强国（科技创新 > 创新驱动）

user:
接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。
华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。
```

### LLM 期望输出格式

```json
{
  "has_ideology": true,
  "naturalness": "中",
  "summary": "结合鸿蒙系统和工匠精神讲解数据结构",
  "evidence": "结合鸿蒙系统讲解科技强国，以工匠精神引导编程态度，与专业内容有一定融合",
  "highlights": ["科技强国战略", "工匠精神"]
}
```

`dimensions` 字段由系统从命中关键词的二级分类自动推导，不依赖 LLM 输出，保证与词库定义一致。

### 降级策略

LLM 调用失败时自动重试最多 3 次（指数退避：1s → 2s → 4s）。以下情况会触发重试：
- 网络超时
- 服务端错误（5xx）
- 其他未知异常

以下情况直接失败不重试：
- 客户端错误（4xx，如 API key 无效、限流）
- JSON 解析失败

所有异常都会记录详细日志，便于排查问题。降级后该切片标记为：

```json
{"has_ideology": false}
```

不影响其他切片的正常处理，最终报告中该切片不计入得分。

---

## 13. 生产级特性

### 13.1 请求追踪

每个请求自动分配唯一 `request_id`（UUID），用于日志关联和问题排查。

**请求头：**
```bash
curl -H "X-Request-ID: custom-id-123" http://localhost:8003/v1/ideology-analysis/run
```

**响应头：**
```
X-Request-ID: custom-id-123
```

**日志示例：**
```
2026-03-31 08:00:00 [INFO] [abc-123] POST /v1/ideology-analysis/run - 开始
2026-03-31 08:00:05 [INFO] [abc-123] POST /v1/ideology-analysis/run - 完成 (200) 5.234s
```

### 13.2 API 限流

基于 IP 地址的速率限制，防止滥用：
- 默认限制：60 次/分钟
- 超限返回 429 状态码

### 13.3 健康检查增强

`GET /health` 返回详细系统状态：

```json
{
  "status": "ok",
  "llm": {
    "circuit_breaker": "closed",
    "failure_count": 0
  },
  "lexicon": {
    "loaded": true,
    "categories_count": 4
  },
  "blacklist": {
    "loaded": true,
    "categories_count": 3
  }
}
```

### 13.4 Token 使用统计

所有 LLM 接口返回 token 使用情况，便于成本核算：

```json
{
  "usage": {
    "prompt_tokens": 1250,
    "completion_tokens": 180,
    "total_tokens": 1430
  }
}
```

**支持接口：**
- `POST /v1/ideology-analysis/run`
- `POST /v1/ideology-stance/check`
- `POST /v1/value-judgment/check`

### 13.5 Prompt Caching 优化

针对豆包模型自动启用 prompt caching，大幅降低 token 成本：

```bash
LLM_MODEL=doubao-seed-2-0-mini-260215
```

**成本节省：**
- 价值观检测：从 ~4000 tokens 降至 ~1100 tokens（节省 73%）
- 系统提示词缓存命中后按 1/10 价格计费

### 13.6 定时任务

系统自动在每天 02:00 刷新词库，保持数据最新：

```
2026-03-31 02:00:00 [INFO] 定时任务已启动：每天 02:00 自动刷新词库
```

### 13.7 监控指标

`GET /v1/ideology-analysis/metrics` 提供完整的服务监控数据：

```json
{
  "llm": {
    "calls_total": 1500,
    "calls_success": 1485,
    "calls_failed": 15,
    "success_rate": 99.0,
    "latency_avg_ms": 1250.5,
    "latency_p50_ms": 1180.0,
    "latency_p99_ms": 2300.0,
    "error_counts": {
      "timeout": 10,
      "http_429": 5
    }
  },
  "services": {
    "ideology_analysis": {
      "total": 500,
      "success": 495,
      "failed": 5,
      "success_rate": 99.0,
      "latency_avg_ms": 3500.0,
      "latency_p50_ms": 3200.0,
      "latency_p99_ms": 5000.0
    },
    "blacklist": {...},
    "stance": {...},
    "value_judgment": {...}
  }
}
```

### 13.8 熔断保护

LLM 连续失败达到阈值后自动熔断，避免雪崩：

```bash
CIRCUIT_BREAKER_FAILURE_THRESHOLD=10
CIRCUIT_BREAKER_TIMEOUT_SECONDS=60
```

**熔断状态查询：**
```bash
curl http://localhost:8003/v1/ideology-analysis/circuit-breaker
```

### 13.9 并发控制

通过 Semaphore 限制 LLM 并发调用数，防止资源耗尽：

```bash
LLM_MAX_CONCURRENCY=20
```

### 13.10 日志轮转

自动管理日志文件，防止磁盘占满：
- 单文件最大 10MB
- 保留 3 个备份文件
- 日志路径：`logs/app.log`

### 13.11 日志查看与问题排查

#### 日志查看方式

**实时查看日志：**
```bash
# 查看最新日志
tail -f logs/app.log

# 查看最近100行
tail -n 100 logs/app.log

# 搜索特定请求ID的日志
grep "abc-123" logs/app.log

# 搜索错误日志
grep "ERROR" logs/app.log

# 查看特定时间段的日志
grep "2026-03-31 08:" logs/app.log
```

**日志级别：**
- `DEBUG`: 详细调试信息（包含请求参数、LLM 输入输出）
- `INFO`: 关键流程信息（请求开始/结束、耗时）
- `WARNING`: 警告信息（LLM 拒绝、格式异常）
- `ERROR`: 错误信息（调用失败、异常堆栈）

**日志格式：**
```
2026-03-31 08:00:00 [INFO] [abc-123] POST /v1/ideology-analysis/run - 开始
2026-03-31 08:00:05 [INFO] [abc-123] POST /v1/ideology-analysis/run - 完成 (200) 5.234s
```

每条日志包含：时间戳、级别、Request ID、模块名、消息内容

#### 问题排查策略

**1. 获取 Request ID**

每个请求的响应头都会返回 `X-Request-ID`，业务方应记录此 ID 用于问题排查：

```bash
# 命令行测试
curl -i http://localhost:8003/v1/ideology-analysis/run \
  -H "Content-Type: application/json" \
  -d '{"segments": [...]}'

# 响应头示例
HTTP/1.1 200 OK
X-Request-ID: abc-123-def-456
Content-Type: application/json
```

**业务方集成建议：**
- 从响应头提取 `X-Request-ID` 并记录到业务日志
- 发生错误时，将 Request ID 提供给运维人员排查
- 可选：在请求头中主动传入 `X-Request-ID`（自定义 ID）

**集成示例：**

```python
# Python 示例
import requests
import logging

response = requests.post(
    "http://localhost:8003/v1/ideology-analysis/run",
    json={"segments": [...]},
    headers={"X-Request-ID": "biz-order-12345"}  # 可选：使用业务ID
)

request_id = response.headers.get("X-Request-ID")
logging.info(f"思政分析完成，Request ID: {request_id}")

if response.status_code != 200:
    logging.error(f"请求失败，Request ID: {request_id}，请联系运维排查")
```

```java
// Java 示例
import okhttp3.*;

OkHttpClient client = new OkHttpClient();
Request request = new Request.Builder()
    .url("http://localhost:8003/v1/ideology-analysis/run")
    .post(RequestBody.create(json, MediaType.parse("application/json")))
    .addHeader("X-Request-ID", "biz-order-12345")  // 可选
    .build();

Response response = client.newCall(request).execute();
String requestId = response.header("X-Request-ID");
logger.info("思政分析完成，Request ID: " + requestId);
```

```javascript
// JavaScript/Node.js 示例
const axios = require('axios');

const response = await axios.post(
  'http://localhost:8003/v1/ideology-analysis/run',
  { segments: [...] },
  { headers: { 'X-Request-ID': 'biz-order-12345' } }  // 可选
);

const requestId = response.headers['x-request-id'];
console.log(`思政分析完成，Request ID: ${requestId}`);

// 错误处理
try {
  await axios.post(...);
} catch (error) {
  const requestId = error.response?.headers['x-request-id'];
  console.error(`请求失败，Request ID: ${requestId}，请联系运维排查`);
}
```

**2. 追踪完整请求链**
```bash
# 用 Request ID 过滤日志
grep "[abc-123]" logs/app.log
```

**3. 常见问题排查**

| 问题 | 排查方法 |
|------|----------|
| LLM 调用失败 | 搜索 "LLM 调用失败" 或 "ERROR"，检查熔断器状态 |
| 响应超时 | 搜索 "timeout"，检查 LLM_MAX_CONCURRENCY 配置 |
| 词库未加载 | 检查 `/health` 接口，查看 lexicon.loaded 状态 |
| Token 消耗异常 | 查看响应中的 usage 字段，检查是否启用 prompt caching |
| 熔断器开启 | 访问 `/v1/ideology-analysis/circuit-breaker` 查看状态 |

**4. 性能分析**
```bash
# 查看慢请求（耗时 > 5s）
grep "完成" logs/app.log | awk '$NF > 5'

# 统计接口调用次数
grep "POST /v1/" logs/app.log | cut -d' ' -f4 | sort | uniq -c
```

**5. 调试模式**

修改 `app/main.py` 启用 DEBUG 级别：
```python
logging.basicConfig(
    level=logging.DEBUG,  # 改为 DEBUG
    ...
)
```

重启服务后可看到详细的请求参数、LLM 输入输出等信息。

---

## 14. 扩展与定制

### 更换 LLM 后端

系统兼容任意 OpenAI `/chat/completions` 格式端点，修改 `.env` 即可：

```bash
# Azure OpenAI
LLM_BASE_URL=https://your-resource.openai.azure.com/openai/deployments/gpt-4o
LLM_API_KEY=your-azure-key

# 本地 Ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen2.5:7b
```

### 调整切片粒度

`window_seconds` 现在是请求参数，可以按需指定：

```json
{
  "segments": [...],
  "window_seconds": 90
}
```

### 动态扩充词库

业务侧有新的三级词库时，通过 `PUT /v1/ideology-analysis/lexicon` 全量导入，或逐级追加：

```bash
# 新增一级分类"劳动教育"及其下内容
curl -X POST http://localhost:8003/v1/ideology-analysis/lexicon/categories/劳动教育

curl -X POST http://localhost:8003/v1/ideology-analysis/lexicon/categories/劳动教育/children \
  -H "Content-Type: application/json" \
  -d '{"name": "劳动精神", "keywords": ["劳动最光荣", "劳模精神", "劳动创造价值", "工农联盟"]}'

curl -X POST http://localhost:8003/v1/ideology-analysis/lexicon/categories/劳动教育/children \
  -H "Content-Type: application/json" \
  -d '{"name": "实践育人", "keywords": ["产教融合", "校企合作", "实习实训", "工学结合"]}'
```

### 按课程类型配置打分基线

打分配置随每次请求传入，不同课程类型直接在请求体中指定：

```bash
# 思政课（高密度、高广度要求）
curl -X POST http://localhost:8003/v1/ideology-analysis/run \
  -H "Content-Type: application/json" \
  -d '{
    "segments": [...],
    "scoring": {
      "weight_density": 40.0,
      "weight_quality": 40.0,
      "weight_breadth": 20.0,
      "density_baseline_sec": 300.0,
      "breadth_baseline_count": 4
    }
  }'

# 专业课（以质量为主，密度要求低）
curl -X POST http://localhost:8003/v1/ideology-analysis/run \
  -H "Content-Type: application/json" \
  -d '{
    "segments": [...],
    "scoring": {
      "weight_density": 30.0,
      "weight_quality": 50.0,
      "weight_breadth": 20.0,
      "density_baseline_sec": 120.0,
      "breadth_baseline_count": 2
    }
  }'
```
