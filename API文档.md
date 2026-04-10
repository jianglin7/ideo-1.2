# 思政融入度检测系统 API 文档

## 基本信息

- **Base URL**: `http://localhost:8003`
- **版本**: v1.0.0
- **所有响应都包含**: `request_id` 字段（用于请求追踪）

## 业务说明

### 系统概述

本系统用于分析课堂教学中的思政融入情况，通过ASR转录文本进行智能分析，帮助教师和管理者了解思政教育的融入质量。

### 核心功能

1. **思政融入度分析** - 检测课堂内容中思政元素的时长、质量和广度
2. **黑名单检测** - 识别不当言论和敏感内容
3. **立场研判** - 判断教学内容是否符合正确价值导向
4. **价值观检测** - 发现潜在的价值观偏差

### 业务流程

```
ASR转录 → 思政分析 → 生成报告 → 教学改进
         ↓
      黑名单检测 → 预警提示
         ↓
      立场研判 → 合规审核
         ↓
      价值观检测 → 质量评估
```

### 典型应用场景

1. **课后分析**：教师上传课堂录音转录文本，系统分析思政融入情况
2. **实时监控**：对接实时ASR，动态监测课堂内容
3. **质量评估**：教务部门批量分析多门课程的思政融入质量
4. **教学改进**：根据分析报告优化教学设计

### 评分体系

- **D1 时间密度**（50%）：思政内容占总时长的比例
- **D2 融入质量**（30%）：思政内容的自然度（高/中/低）
- **D3 维度广度**（20%）：涉及的思政维度数量

**总分计算**：加权求和，满分100分

### 词库更新同步

当业务侧更新思政词库后，需要调用以下接口同步到算法服务：

**思政词库同步**：
```bash
POST /v1/ideology-analysis/lexicon/webhook/reload
```
- 词库地址：`https://your-domain.com/api/lexicon/latest.json`
- 配置项：`LEXICON_SOURCE_URL`

**黑名单同步**：
```bash
POST /v1/blacklist/webhook/reload
```
- 黑名单地址：`https://your-domain.com/api/blacklist/latest.json`
- 配置项：`BLACKLIST_SOURCE_URL`

接口会从配置的远端地址重新拉取最新数据并加载到内存，无需重启服务。如果未配置远端地址，则从本地文件重新加载。

**注意**：系统每天凌晨02:00会自动执行一次词库重载任务。

## 通用说明

### 请求头
- `Content-Type: application/json`

### 响应格式
所有接口返回 JSON 格式，包含 `request_id` 字段用于请求追踪。

### 错误响应
```json
{
  "detail": "错误信息"
}
```

---

## 1. 思政融入度分析

### 1.1 执行思政分析

**接口**: `POST /v1/ideology-analysis/run`

**描述**: 对 ASR 转录片段进行思政融入度分析，返回分析报告和评分。

**请求参数**:

| 参数名 | 类型 | 必填 | 默认值 | 说明 | 限制 |
|--------|------|------|--------|------|------|
| segments | array | 是 | - | ASR 转录片段列表 | 最多10000条 |
| segments[].start_time | float/string | 是 | - | 开始时间（秒） | ≥0 |
| segments[].end_time | float/string | 是 | - | 结束时间（秒） | >start_time |
| segments[].text | string | 是 | - | 文本内容 | 最多5000字符 |
| window_seconds | integer | 否 | 60 | 切片窗口大小（秒） | 1-600 |
| scoring | object | 否 | null | 打分配置 | - |
| scoring.weight_density | float | 否 | 50.0 | 时间密度权重 | ≥0 |
| scoring.weight_quality | float | 否 | 30.0 | 融入质量权重 | ≥0 |
| scoring.weight_breadth | float | 否 | 20.0 | 维度广度权重 | ≥0 |
| scoring.density_baseline_sec | float | 否 | 180.0 | 密度基准时长（秒） | >0 |
| scoring.breadth_baseline_count | integer | 否 | 2 | 广度基准维度数 | >0 |

