# API 接口文档

本文档基于当前代码生成，路由聚合入口为 `app/api/v2/router.py`，对外统一前缀为 `/v2`。

## 通用说明

- Base URL：`http://localhost:8003`
- OpenAPI 文档：`GET /docs`
- 健康检查：`GET /health`
- 请求体格式：`application/json`
- 请求追踪：
  - 请求头可传 `X-Request-ID`
  - 不传时服务端自动生成
  - 响应头会返回 `X-Request-ID`

### 通用模型

#### `ASRSegment`

```json
{
  "start_time": 0,
  "end_time": 10,
  "text": "课堂文本片段"
}
```

- `start_time`: `number | string`，开始时间，通常为秒
- `end_time`: `number | string`，结束时间，通常为秒
- `text`: `string`，文本内容

#### `UsageInfo`

```json
{
  "prompt_tokens": 0,
  "completion_tokens": 0,
  "total_tokens": 0
}
```

- `prompt_tokens`: `integer`，提示词 token 数
- `completion_tokens`: `integer`，生成 token 数
- `total_tokens`: `integer`，总 token 数

### 通用错误响应

```json
{
  "detail": {
    "code": "E1001",
    "message": "错误信息"
  }
}
```

常见错误码：

- `E1001`: 参数错误，HTTP 400
- `E1004`: 资源不存在，HTTP 404
- `E2001`: LLM 不可用，HTTP 503
- `E2002`: 熔断器开启，HTTP 503
- `E3001`: 请求超时，HTTP 504
- `E9999`: 内部错误，HTTP 500

---

## 1. 系统接口

### 1.1 健康检查

```http
GET /health
```

#### 请求参数

无。

