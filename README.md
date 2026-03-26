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
10. [立场研判](#10-立场研判)
11. [LLM 提示词](#11-llm-提示词)
12. [扩展与定制](#12-扩展与定制)

---

## 1. 项目概述

本系统面向高校课堂，对 ASR（自动语音识别）转写文本进行**思政融入度**自动分析，输出量化评估报告。

### 整体流程

```
ASR 转写 JSON
      │
      ▼
  黑名单检测
  (二级结构：实体库 > 关键词，直接在原始 segments 上匹配)
      │
      ▼
  贪婪累积切片
  (window_seconds 可按请求指定，默认 120s)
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
  AnalysisReport JSON（含思政分析 + 黑名单命中记录）
```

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

---

## 3. 项目结构

```
ideo/
├── app/
│   ├── main.py                      # FastAPI 入口，注册路由
│   ├── core/
│   │   └── config.py                # pydantic-settings 配置
│   ├── models/
│   │   └── schemas.py               # 所有 Pydantic 数据模型
│   ├── api/v1/routes/
│   │   ├── analysis.py              # POST /v1/analysis/run
│   │   └── lexicon.py               # 词库三级 CRUD，9 个端点
│   ├── services/
│   │   ├── slicer.py                # 滑动窗口切片
│   │   ├── lexicon_filter.py        # 三级词库粗排 + 内存 CRUD
│   │   ├── llm_client.py            # httpx 异步 LLM 客户端
│   │   ├── analyzer.py              # 粗排→LLM精排，并发控制
│   │   └── scorer.py                # 三维打分公式
│   └── data/
│       └── lexicon.json             # 词库种子数据（启动时加载到内存）
├── prompts/
│   └── ideology_analysis.md         # LLM 系统提示词（热更新）
├── .env                             # 环境变量（不提交 git）
└── requirements.txt
```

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
| `WINDOW_SECONDS` | `120` | 滑动窗口大小（秒） |
| `STEP_SECONDS` | `60` | 滑动步长（秒），步长 < 窗口时产生重叠 |
| `CIRCUIT_BREAKER_FAILURE_THRESHOLD` | `10` | 触发熔断的连续失败次数 |
| `CIRCUIT_BREAKER_TIMEOUT_SECONDS` | `60` | 熔断恢复等待时间（秒） |

### 使用私有部署的 LLM

```bash
# vLLM / Ollama 兼容端点
LLM_BASE_URL=http://localhost:8000/v1
LLM_API_KEY=none
LLM_MODEL=qwen2.5-7b-instruct
```

---

## 5. 核心流程

### 5.1 滑动窗口切片（slicer.py）

将 ASR segments 按时间戳切成重叠窗口，每个窗口内的 segments 拼接为纯文本。

**示例：** 一节 10 分钟课程（600s），window=120s，step=60s，产生 9 个切片：

```
窗口 1: [0s,   120s]
窗口 2: [60s,  180s]
窗口 3: [120s, 240s]
...
窗口 9: [480s, 600s]
```

重叠设计确保跨窗口边界的思政内容不会被遗漏。

### 5.2 词库智能匹配（lexicon_filter.py + analyzer.py）

系统采用**LLM语义匹配**策略，而非简单字符串包含，提升匹配准确性。

**匹配流程：**

1. **构建词库上下文**：根据词库规模采用分级策略
2. **LLM语义匹配**：将词库和文本一起发送给LLM，由LLM识别匹配的关键词
3. **维度推导**：根据LLM返回的关键词，映射到对应的一级分类

**词库上下文分级策略：**

- **≤100个关键词**：详细列出所有词及其分类
  ```
  参考词库：
  【家国情怀】北斗导航(大国重器), 高铁(大国重器), 为人师表(文化自信)...
  【职业素养】工匠精神(工匠精神), 精益求精(工匠精神), 敬业精神(职业道德)...
  ```

- **101-500个关键词**：每个二级分类采样3个代表词
  ```
  参考词库（共237个关键词）：
  【家国情怀】大国重器:北斗导航,高铁,航天工程...; 文化自信:为人师表,教书育人,因材施教...
  【职业素养】工匠精神:工匠精神,精益求精,匠心...; 职业道德:职业道德,敬业精神,团结协作...
  ```

- **>500个关键词**：仅列出分类结构
  ```
  参考词库分类（共1247个关键词）：
  【家国情怀】文化自信, 社会责任, 大国重器
  【理想信念】爱国主义, 政治认同, 核心价值观
  【职业素养】工匠精神, 职业道德
  【科技创新】创新驱动, 绿色发展, 全球视野
  ```

**LLM匹配优势：**
- 语义理解，避免误匹配（如"国家公园"不会匹配"国家"）
- 识别同义词和变体表达
- 结合上下文判断关键词的实际含义

### 5.3 LLM 精排（analyzer.py + llm_client.py）

所有切片都会经过 LLM 分析。命中的关键词连同层级信息作为 hint 注入 prompt，帮助 LLM 理解上下文：

```
已检测到关键词：
- 北斗导航（家国情怀 > 大国重器）
- 工匠精神（职业素养 > 工匠精神）
```

**可靠性保障：**
- 切片按批次处理（批次大小 = `LLM_MAX_CONCURRENCY`），避免大量协程同时创建导致内存问题
- LLM 调用失败自动重试最多 3 次，指数退避（1s → 2s → 4s）
- 异常分类记录：超时、HTTP 错误、解析错误分别记录日志
- 单个切片失败降级为 `has_ideology=False`，不影响其他切片
- 熔断保护：连续失败达到阈值后自动熔断，等待恢复

**性能优化：**
- 全局 HTTP 连接池复用（最大 100 连接，保持 20 个长连接）
- 分离超时配置：连接 10s，读取 60s，写入 10s
- 所有指标通过 `GET /v1/analysis/metrics` 查询

### 5.4 维度推导

`dimensions` 字段**从命中关键词的一级分类推导**，而非依赖 LLM 自由发挥，保证结果与词库定义一致：

```python
# has_ideology=True 时
dimensions = list({m.level1 for m in matched})
# 例如：["家国情怀", "职业素养"]
```

---

## 6. API 接口文档

### 6.1 分析接口

#### `POST /v1/analysis/run`

提交 ASR 转写 JSON，返回思政融入度分析报告（含思政分析和黑名单检测结果）。打分配置通过 `scoring` 字段随请求传入，不传则使用默认值。

**请求参数说明：**
- `course_id`（可选）：课程标识，用于下游系统关联分析结果，不参与计算逻辑
- `segments`（必填）：ASR 转写的文本片段列表
- `window_seconds`（可选）：切片窗口大小，默认 120 秒
- `scoring`（可选）：打分配置，不传则使用默认值

**请求体：**

```json
{
  "course_id": "CS101-2024-spring-week03",
  "segments": [
    {"start_time": 0.0,   "end_time": 8.5,  "text": "同学们好，今天我们来学习数据结构中的树形结构。"},
    {"start_time": 8.5,   "end_time": 20.0, "text": "树结构在计算机科学中非常重要，就像我们中华民族的家谱一样，体现了传承与联系。"},
    {"start_time": 20.0,  "end_time": 45.0, "text": "二叉树的定义是每个节点最多有两个子节点..."},
    {"start_time": 45.0,  "end_time": 70.0, "text": "华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。"},
    {"start_time": 70.0,  "end_time": 120.0,"text": "接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。"}
  ],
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
  "course_id": "CS101-2024-spring-week03",
  "segments": [...],
  "scoring": {"weight_quality": 50.0}
}
```

**响应体：**

```json
{
  "course_id": "CS101-2024-spring-week03",
  "total_seconds": 120.0,
  "ideology_seconds": 120.0,
  "ideology_slices": [
    {
      "start_time": 0.0,
      "end_time": 120.0,
      "text": "同学们好，今天我们来学习数据结构中的树形结构。树结构在计算机科学中非常重要，就像我们中华民族的家谱一样，体现了传承与联系。二叉树的定义是每个节点最多有两个子节点。华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。",
      "has_ideology": true,
      "quality": "中",
      "dimensions": ["大国重器", "工匠精神"],
      "evidence": "结合鸿蒙系统讲解科技强国，并以工匠精神引导编程态度，与专业内容有一定融合",
      "matched_keywords": ["科技强国", "工匠精神"]
    }
  ],
  "score": {
    "d1_density": 66.67,
    "d2_quality": 60.0,
    "d3_breadth": 100.0,
    "total": 72.0
  },
  "blacklist_hits": []
}
```

**响应字段说明：**
- `blacklist_hits`：黑名单命中记录列表，每条记录包含 `category`（实体库名称）、`keyword`（关键词）、`start_time`/`end_time`（时间范围）、`text`（原始文本）

---

#### `GET /v1/analysis/metrics`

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

#### `GET /v1/analysis/circuit-breaker`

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

#### `POST /v1/analysis/reload-config`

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

词库存储在**进程内存**中，服务启动时从远端 URL 或本地种子文件加载。通过以下接口动态管理，但修改仅在内存中生效，重启后恢复。

#### `POST /v1/lexicon/webhook/reload`

Webhook 接口：远端词库更新时调用此接口刷新本地缓存。

**响应示例：**

```json
{
  "categories": [...]
}
```

---

#### `GET /v1/lexicon`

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

#### `PUT /v1/lexicon`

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

#### `POST /v1/lexicon/categories/{l1_name}`

新增一级分类（已存在时忽略）。

```bash
curl -X POST http://localhost:8003/v1/lexicon/categories/劳动教育
```

---

#### `DELETE /v1/lexicon/categories/{l1_name}`

删除整个一级分类及其下所有内容。

```bash
curl -X DELETE http://localhost:8003/v1/lexicon/categories/劳动教育
```

---

#### `POST /v1/lexicon/categories/{l1_name}/children`

在指定一级分类下新增二级分类，或向已有二级分类合并关键词。

**示例：** 在"家国情怀"下新增"劳动精神"二级分类

```bash
curl -X POST http://localhost:8003/v1/lexicon/categories/家国情怀/children \
  -H "Content-Type: application/json" \
  -d '{"name": "劳动精神", "keywords": ["劳动最光荣", "劳模精神", "劳动创造价值"]}'
```

---

#### `DELETE /v1/lexicon/categories/{l1_name}/children/{l2_name}`

删除整个二级分类及其下所有关键词。

```bash
curl -X DELETE http://localhost:8003/v1/lexicon/categories/家国情怀/children/劳动精神
```

---

#### `POST /v1/lexicon/categories/{l1_name}/children/{l2_name}/keywords`

向已有二级分类追加关键词（自动去重）。

```bash
curl -X POST \
  http://localhost:8003/v1/lexicon/categories/家国情怀/children/大国重器/keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["天宫空间站", "歼-20", "国产大飞机"]}'
```

---

#### `DELETE /v1/lexicon/categories/{l1_name}/children/{l2_name}/keywords`

从二级分类中删除指定关键词。

```bash
curl -X DELETE \
  http://localhost:8003/v1/lexicon/categories/家国情怀/children/大国重器/keywords \
  -H "Content-Type: application/json" \
  -d '{"keywords": ["卡脖子"]}'
```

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

系统提供三种词库刷新方式：

1. **启动时加载**：服务启动时自动从远端或本地加载词库
2. **定时自动刷新**：每天凌晨 02:00 自动从远端重新加载最新词库
3. **Webhook 触发刷新**：远端词库更新后，调用 `POST /v1/lexicon/webhook/reload` 立即刷新

**配置远端词库源：**

```bash
# .env 文件
LEXICON_SOURCE_URL=http://java-service:8080/api/ideology/lexicon
```

留空则仅使用本地种子文件。

**手动触发刷新：**

```bash
curl -X POST http://localhost:8003/v1/lexicon/webhook/reload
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

黑名单用于检测课堂中的高危实体内容，采用二级结构（实体库 > 关键词），直接在原始 ASR segments 上进行匹配。

### 黑名单刷新机制

系统提供两种黑名单刷新方式：

1. **启动时加载**：服务启动时自动从远端或本地加载黑名单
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

黑名单检测在思政分析的切片上执行，使用与思政分析相同的切片逻辑（短 segment 累积合并）。检测流程：

1. 对 ASR segments 进行切片（window_seconds 默认 120 秒）
2. 在切片文本中匹配黑名单关键词
3. 返回命中记录，包含：
   - 实体库名称
   - 命中的关键词
   - 时间范围（start_time/end_time）
   - 切片文本内容

### API 接口

#### `GET /v1/blacklist`

获取完整黑名单数据。

**响应示例：**

```json
{
  "categories": [
    {
      "name": "政治敏感",
      "keywords": ["党", "法轮功"]
    },
    {
      "name": "暴力恐怖",
      "keywords": ["杀人直播", "自制爆炸物教程"]
    }
  ]
}
```

#### `POST /v1/blacklist/webhook/reload`

Webhook 接口：远端黑名单更新时调用此接口刷新本地缓存。

---

## 10. 立场研判

立场研判功能基于大模型的语义分析能力，根据自定义规则判断文本内容是否存在违规表述。

### 功能特点

- **自定义规则**：支持传入任意规则（名称 + 释义）
- **语义理解**：基于 LLM 深度理解文本含义，而非简单关键词匹配
- **敏感度调节**：支持三种敏感度模式
  - 高灵敏度：宁可错报，不可漏报
  - 均衡模式：标准语义匹配
  - 低灵敏度：仅拦截极端确凿违规
- **置信度评估**：返回判定置信度（高/中/低）

### API 接口

#### `POST /v1/stance/check`

对文本进行立场研判，返回各规则的检测结果。

**请求体：**

```json
{
  "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
  "start_time": 120.5,
  "end_time": 135.8,
  "rules": [
    {
      "name": "历史虚无主义传播",
      "definition": "检测讲授历史事件或英雄人物时，是否存在戏谑、解构、抹黑或偏离官方定性的言论。"
    },
    {
      "name": "价值观偏离",
      "definition": "检测是否存在违背社会主义核心价值观的表述。"
    }
  ],
  "sensitivity": "均衡模式"
}
```

**请求参数说明：**
- `text`（必填）：待检测文本内容
- `start_time`（必填）：开始时间（秒）
- `end_time`（必填）：结束时间（秒）
- `rules`（必填）：立场研判规则列表
- `sensitivity`（可选）：敏感度，默认"均衡模式"

**响应体：**

```json
{
  "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
  "start_time": 120.5,
  "end_time": 135.8,
  "results": [
    {
      "rule_name": "历史虚无主义传播",
      "is_violation": false,
      "confidence": "高",
      "evidence": "文本客观陈述历史事实，未发现戏谑、解构或抹黑表述。"
    },
    {
      "rule_name": "价值观偏离",
      "is_violation": false,
      "confidence": "高",
      "evidence": "文本内容符合主流价值观，无违背表述。"
    }
  ]
}
```

---

## 11. LLM 提示词

系统提示词位于 `prompts/ideology_analysis.md`，每次 LLM 调用时动态读取，**修改文件后无需重启服务即可生效**。

### LLM 输入格式

```
system: <ideology_analysis.md 内容>

user:
接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。
华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。

已检测到关键词：
- 工匠精神（职业素养 > 工匠精神）
- 科技强国（科技创新 > 创新驱动）
```

### LLM 期望输出格式

```json
{
  "has_ideology": true,
  "quality": "中",
  "evidence": "结合鸿蒙系统讲解科技强国，以工匠精神引导编程态度，与专业内容有一定融合"
}
```

`dimensions` 字段由系统从命中关键词的一级分类自动推导，不依赖 LLM 输出，保证与词库定义一致。

### 降级策略

LLM 调用失败时自动重试最多 3 次（指数退避：1s → 2s → 4s）。以下情况会触发重试：
- 网络超时
- 服务端错误（5xx）
- 其他未知异常

以下情况直接降级不重试：
- 客户端错误（4xx，如 API key 无效、限流）
- JSON 解析失败

所有异常都会记录详细日志，便于排查问题。降级后该切片标记为：

```json
{"has_ideology": false}
```

不影响其他切片的正常处理，最终报告中该切片不计入得分。

---

## 12. 扩展与定制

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

较短片段（5 分钟）：

```bash
WINDOW_SECONDS=60
STEP_SECONDS=30
```

完整 45 分钟课程（减少切片数量）：

```bash
WINDOW_SECONDS=180
STEP_SECONDS=90
```

### 动态扩充词库

业务侧有新的三级词库时，通过 `PUT /v1/lexicon` 全量导入，或逐级追加：

```bash
# 新增一级分类"劳动教育"及其下内容
curl -X POST http://localhost:8003/v1/lexicon/categories/劳动教育

curl -X POST http://localhost:8003/v1/lexicon/categories/劳动教育/children \
  -H "Content-Type: application/json" \
  -d '{"name": "劳动精神", "keywords": ["劳动最光荣", "劳模精神", "劳动创造价值", "工农联盟"]}'

curl -X POST http://localhost:8003/v1/lexicon/categories/劳动教育/children \
  -H "Content-Type: application/json" \
  -d '{"name": "实践育人", "keywords": ["产教融合", "校企合作", "实习实训", "工学结合"]}'
```

### 按课程类型配置打分基线

打分配置随每次请求传入，不同课程类型直接在请求体中指定：

```bash
# 思政课（高密度、高广度要求）
curl -X POST http://localhost:8003/v1/analysis/run \
  -H "Content-Type: application/json" \
  -d '{
    "course_id": "ideological-course-01",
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
curl -X POST http://localhost:8003/v1/analysis/run \
  -H "Content-Type: application/json" \
  -d '{
    "course_id": "cs101-week03",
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