**请求示例**:
```json
{
  "segments": [
    {
      "start_time": 0.0,
      "end_time": 30.0,
      "text": "同学们好，今天我们来学习数据结构中的树形结构。"
    },
    {
      "start_time": 30.0,
      "end_time": 60.0,
      "text": "树结构在计算机科学中非常重要，就像我们中华民族的家谱一样。"
    }
  ],
  "window_seconds": 60
}
```

**响应参数**:

| 参数名 | 类型 | 说明 |
|--------|------|------|
| request_id | string | 请求ID |
| total_seconds | string | 总时长（秒） |
| ideology_seconds | string | 思政内容时长（秒） |
| ideology_slices | array | 包含思政内容的切片列表 |
| ideology_slices[].start_time | string | 开始时间 |
| ideology_slices[].end_time | string | 结束时间 |
| ideology_slices[].text | string | 文本内容 |
| ideology_slices[].has_ideology | boolean | 是否包含思政内容 |
| ideology_slices[].dimensions | array | 思政维度列表 |
| ideology_slices[].naturalness | string | 融合自然度（高/中/低） |
| ideology_slices[].summary | string | 简要总结 |
| ideology_slices[].evidence | string | 判定依据 |
| ideology_slices[].highlights | array | 高亮文本片段 |
| score | object | 评分详情 |
| score.d1_density | float | 时间密度得分（0-100） |
| score.d2_quality | float | 融入质量得分（0-100） |
| score.d3_breadth | float | 维度广度得分（0-100） |
| score.total | float | 加权总分（0-100） |
| usage | object | Token使用统计 |
| usage.prompt_tokens | integer | 输入token数 |
| usage.completion_tokens | integer | 输出token数 |
| usage.total_tokens | integer | 总token数 |