#### 响应参数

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
  },
  "sensitive": {
    "loaded": true,
    "categories_count": 3
  },
  "risk_rules": {
    "loaded": true,
    "rules_count": 2
  }
}
```

- `status`: 服务状态
- `llm.circuit_breaker`: LLM 熔断状态，`open` 或 `closed`
- `llm.failure_count`: 熔断器失败计数
- `lexicon.loaded`: 思政词库是否加载
- `lexicon.categories_count`: 思政词库一级分类数量
- `blacklist.loaded`: 黑名单实体库是否加载
- `blacklist.categories_count`: 黑名单实体库数量
- `sensitive.loaded`: 敏感词库是否加载
- `sensitive.categories_count`: 敏感词分类数量
- `risk_rules.loaded`: 风控规则库是否加载
- `risk_rules.rules_count`: 风控规则数量

---

## 2. 思政融入度分析

模块前缀：`/v2/ideology-analysis`

### 2.1 执行思政融入度分析

```http
POST /v2/ideology-analysis/run
```

#### 请求体：`ASRInput`

```json
{
  "segments": [
    {
      "start_time": 0,
      "end_time": 60,
      "text": "今天结合二十大精神讲改革开放。"
    }
  ],
  "window_seconds": 60,
  "scoring": {
    "weight_density": 50,
    "weight_quality": 30,
    "weight_breadth": 20,
    "density_baseline_sec": 180,
    "breadth_baseline_count": 2
  }
}
```

- `segments`: `ASRSegment[]`，必填，ASR 转录片段列表
- `window_seconds`: `integer`，选填，默认 `60`，切片窗口大小，必须 `> 0`
- `scoring`: `ScoringConfig | null`，选填，评分配置；不传则使用默认值
- `scoring.weight_density`: `number`，默认 `50.0`，D1 时间密度权重，必须 `>= 0`
- `scoring.weight_quality`: `number`，默认 `30.0`，D2 融入质量权重，必须 `>= 0`
- `scoring.weight_breadth`: `number`，默认 `20.0`，D3 维度广度权重，必须 `>= 0`
- `scoring.density_baseline_sec`: `number`，默认 `180.0`，时间密度基线秒数，必须 `> 0`
- `scoring.breadth_baseline_count`: `integer`，默认 `2`，维度广度基线数量，必须 `> 0`

#### 响应体：`AnalysisReport`

```json
{
  "request_id": "demo-001",
  "total_seconds": "120.0",
  "ideology_seconds": "60.0",
  "ideology_slices": [
    {
      "start_time": "0.0",
      "end_time": "60.0",
      "text": "今天结合二十大精神讲改革开放。",
      "has_ideology": true,
      "dimensions": ["政治认同"],
      "naturalness": "高",
      "summary": "结合二十大精神讲解改革开放。",
      "evidence": "文本中出现思政相关表达并与课程内容结合。",
      "highlights": ["二十大精神", "改革开放"]
    }
  ],
  "score": {
    "d1_density": 50.0,
    "d2_quality": 100.0,
    "d3_breadth": 50.0,
    "total": 70.0
  },
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

- `request_id`: 请求 ID
- `total_seconds`: 总时长
- `ideology_seconds`: 思政融入片段总时长
- `ideology_slices`: `SliceAnalysis[]`，仅返回 `has_ideology=true` 的切片
- `ideology_slices[].start_time`: 切片开始时间
- `ideology_slices[].end_time`: 切片结束时间
- `ideology_slices[].text`: 原始切片文本
- `ideology_slices[].has_ideology`: 是否包含思政元素
- `ideology_slices[].dimensions`: 命中的思政维度
- `ideology_slices[].naturalness`: 融入自然度，取值 `高` / `中` / `低`
- `ideology_slices[].summary`: 摘要
- `ideology_slices[].evidence`: 判定依据
- `ideology_slices[].highlights`: 高亮关键词
- `score.d1_density`: D1 时间密度得分，0-100
- `score.d2_quality`: D2 融入质量得分，0-100
- `score.d3_breadth`: D3 维度广度得分，0-100
- `score.total`: 加权总分，0-100
- `usage`: LLM token 用量

### 2.2 获取指标

```http
GET /v2/ideology-analysis/metrics
```

#### 请求参数

无。

#### 响应体

返回 LLM 调用统计与服务接口调用统计。

```json
{
  "llm": {
    "calls_total": 0,
    "calls_success": 0,
    "calls_failed": 0,
    "success_rate": 0.0,
    "latency_avg_ms": 0.0,
    "latency_p50_ms": 0.0,
    "latency_p99_ms": 0.0,
    "error_counts": {}
  },
  "services": {
    "ideology_analysis": {
      "total": 0,
      "success": 0,
      "failed": 0,
      "success_rate": 0.0,
      "latency_avg_ms": 0.0,
      "latency_p50_ms": 0.0,
      "latency_p99_ms": 0.0
    }
  }
}
```

### 2.3 获取熔断器状态

```http
GET /v2/ideology-analysis/circuit-breaker
```

#### 请求参数

无。

#### 响应体

返回熔断器运行状态，字段以当前实现为准，通常包含：

```json
{
  "state": "closed",
  "failure_count": 0,
  "last_failure_time": null
}
```

### 2.4 热重载配置

```http
POST /v2/ideology-analysis/reload-config
```

#### 请求参数

无。

#### 响应体

返回配置重载结果，字段以当前实现为准，通常包含：

```json
{
  "status": "success"
}
```

### 2.5 获取思政词库

```http
GET /v2/ideology-analysis/lexicon
```

#### 请求参数

无。

#### 响应体：`LexiconData`

```json
{
  "categories": [
    {
      "name": "一级分类",
      "children": [
        {
          "name": "二级分类",
          "keywords": ["关键词1", "关键词2"]
        }
      ]
    }
  ]
}
```

- `categories`: `LexiconLevel1[]`
- `categories[].name`: 一级分类名称
- `categories[].children`: 二级分类列表
- `categories[].children[].name`: 二级分类名称
- `categories[].children[].keywords`: 关键词列表

### 2.6 整体替换思政词库

```http
PUT /v2/ideology-analysis/lexicon
```

#### 请求体：`LexiconReplaceRequest`

```json
{
  "categories": [
    {
      "name": "一级分类",
      "children": [
        {
          "name": "二级分类",
          "keywords": ["关键词1"]
        }
      ]
    }
  ]
}
```

#### 响应体

同 `LexiconData`。

### 2.7 重载思政词库

```http
POST /v2/ideology-analysis/lexicon/webhook/reload
```

#### 请求参数

无。

#### 响应体

同 `LexiconData`。

### 2.8 新增思政一级分类

```http
POST /v2/ideology-analysis/lexicon/categories/{l1_name}
```

#### 路径参数

- `l1_name`: `string`，一级分类名称

#### 响应体

同 `LexiconData`。

### 2.9 删除思政一级分类

```http
DELETE /v2/ideology-analysis/lexicon/categories/{l1_name}
```

#### 路径参数

- `l1_name`: `string`，一级分类名称

#### 响应体

同 `LexiconData`。

### 2.10 新增或更新思政二级分类

```http
POST /v2/ideology-analysis/lexicon/categories/{l1_name}/children
```

#### 路径参数

- `l1_name`: `string`，一级分类名称

#### 请求体：`Level2UpsertRequest`

```json
{
  "name": "二级分类",
  "keywords": ["关键词1", "关键词2"]
}
```

- `name`: `string`，二级分类名称
- `keywords`: `string[]`，关键词列表，默认 `[]`

#### 响应体

同 `LexiconData`。

### 2.11 删除思政二级分类

```http
DELETE /v2/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}
```

#### 路径参数

- `l1_name`: `string`，一级分类名称
- `l2_name`: `string`，二级分类名称

#### 响应体

同 `LexiconData`。

### 2.12 添加思政关键词

```http
POST /v2/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}/keywords
```

#### 路径参数

- `l1_name`: `string`，一级分类名称
- `l2_name`: `string`，二级分类名称

#### 请求体：`KeywordsModifyRequest`

```json
{
  "keywords": ["关键词1", "关键词2"]
}
```

#### 响应体

同 `LexiconData`。

### 2.13 删除思政关键词

```http
DELETE /v2/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}/keywords
```

#### 路径参数

- `l1_name`: `string`，一级分类名称
- `l2_name`: `string`，二级分类名称

#### 请求体：`KeywordsModifyRequest`

```json
{
  "keywords": ["关键词1"]
}
```

#### 响应体

同 `LexiconData`。

---

## 3. 黑名单检测

模块前缀：`/v2/blacklist`

### 3.1 获取黑名单实体库

```http
GET /v2/blacklist
```

#### 请求参数

无。

#### 响应体：`BlacklistData`

```json
{
  "categories": [
    {
      "name": "实体库名称",
      "keywords": ["关键词1", "关键词2"]
    }
  ]
}
```

- `categories`: `BlacklistCategory[]`
- `categories[].name`: 实体库名称
- `categories[].keywords`: 关键词列表

### 3.2 重载黑名单实体库

```http
POST /v2/blacklist/webhook/reload
```

#### 请求参数

无。

#### 响应体

同 `BlacklistData`。

### 3.3 黑名单检测

```http
POST /v2/blacklist/check
```

#### 请求体：`BlacklistCheckRequest`

```json
{
  "segments": [
    {
      "start_time": 0,
      "end_time": 10,
      "text": "待检测文本"
    }
  ],
  "window_seconds": 60
}
```

- `segments`: `ASRSegment[]`，必填
- `window_seconds`: `integer`，选填，默认 `60`，必须 `> 0`

#### 响应体：`BlacklistCheckResponse`

```json
{
  "request_id": "demo-001",
  "hits": [
    {
      "start_time": "0",
      "end_time": "10",
      "text": "待检测文本",
      "keywords": [
        {
          "category": "实体库名称",
          "keyword": "关键词"
        }
      ]
    }
  ]
}
```

- `request_id`: 请求 ID
- `hits`: `BlacklistHit[]`，命中的切片列表
- `hits[].start_time`: 命中切片开始时间
- `hits[].end_time`: 命中切片结束时间
- `hits[].text`: 命中切片文本
- `hits[].keywords`: 命中的关键词列表
- `hits[].keywords[].category`: 实体库名称
- `hits[].keywords[].keyword`: 命中的关键词

### 3.4 新增黑名单实体库

```http
POST /v2/blacklist/categories/{category_name}
```

#### 路径参数

- `category_name`: `string`，实体库名称

#### 响应体

同 `BlacklistData`。

### 3.5 删除黑名单实体库

```http
DELETE /v2/blacklist/categories/{category_name}
```

#### 路径参数

- `category_name`: `string`，实体库名称

#### 响应体

同 `BlacklistData`。

### 3.6 添加黑名单关键词

```http
POST /v2/blacklist/categories/{category_name}/keywords
```

#### 路径参数

- `category_name`: `string`，实体库名称

#### 请求体：`KeywordsModifyRequest`

```json
{
  "keywords": ["关键词1", "关键词2"]
}
```

#### 响应体

同 `BlacklistData`。

### 3.7 删除黑名单关键词

```http
DELETE /v2/blacklist/categories/{category_name}/keywords
```

#### 路径参数

- `category_name`: `string`，实体库名称

#### 请求体：`KeywordsModifyRequest`

```json
{
  "keywords": ["关键词1"]
}
```

#### 响应体

同 `BlacklistData`。

---

## 4. 敏感词检测

模块前缀：`/v2/sensitive`

### 4.1 获取敏感词库

```http
GET /v2/sensitive
```

#### 请求参数

无。

#### 响应体：`SensitiveData`

```json
{
  "categories": [
    {
      "name": "分类名称",
      "keywords": ["关键词1", "关键词2"]
    }
  ]
}
```

- `categories`: `SensitiveCategory[]`
- `categories[].name`: 分类名称
- `categories[].keywords`: 关键词列表

### 4.2 重载敏感词库

```http
POST /v2/sensitive/webhook/reload
```

#### 请求参数

无。

#### 响应体

同 `SensitiveData`。

### 4.3 敏感词检测

```http
POST /v2/sensitive/check
```

#### 请求体：`SensitiveCheckRequest`

```json
{
  "segments": [
    {
      "start_time": 0,
      "end_time": 10,
      "text": "待检测文本"
    }
  ],
  "secondary_check": false
}
```

- `segments`: `ASRSegment[]`，必填
- `secondary_check`: `boolean`，选填，默认 `false`，是否启用 LLM 二次语义验证

#### 响应体：`SensitiveCheckResponse`

```json
{
  "request_id": "demo-001",
  "hits": [
    {
      "start_time": "0",
      "end_time": "10",
      "text": "待检测文本",
      "keywords": [
        {
          "category": "分类名称",
          "keyword": "关键词"
        }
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

- `request_id`: 请求 ID
- `hits`: `SensitiveHit[]`，命中的片段列表
- `hits[].start_time`: 命中片段开始时间
- `hits[].end_time`: 命中片段结束时间
- `hits[].text`: 命中片段文本
- `hits[].keywords`: 命中的关键词列表
- `hits[].keywords[].category`: 分类名称
- `hits[].keywords[].keyword`: 命中的关键词
- `usage`: LLM token 用量；未启用二次校验时通常为 0

---

## 5. 立场检测

模块前缀：`/v2/ideology-stance`

### 5.1 立场检测

```http
POST /v2/ideology-stance/check
```

#### 请求体：`StanceCheckRequest`

```json
{
  "segments": [
    {
      "start_time": 0,
      "end_time": 10,
      "text": "待检测文本",
      "rule": {
        "name": "规则名称",
        "definition": "规则释义"
      }
    }
  ],
  "sensitivity": "均衡模式"
}
```

- `segments`: `StanceSegment[]`，必填，待检测片段列表；每个片段对应一个规则
- `segments[].start_time`: `number | string`，开始时间
- `segments[].end_time`: `number | string`，结束时间
- `segments[].text`: `string`，待检测文本
- `segments[].rule.name`: `string`，规则名称
- `segments[].rule.definition`: `string`，规则释义
- `sensitivity`: `string`，选填，默认 `均衡模式`，取值 `高灵敏度` / `均衡模式` / `低灵敏度`

#### 响应体：`StanceCheckResponse`

```json
{
  "request_id": "demo-001",
  "results": [
    {
      "start_time": "0",
      "end_time": "10",
      "text": "待检测文本",
      "rule_name": "规则名称",
      "is_violation": true,
      "confidence": "高",
      "evidence": "判定依据"
    }
  ],
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

- `request_id`: 请求 ID
- `results`: `StanceSegmentResult[]`，各片段检测结果
- `results[].start_time`: 开始时间
- `results[].end_time`: 结束时间
- `results[].text`: 原始文本
- `results[].rule_name`: 检测规则名称
- `results[].is_violation`: 是否违规
- `results[].confidence`: 置信度，取值 `高` / `中` / `低`
- `results[].evidence`: 判定依据
- `usage`: LLM token 用量

---

## 6. 价值判断检测

模块前缀：`/v2/value-judgment`

### 6.1 价值判断检测

```http
POST /v2/value-judgment/check
```

#### 请求体：`ValueJudgmentRequest`

```json
{
  "course_name": "高等数学",
  "segments": [
    {
      "start_time": 0,
      "end_time": 20,
      "text": "课堂文本片段"
    }
  ],
  "window_seconds": 60
}
```

- `course_name`: `string`，选填，默认 `""`，课程名称
- `segments`: `TextSegment[]`，必填，文本片段列表
- `segments[].start_time`: `number | string`，开始时间
- `segments[].end_time`: `number | string`，结束时间
- `segments[].text`: `string`，文本内容
- `window_seconds`: `number`，选填，默认 `60.0`，短句合并时间窗口，必须 `> 0`

#### 响应体：`ValueJudgmentResponse`

```json
{
  "request_id": "demo-001",
  "model": "qwen3-8b",
  "result": {
    "abnormal": true,
    "info": [
      {
        "abnormal_type": 1,
        "abnormal_type_name": "异常类型名称",
        "content": [
          {
            "text": "异常文本",
            "start_time": "0",
            "end_time": "20",
            "reason": "原因说明"
          }
        ]
      }
    ]
  },
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

- `request_id`: 请求 ID
- `model`: 使用的模型名称
- `result.abnormal`: 是否存在异常
- `result.info`: `AbnormalInfo[]`，异常信息列表
- `result.info[].abnormal_type`: 异常类型，整数 `0-5`，`0` 表示大模型使用规范问题
- `result.info[].abnormal_type_name`: 异常类型名称
- `result.info[].content`: `AbnormalContent[]`，异常内容列表
- `result.info[].content[].text`: 异常文本
- `result.info[].content[].start_time`: 开始时间
- `result.info[].content[].end_time`: 结束时间
- `result.info[].content[].reason`: 异常原因
- `usage`: LLM token 用量

---

## 7. 风控研判

模块前缀：`/v2/risk-control`

### 7.1 风控研判检测

```http
POST /v2/risk-control/check
```

#### 请求体：`RiskCheckRequest`

```json
{
  "segments": [
    {
      "start_time": 0,
      "end_time": 60,
      "text": "待检测课堂文本"
    }
  ],
  "window_seconds": 60
}
```

- `segments`: `ASRSegment[]`，必填，ASR 转录片段列表
- `window_seconds`: `integer`，选填，默认 `60`，切片窗口大小，必须 `> 0`

#### 响应体：`RiskCheckResponse`

```json
{
  "request_id": "demo-001",
  "hits": [
    {
      "rule_id": "rule-001",
      "rule_name": "历史虚无主义传播",
      "risk_level": "极高风险",
      "business_scenario": "检测讲授历史事件或英雄人物时是否存在偏离官方定性的言论。",
      "judgment_mode": "llm_context",
      "start_time": "0",
      "end_time": "60",
      "text": "待检测课堂文本",
      "hit_categories": ["政治高危词汇库", "争议历史事件节点"],
      "hit_keywords": [
        {
          "category": "政治高危词汇库",
          "keyword": "关键词1"
        }
      ],
      "is_violation": true,
      "confidence": "高",
      "evidence": "判定依据"
    }
  ],
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

- `request_id`: 请求 ID
- `hits`: `RiskRuleHit[]`，命中并完成研判的记录；没有命中时为 `[]`
- `hits[].rule_id`: 风控规则 ID
- `hits[].rule_name`: 风控规则名称
- `hits[].risk_level`: 风险等级，取值 `极高风险` / `高风险` / `中风险`
- `hits[].business_scenario`: 业务场景描述
- `hits[].judgment_mode`: 研判方式，取值 `rule_direct` / `llm_stance` / `llm_context`
- `hits[].start_time`: 命中切片开始时间
- `hits[].end_time`: 命中切片结束时间
- `hits[].text`: 命中切片原始文本
- `hits[].hit_categories`: 本次触发命中的实体库名称列表
- `hits[].hit_keywords`: 本次触发命中的关键词列表
- `hits[].hit_keywords[].category`: 实体库名称
- `hits[].hit_keywords[].keyword`: 命中的关键词
- `hits[].is_violation`: 是否违规
- `hits[].confidence`: 置信度，取值 `高` / `中` / `低`
- `hits[].evidence`: 判定依据
- `usage`: LLM token 用量；`rule_direct` 不调用 LLM

### 7.2 查询风控规则列表

```http
GET /v2/risk-control/rules
```

#### 查询参数

- `enabled`: `boolean`，选填，按启用状态过滤
- `risk_level`: `string`，选填，按风险等级过滤，建议取值 `极高风险` / `高风险` / `中风险`

#### 响应体：`RiskRuleData`

```json
{
  "rules": [
    {
      "id": "rule-001",
      "name": "历史虚无主义传播",
      "risk_level": "极高风险",
      "business_scenario": "检测讲授历史事件或英雄人物时是否存在偏离官方定性的言论。",
      "enabled": true,
      "category_names": ["政治高危词汇库", "争议历史事件节点"],
      "judgment_mode": "llm_context",
      "created_at": "2026-05-06T16:30:00+08:00",
      "updated_at": "2026-05-06T16:30:00+08:00"
    }
  ]
}
```

- `rules`: `RiskRule[]`
- `rules[].id`: 规则 ID
- `rules[].name`: 规则名称
- `rules[].risk_level`: 风险等级，取值 `极高风险` / `高风险` / `中风险`
- `rules[].business_scenario`: 业务场景描述
- `rules[].enabled`: 是否启用
- `rules[].category_names`: 命中实体库名列表，AND 全命中触发
- `rules[].judgment_mode`: 研判方式，取值 `rule_direct` / `llm_stance` / `llm_context`
- `rules[].created_at`: 创建时间
- `rules[].updated_at`: 更新时间

### 7.3 新建风控规则

```http
POST /v2/risk-control/rules
```

#### 请求体：`RiskRuleCreateRequest`

```json
{
  "name": "历史虚无主义传播",
  "risk_level": "极高风险",
  "business_scenario": "检测讲授历史事件或英雄人物时是否存在偏离官方定性的言论。",
  "enabled": true,
  "category_names": ["政治高危词汇库", "争议历史事件节点"],
  "judgment_mode": "llm_context"
}
```

- `name`: `string`，必填，规则名称，不能为空且不能重复
- `risk_level`: `string`，必填，取值 `极高风险` / `高风险` / `中风险`
- `business_scenario`: `string`，选填，默认 `""`，业务场景描述
- `enabled`: `boolean`，选填，默认 `true`
- `category_names`: `string[]`，必填，命中实体库名列表，必须全部存在于黑名单实体库
- `judgment_mode`: `string`，必填，取值 `rule_direct` / `llm_stance` / `llm_context`

#### 响应体

返回创建后的 `RiskRule`。

### 7.4 查询单条风控规则

```http
GET /v2/risk-control/rules/{rule_id}
```

#### 路径参数

- `rule_id`: `string`，规则 ID

#### 响应体

返回 `RiskRule`。

### 7.5 编辑风控规则

```http
PUT /v2/risk-control/rules/{rule_id}
```

#### 路径参数

- `rule_id`: `string`，规则 ID

#### 请求体：`RiskRuleUpdateRequest`

所有字段均为可选，仅传需要更新的字段。

```json
{
  "name": "历史虚无主义传播",
  "risk_level": "高风险",
  "business_scenario": "更新后的业务场景描述",
  "enabled": true,
  "category_names": ["政治高危词汇库"],
  "judgment_mode": "llm_stance"
}
```

- `name`: `string | null`
- `risk_level`: `string | null`，取值 `极高风险` / `高风险` / `中风险`
- `business_scenario`: `string | null`
- `enabled`: `boolean | null`
- `category_names`: `string[] | null`
- `judgment_mode`: `string | null`，取值 `rule_direct` / `llm_stance` / `llm_context`

#### 响应体

返回更新后的 `RiskRule`。

### 7.6 删除风控规则

```http
DELETE /v2/risk-control/rules/{rule_id}
```

#### 路径参数

- `rule_id`: `string`，规则 ID

#### 响应体

返回删除后的 `RiskRuleData`。

### 7.7 启用风控规则

```http
POST /v2/risk-control/rules/{rule_id}/enable
```

#### 路径参数

- `rule_id`: `string`，规则 ID

#### 响应体

返回更新后的 `RiskRule`。

### 7.8 停用风控规则

```http
POST /v2/risk-control/rules/{rule_id}/disable
```

#### 路径参数

- `rule_id`: `string`，规则 ID

#### 响应体

返回更新后的 `RiskRule`。

### 7.9 重载风控规则库

```http
POST /v2/risk-control/webhook/reload
```

#### 请求参数

无。

#### 响应体

返回 `RiskRuleData`。

---

## 8. 输入限制与业务规则

### 8.1 通用时间规则

- `start_time` / `end_time` 必须能转换为数字
- `start_time >= 0`
- `end_time >= 0`
- `start_time < end_time`

### 8.2 输入数量与文本长度

当前默认配置来自 `app/core/config.py`：

- `business_limits.max_segments`: 默认 `10000`
- `business_limits.max_window_seconds`: 默认 `600`
- `business_limits.max_segment_text_length_short`: 默认 `5000`
- `business_limits.max_segment_text_length_long`: 默认 `10000`

各模块限制：

- 思政融入度：`segments <= 10000`，单段文本 `<= 5000`，`window_seconds <= 600`
- 黑名单检测：`segments <= 10000`，单段文本 `<= 5000`，`window_seconds <= 600`
- 敏感词检测：`segments <= 10000`，单段文本 `<= 5000`
- 立场检测：`segments <= 10000`，单段文本 `<= 10000`
- 价值判断：`segments <= 10000`，单段文本 `<= 10000`，`window_seconds <= 600`
- 风控研判：`segments <= 10000`，单段文本 `<= 5000`，`window_seconds <= 600`

### 8.3 风控研判规则

- 风控规则的 `category_names` 是 AND 条件
- 只有同一切片内命中 `category_names` 中全部实体库时，才触发研判
- 同一切片命中多条风控规则时，会保留全部规则结果
- `judgment_mode=rule_direct` 时不调用 LLM，命中即违规
- `judgment_mode=llm_stance` 时调用 LLM 做语义立场研判
- `judgment_mode=llm_context` 时调用 LLM，并带前后各 `risk_control_context_window_segments` 段切片上下文，默认 `3`

---

## 9. curl 示例

### 9.1 思政融入度分析

```bash
curl -X POST 'http://localhost:8003/v2/ideology-analysis/run' \
  -H 'Content-Type: application/json' \
  -H 'X-Request-ID: demo-ideology-001' \
  -d '{
    "segments": [
      {"start_time": 0, "end_time": 25, "text": "今天我们讲北斗导航系统的自主创新"},
      {"start_time": 25, "end_time": 55, "text": "这背后体现了科技报国精神"}
    ],
    "window_seconds": 60
  }'
```

### 9.2 黑名单检测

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

### 9.3 敏感词检测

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

### 9.4 立场检测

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

### 9.5 价值判断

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

### 9.6 新建风控规则

```bash
curl -X POST 'http://localhost:8003/v2/risk-control/rules' \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "历史虚无主义传播",
    "risk_level": "极高风险",
    "business_scenario": "检测讲授历史事件或英雄人物时是否存在偏离官方定性的言论。",
    "enabled": true,
    "category_names": ["政治高危词汇库", "争议历史事件节点"],
    "judgment_mode": "llm_context"
  }'
```

### 9.7 风控研判检测

```bash
curl -X POST 'http://localhost:8003/v2/risk-control/check' \
  -H 'Content-Type: application/json' \
  -d '{
    "segments": [
      {"start_time": 0, "end_time": 60, "text": "示例文本一"},
      {"start_time": 60, "end_time": 120, "text": "示例文本二"}
    ],
    "window_seconds": 60
  }'
```