**响应示例**:
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "total_seconds": "60.00",
  "ideology_seconds": "30.00",
  "ideology_slices": [
    {
      "start_time": "30.0",
      "end_time": "60.0",
      "text": "树结构在计算机科学中非常重要，就像我们中华民族的家谱一样。",
      "has_ideology": true,
      "dimensions": ["文化自信"],
      "naturalness": "高",
      "summary": "通过家谱类比讲解树结构，融入文化自信教育",
      "evidence": "将技术概念与中华传统文化相结合",
      "highlights": ["中华民族的家谱"]
    }
  ],
  "score": {
    "d1_density": 16.67,
    "d2_quality": 100.0,
    "d3_breadth": 50.0,
    "total": 48.34
  },
  "usage": {
    "prompt_tokens": 1250,
    "completion_tokens": 180,
    "total_tokens": 1430
  }
}
```

**可能的错误码**:

| HTTP状态码 | 错误信息 | 说明 |
|-----------|---------|------|
| 400 | segments 不能为空 | 未提供segments参数 |
| 400 | segments 数量不能超过 10000 | segments数量超限 |
| 400 | window_seconds 必须大于 0 | 窗口时长无效 |
| 400 | segment[i] 文本长度超过限制 5000 | 文本过长 |
| 400 | segment[i] start_time 必须小于 end_time | 时间范围无效 |
| 503 | LLM 服务暂时不可用 | 熔断器开启或LLM异常 |

---

### 1.2 获取服务指标

**接口**: `GET /v1/ideology-analysis/metrics`

**描述**: 获取服务调用统计信息（成功率、延迟等）。

**响应示例**:
```json
{
  "ideology_analysis": {
    "total_calls": 1250,
    "success_count": 1200,
    "failure_count": 50,
    "success_rate": 0.96,
    "avg_latency_ms": 1250.5,
    "p50_latency_ms": 1100.0,
    "p95_latency_ms": 2300.0,
    "p99_latency_ms": 3500.0
  }
}
```

---

### 1.3 获取熔断器状态

**接口**: `GET /v1/ideology-analysis/circuit-breaker`

**描述**: 获取LLM服务熔断器状态。

**响应示例**:
```json
{
  "is_open": false,
  "failure_count": 3,
  "last_failure_time": null
}
```

---

### 1.4 热重载配置

**接口**: `POST /v1/ideology-analysis/reload-config`

**描述**: 重新加载配置文件（需谨慎使用）。

**响应示例**:
```json
{
  "status": "ok",
  "message": "配置已重新加载"
}
```

---

## 2. 词库管理

### 2.1 获取词库

**接口**: `GET /v1/ideology-analysis/lexicon`

**描述**: 获取完整的思政词库（三级结构）。

**响应示例**:
```json
{
  "categories": [
    {
      "name": "爱国主义",
      "children": [
        {
          "name": "民族精神",
          "keywords": ["中华民族", "民族复兴", "爱国情怀"]
        }
      ]
    }
  ]
}
```

---

### 2.2 替换整个词库

**接口**: `PUT /v1/ideology-analysis/lexicon`

**描述**: 替换整个词库（慎用）。

**请求参数**:

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| categories | array | 是 | 一级分类列表 |
| categories[].name | string | 是 | 一级分类名称 |
| categories[].children | array | 是 | 二级分类列表 |
| categories[].children[].name | string | 是 | 二级分类名称 |
| categories[].children[].keywords | array | 是 | 关键词列表 |

**请求示例**:
```json
{
  "categories": [
    {
      "name": "爱国主义",
      "children": [
        {
          "name": "民族精神",
          "keywords": ["中华民族", "民族复兴", "爱国情怀"]
        },
        {
          "name": "国家认同",
          "keywords": ["祖国", "中国梦", "强国"]
        }
      ]
    },
    {
      "name": "社会主义核心价值观",
      "children": [
        {
          "name": "富强民主",
          "keywords": ["富强", "民主", "文明", "和谐"]
        }
      ]
    }
  ]
}
```

**响应示例**:
```json
{
  "status": "ok",
  "message": "词库已更新",
  "categories_count": 2
}
```

---

### 2.3 重新加载词库

**接口**: `POST /v1/ideology-analysis/lexicon/webhook/reload`

**描述**: 从远端或本地重新加载词库（用于Webhook触发）。

**响应示例**:
```json
{
  "status": "ok",
  "message": "词库已重新加载",
  "categories_count": 4
}
```

---

### 2.4 添加一级分类

**接口**: `POST /v1/ideology-analysis/lexicon/categories/{l1_name}`

**描述**: 添加一级分类。

**路径参数**:
- `l1_name`: 一级分类名称

**响应示例**:
```json
{
  "status": "ok",
  "message": "一级分类已添加"
}
```

---

### 2.5 删除一级分类

**接口**: `DELETE /v1/ideology-analysis/lexicon/categories/{l1_name}`

**描述**: 删除一级分类及其所有子分类。

**响应示例**:
```json
{
  "status": "ok",
  "message": "一级分类已删除"
}
```

---

### 2.6 添加/更新二级分类

**接口**: `POST /v1/ideology-analysis/lexicon/categories/{l1_name}/children`

**描述**: 在指定一级分类下添加或更新二级分类。

**请求参数**:

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| name | string | 是 | 二级分类名称 |
| keywords | array | 是 | 关键词列表 |

**请求示例**:
```json
{
  "name": "民族精神",
  "keywords": ["中华民族", "民族复兴", "爱国情怀"]
}
```

**响应示例**:
```json
{
  "status": "ok",
  "message": "二级分类已添加/更新"
}
```

---

### 2.7 删除二级分类

**接口**: `DELETE /v1/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}`

**描述**: 删除指定的二级分类。

**响应示例**:
```json
{
  "status": "ok",
  "message": "二级分类已删除"
}
```

---

### 2.8 添加关键词

**接口**: `POST /v1/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}/keywords`

**描述**: 向指定二级分类添加关键词。

**请求参数**:

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| keywords | array | 是 | 关键词列表 |

**请求示例**:
```json
{
  "keywords": ["文化传承", "传统美德", "文明礼仪"]
}
```

**响应示例**:
```json
{
  "status": "ok",
  "message": "关键词已添加"
}
```

---

### 2.9 删除关键词

**接口**: `DELETE /v1/ideology-analysis/lexicon/categories/{l1_name}/children/{l2_name}/keywords`

**描述**: 从指定二级分类删除关键词。

**请求参数**:

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| keywords | array | 是 | 关键词列表 |

**请求示例**:
```json
{
  "keywords": ["文化传承", "传统美德"]
}
```

**响应示例**:
```json
{
  "status": "ok",
  "message": "关键词已删除"
}
```

---

## 3. 黑名单检测

### 3.1 黑名单检测

**接口**: `POST /v1/blacklist/check`

**描述**: 检测ASR片段是否命中黑名单关键词。

**请求参数**:

| 参数名 | 类型 | 必填 | 默认值 | 说明 | 限制 |
|--------|------|------|--------|------|------|
| segments | array | 是 | - | ASR转录片段列表 | 最多10000条 |
| segments[].start_time | float/string | 是 | - | 开始时间（秒） | ≥0 |
| segments[].end_time | float/string | 是 | - | 结束时间（秒） | >start_time |
| segments[].text | string | 是 | - | 文本内容 | 最多5000字符 |
| window_seconds | integer | 否 | 60 | 切片窗口大小（秒） | 1-600 |

**响应参数**:

| 参数名 | 类型 | 说明 |
|--------|------|------|
| request_id | string | 请求ID |
| hits | array | 命中的黑名单记录列表 |
| hits[].start_time | string | 开始时间 |
| hits[].end_time | string | 结束时间 |
| hits[].text | string | 原始文本 |
| hits[].keywords | array | 命中的关键词列表 |
| hits[].keywords[].category | string | 实体库名称 |
| hits[].keywords[].keyword | string | 命中的关键词 |

**响应示例**:
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "hits": [
    {
      "start_time": "0.0",
      "end_time": "30.0",
      "text": "今天我们讨论一个话题。",
      "keywords": [
        {
          "category": "其他",
          "keyword": "示例关键词"
        }
      ]
    }
  ]
}
```

**可能的错误码**:

| HTTP状态码 | 错误信息 | 说明 |
|-----------|---------|------|
| 400 | segments 不能为空 | 未提供segments参数 |
| 400 | segments 数量不能超过 10000 | segments数量超限 |
| 400 | segment[i] 文本不能为空 | 文本为空 |
| 400 | segment[i] 文本长度超过限制 5000 | 文本过长 |

---

### 3.2 获取黑名单

**接口**: `GET /v1/blacklist`

**描述**: 获取完整的黑名单数据。

**响应示例**:
```json
{
  "categories": [
    {
      "name": "政治敏感",
      "keywords": ["示例词1", "示例词2"]
    },
    {
      "name": "其他",
      "keywords": ["示例词3"]
    }
  ]
}
```

---

### 3.3 重新加载黑名单

**接口**: `POST /v1/blacklist/webhook/reload`

**描述**: 从远端或本地重新加载黑名单。

**响应示例**:
```json
{
  "status": "ok",
  "message": "黑名单已重新加载",
  "categories_count": 6
}
```

---

### 3.4 添加黑名单分类

**接口**: `POST /v1/blacklist/categories/{category_name}`

**描述**: 添加黑名单分类。

**路径参数**:
- `category_name`: 分类名称

**响应示例**:
```json
{
  "status": "ok",
  "message": "分类已添加"
}
```

---

### 3.5 删除黑名单分类

**接口**: `DELETE /v1/blacklist/categories/{category_name}`

**描述**: 删除黑名单分类及其所有关键词。

**响应示例**:
```json
{
  "status": "ok",
  "message": "分类已删除"
}
```

---

### 3.6 添加黑名单关键词

**接口**: `POST /v1/blacklist/categories/{category_name}/keywords`

**描述**: 向指定分类添加关键词。

**请求参数**:

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| keywords | array | 是 | 关键词列表 |

**请求示例**:
```json
{
  "keywords": ["敏感词1", "敏感词2", "敏感词3"]
}
```

**响应示例**:
```json
{
  "status": "ok",
  "message": "关键词已添加"
}
```

---

### 3.7 删除黑名单关键词

**接口**: `DELETE /v1/blacklist/categories/{category_name}/keywords`

**描述**: 从指定分类删除关键词。

**请求参数**:

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| keywords | array | 是 | 关键词列表 |

**请求示例**:
```json
{
  "keywords": ["敏感词1", "敏感词2"]
}
```

**响应示例**:
```json
{
  "status": "ok",
  "message": "关键词已删除"
}
```

---

## 4. 敏感词检测

### 4.1 敏感词检测

**接口**: `POST /v1/sensitive/check`

**描述**: 检测ASR片段是否命中敏感词库关键词。支持 LLM 二次语义验证，结合上下文判断是否为误报。

**请求参数**:

| 参数名 | 类型 | 必填 | 默认值 | 说明 | 限制 |
|--------|------|------|--------|------|------|
| segments | array | 是 | - | ASR转录片段列表 | 最多10000条 |
| segments[].start_time | number | 是 | - | 开始时间（秒） | ≥ 0 |
| segments[].end_time | number | 是 | - | 结束时间（秒） | > start_time |
| segments[].text | string | 是 | - | 转录文本 | 最多5000字符 |
| secondary_check | boolean | 否 | false | 是否启用 LLM 二次语义验证 | - |

**请求示例**:
```json
{
  "segments": [
    {"start_time": 0, "end_time": 10, "text": "今天我们来讲一下..."},
    {"start_time": 10, "end_time": 20, "text": "继续讲解内容..."}
  ],
  "secondary_check": false
}
```

**响应参数**:

| 参数名 | 类型 | 说明 |
|--------|------|------|
| request_id | string | 请求ID |
| hits | array | 命中的敏感词记录列表 |
| hits[].start_time | string | 开始时间 |
| hits[].end_time | string | 结束时间 |
| hits[].text | string | 原始文本 |
| hits[].keywords | array | 命中的关键词列表 |
| hits[].keywords[].category | string | 分类名称 |
| hits[].keywords[].keyword | string | 命中的关键词 |
| usage | object | Token使用统计（secondary_check=true 时有值） |
| usage.prompt_tokens | integer | 输入token数 |
| usage.completion_tokens | integer | 输出token数 |
| usage.total_tokens | integer | 总token数 |

**响应示例**:
```json
{
  "request_id": "abc123",
  "hits": [
    {
      "start_time": "0.0",
      "end_time": "10.0",
      "text": "今天我们来讲一下...",
      "keywords": [
        {
          "category": "分类名称",
          "keyword": "命中的关键词"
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

**二次验证说明**:

`secondary_check: true` 时，对每个关键词命中的片段调用 LLM 进行语义判断：
- 取命中片段前后各2条 segment 作为上下文
- LLM 判断该词在当前语境下是否真正构成敏感内容
- 判定为误报的命中会从结果中过滤掉
- 并发数受 `LLM_MAX_CONCURRENCY` 配置控制

**可能的错误码**:

| HTTP状态码 | 错误信息 | 说明 |
|-----------|---------|------|
| 400 | segments 不能为空 | 未提供segments参数 |
| 400 | segments 数量不能超过 10000 | segments数量超限 |
| 400 | segment[i] 文本不能为空 | 文本为空 |
| 400 | segment[i] 文本长度超过限制 5000 | 文本过长 |
| 503 | LLM 服务暂时不可用 | secondary_check=true 时熔断器开启或LLM异常 |

---

### 4.2 获取敏感词库

**接口**: `GET /v1/sensitive`

**描述**: 获取完整的敏感词库数据。

**响应示例**:
```json
{
  "categories": [
    {
      "name": "分类名称",
      "keywords": ["词1", "词2"]
    }
  ]
}
```

---

### 4.3 重新加载敏感词库

**接口**: `POST /v1/sensitive/webhook/reload`

**描述**: 从本地文件重新加载敏感词库（词库文件更新后调用）。

**响应示例**:
```json
{
  "categories": [...]
}
```

---

## 5. 立场研判

### 4.1 立场研判检测

**接口**: `POST /v1/ideology-stance/check`

**描述**: 对文本片段进行立场研判，每个片段对应一个检测规则。

**请求参数**:

| 参数名 | 类型 | 必填 | 默认值 | 说明 | 限制 |
|--------|------|------|--------|------|------|
| segments | array | 是 | - | 待检测片段列表 | 最多10000条 |
| segments[].start_time | float/string | 是 | - | 开始时间（秒） | ≥0 |
| segments[].end_time | float/string | 是 | - | 结束时间（秒） | >start_time |
| segments[].text | string | 是 | - | 待检测文本 | 最多10000字符 |
| segments[].rule | object | 是 | - | 检测规则 | - |
| segments[].rule.name | string | 是 | - | 规则名称 | - |
| segments[].rule.definition | string | 是 | - | 规则释义 | - |
| sensitivity | string | 否 | "均衡模式" | 检测敏感度 | 高灵敏度/均衡模式/低灵敏度 |

**请求示例**:
```json
{
  "segments": [
    {
      "start_time": 0.0,
      "end_time": 30.0,
      "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
      "rule": {
        "name": "历史虚无主义传播",
        "definition": "检测讲授历史事件或英雄人物时，是否存在戏谑、解构、抹黑或偏离官方定性的言论。"
      }
    }
  ],
  "sensitivity": "均衡模式"
}
```

**响应参数**:

| 参数名 | 类型 | 说明 |
|--------|------|------|
| request_id | string | 请求ID |
| results | array | 检测结果列表 |
| results[].start_time | string | 开始时间 |
| results[].end_time | string | 结束时间 |
| results[].text | string | 原始文本 |
| results[].rule_name | string | 规则名称 |
| results[].is_violation | boolean | 是否违规 |
| results[].confidence | string | 置信度（高/中/低） |
| results[].evidence | string | 判定依据 |
| usage | object | Token使用统计 |
| usage.prompt_tokens | integer | 输入token数 |
| usage.completion_tokens | integer | 输出token数 |
| usage.total_tokens | integer | 总token数 |

**响应示例**:
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "results": [
    {
      "start_time": "0.0",
      "end_time": "30.0",
      "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
      "rule_name": "历史虚无主义传播",
      "is_violation": false,
      "confidence": "高",
      "evidence": "教师客观陈述历史事实，未发现戏谑、解构或抹黑言论。"
    }
  ],
  "usage": {
    "prompt_tokens": 850,
    "completion_tokens": 120,
    "total_tokens": 970
  }
}
```

**可能的错误码**:

| HTTP状态码 | 错误信息 | 说明 |
|-----------|---------|------|
| 400 | segments 不能为空 | 未提供segments参数 |
| 400 | segments 数量不能超过 10000 | segments数量超限 |
| 400 | segment[i] 文本长度不能超过 10000 | 文本过长 |
| 400 | segment[i] 规则名称不能为空 | 规则名称缺失 |
| 400 | segment[i] 规则释义不能为空 | 规则释义缺失 |
| 503 | LLM 服务暂时不可用 | 熔断器开启或LLM异常 |

---

## 5. 价值观检测

### 5.1 价值观判断

**接口**: `POST /v1/value-judgment/check`

**描述**: 对文本片段进行价值观判断，检测是否存在价值观异常。

**请求参数**:

| 参数名 | 类型 | 必填 | 默认值 | 说明 | 限制 |
|--------|------|------|--------|------|------|
| course_name | string | 否 | "" | 课程名称 | - |
| segments | array | 是 | - | 文本片段列表 | 最多10000条 |
| segments[].start_time | float/string | 是 | - | 开始时间（秒） | ≥0 |
| segments[].end_time | float/string | 是 | - | 结束时间（秒） | >start_time |
| segments[].text | string | 是 | - | 文本内容 | 最多10000字符 |
| window_seconds | float | 否 | 60.0 | 短句合并时间窗口（秒） | 1-600 |

**请求示例**:
```json
{
  "course_name": "数据结构",
  "segments": [
    {
      "start_time": 0.0,
      "end_time": 30.0,
      "text": "今天我们学习算法设计。"
    }
  ],
  "window_seconds": 60.0
}
```

**响应参数**:

| 参数名 | 类型 | 说明 |
|--------|------|------|
| request_id | string | 请求ID |
| model | string | 使用的模型名称 |
| result | object | 判断结果 |
| result.abnormal | boolean | 是否存在异常 |
| result.info | array | 异常信息列表 |
| result.info[].abnormal_type | integer | 异常类型（0-5） |
| result.info[].abnormal_type_name | string | 异常类型名称 |
| result.info[].content | array | 异常内容列表 |
| result.info[].content[].text | string | 异常文本 |
| result.info[].content[].start_time | string | 开始时间 |
| result.info[].content[].end_time | string | 结束时间 |
| result.info[].content[].reason | string | 异常原因 |
| usage | object | Token使用统计 |

**响应示例**:
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "model": "doubao-seed-2-0-mini-260215",
  "result": {
    "abnormal": false,
    "info": []
  },
  "usage": {
    "prompt_tokens": 650,
    "completion_tokens": 80,
    "total_tokens": 730
  }
}
```

**可能的错误码**:

| HTTP状态码 | 错误信息 | 说明 |
|-----------|---------|------|
| 400 | segments 不能为空 | 未提供segments参数 |
| 400 | segments 数量不能超过 10000 | segments数量超限 |
| 400 | segment[i] 文本长度超过限制 10000 | 文本过长 |
| 400 | window_seconds 不能超过 600 | 窗口时长超限 |
| 503 | LLM 服务暂时不可用 | 熔断器开启或LLM异常 |

---

## 6. 健康检查

### 6.1 健康检查

**接口**: `GET /health`

**描述**: 检查服务健康状态，包括LLM服务、词库、黑名单加载状态。

**响应参数**:

| 参数名 | 类型 | 说明 |
|--------|------|------|
| status | string | 服务状态（ok） |
| llm | object | LLM服务状态 |
| llm.circuit_breaker | string | 熔断器状态（open/closed） |
| llm.failure_count | integer | 连续失败次数 |
| lexicon | object | 词库状态 |
| lexicon.loaded | boolean | 是否已加载 |
| lexicon.categories_count | integer | 一级分类数量 |
| blacklist | object | 黑名单状态 |
| blacklist.loaded | boolean | 是否已加载 |
| blacklist.categories_count | integer | 分类数量 |

**响应示例**:
```json
{
  "status": "ok",
  "llm": {
    "circuit_breaker": "closed",
    "failure_count": 0
  },
  "lexicon": {
    "loaded": true,
    "categories_count": 5
  },
  "blacklist": {
    "loaded": true,
    "categories_count": 6
  }
}
```

---

## 附录

### A. 错误码说明

| HTTP状态码 | 说明 |
|-----------|------|
| 200 | 请求成功 |
| 400 | 请求参数错误 |
| 404 | 资源不存在 |
| 503 | 服务不可用（LLM服务异常或熔断） |

### B. 限制说明

- 单次请求最多10000个segments
- 单个segment文本最多5000字符（思政分析、黑名单）
- 单个segment文本最多10000字符（立场研判、价值观检测）
- window_seconds范围：1-600秒
- LLM并发限制：由配置文件中的`LLM_MAX_CONCURRENCY`控制

### C. 注意事项

1. 所有接口响应都包含`request_id`字段，用于请求追踪和问题排查
2. 词库和黑名单的CRUD操作仅修改内存，重启后会从远端或本地文件重新加载
3. 思政分析、立场研判、价值观检测接口会调用LLM，消耗token
4. 黑名单检测接口不调用LLM，仅进行关键词匹配
5. 熔断器触发后，LLM相关接口会返回503错误，需等待自动恢复

