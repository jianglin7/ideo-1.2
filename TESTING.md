# 测试文档

## 测试结构

本项目采用 pytest 测试框架，测试文件组织如下：

```
tests/
├── __init__.py
├── conftest.py                          # 共享 fixtures 和配置
├── test_slicer.py                       # slicer 模块单元测试
├── test_scorer.py                       # scorer 模块单元测试
├── test_metrics_and_circuit_breaker.py  # metrics 和 circuit_breaker 单元测试
├── test_lexicon_filter.py               # lexicon_filter 单元测试
├── test_filters.py                      # blacklist_filter 和 sensitive_filter 单元测试
├── test_analyzer.py                     # analyzer 模块单元测试
├── test_llm_client.py                   # llm_client 模块单元测试
├── test_schemas.py                      # Pydantic 模型测试
├── test_api_analysis.py                 # 思政分析 API 集成测试
└── test_api_other.py                    # 其他 API 集成测试
```

## 测试覆盖范围

### 1. 单元测试（Unit Tests）

#### app/services/slicer.py
- ✅ 空输入处理
- ✅ 短片段合并逻辑
- ✅ 长片段独立输出
- ✅ 窗口边界情况
- ✅ 时间格式验证
- ✅ 异常输入处理

#### app/services/scorer.py
- ✅ 时间合并算法（_merged_seconds）
- ✅ D1 密度计算（上限 100）
- ✅ D2 质量计算（高/中/低映射）
- ✅ D3 广度计算（维度去重）
- ✅ 加权总分计算
- ✅ 空输入处理

#### app/services/metrics.py
- ✅ LLM 调用统计
- ✅ 服务调用统计
- ✅ 延迟记录上限
- ✅ 成功率计算
- ✅ 错误类型统计

#### app/services/circuit_breaker.py
- ✅ 初始状态（closed）
- ✅ 失败阈值触发熔断
- ✅ 成功后重置
- ✅ 超时后半开状态
- ✅ 状态查询

#### app/services/lexicon_filter.py
- ✅ 关键词匹配（filter_slice）
- ✅ 多关键词命中
- ✅ CRUD 操作（add/delete category, upsert level2, add/delete keywords）
- ✅ 关键词去重
- ✅ 不存在分类异常处理

#### app/services/blacklist_filter.py
- ✅ 黑名单关键词检测
- ✅ 同一关键词去重
- ✅ CRUD 操作
- ✅ 不存在分类异常处理

#### app/services/sensitive_filter.py
- ✅ 敏感词检测
- ✅ 关键词去重
- ✅ 关键词掩码（_mask_keywords）

#### app/services/analyzer.py
- ✅ 未命中关键词跳过 LLM
- ✅ 命中关键词调用 LLM
- ✅ LLM 失败降级处理
- ✅ LLM 返回格式验证
- ✅ naturalness 字段验证
- ✅ 批量处理

#### app/services/llm_client.py
- ✅ 参数验证（空消息/提示词）
- ✅ 熔断器检查
- ✅ 成功调用
- ✅ JSON 提取（markdown 代码块）
- ✅ context 参数拼接
- ✅ usage 跟踪

#### app/models/schemas.py
- ✅ ASRSegment 时间类型（float/string）
- ✅ ASRInput 默认窗口
- ✅ ScoringConfig 默认值和验证
- ✅ SliceAnalysis naturalness 字面量
- ✅ 关键词自动转换（int → str）
- ✅ 各请求模型默认值

### 2. 集成测试（Integration Tests）

#### POST /v1/ideology-analysis/run
- ✅ 空 segments 拒绝
- ✅ segments 数量限制（10000）
- ✅ 单个 segment 文本长度限制（5000）
- ✅ 空文本拒绝
- ✅ 负数时间拒绝
- ✅ start_time >= end_time 拒绝
- ✅ window_seconds 上限（600）
- ✅ 成功调用返回完整报告
- ✅ 熔断器开启时拒绝

#### GET /v1/ideology-analysis/metrics
- ✅ 返回 LLM 和服务统计

#### GET /v1/ideology-analysis/circuit-breaker
- ✅ 返回熔断器状态

#### 词库 CRUD
- ✅ GET /v1/ideology-analysis/lexicon
- ✅ PUT /v1/ideology-analysis/lexicon

#### POST /v1/blacklist/check
- ✅ 空 segments 拒绝
- ✅ 成功检测
- ✅ 命中黑名单返回

#### POST /v1/sensitive/check
- ✅ 空 segments 拒绝
- ✅ 空文本拒绝
- ✅ 文本长度限制（5000）
- ✅ 成功检测
- ✅ 命中敏感词返回

#### POST /v1/ideology-stance/check
- ✅ 空 segments 拒绝
- ✅ 空文本拒绝
- ✅ 空规则名称拒绝
- ✅ 负数时间拒绝
- ✅ start_time >= end_time 拒绝
- ✅ 成功调用

#### POST /v1/value-judgment/check
- ✅ 空 segments 拒绝
- ✅ 空文本拒绝
- ✅ 负数时间拒绝
- ✅ start_time >= end_time 拒绝
- ✅ window_seconds 上限（600）
- ✅ 成功调用

## 运行测试

### 快速运行

```bash
# 运行所有测试
./run_tests.sh

# 或手动运行
pytest tests/ -v
```

### 运行特定测试

```bash
# 运行单个测试文件
pytest tests/test_slicer.py -v

# 运行特定测试函数
pytest tests/test_slicer.py::test_empty_segments -v

# 运行标记的测试
pytest tests/ -m unit -v
pytest tests/ -m integration -v
```

### 生成覆盖率报告

```bash
# 终端输出
pytest tests/ --cov=app --cov-report=term-missing

# HTML 报告
pytest tests/ --cov=app --cov-report=html
# 打开 htmlcov/index.html 查看

# XML 报告（CI/CD）
pytest tests/ --cov=app --cov-report=xml
```

### 调试模式

```bash
# 显示详细输出
pytest tests/ -vv

# 显示 print 输出
pytest tests/ -s

# 失败时进入 pdb
pytest tests/ --pdb

# 只运行上次失败的测试
pytest tests/ --lf
```

## 测试依赖

测试依赖已定义在 `requirements-test.txt`：

```
pytest>=7.0.0
pytest-asyncio>=0.21.0
pytest-cov>=4.0.0
pytest-mock>=3.10.0
httpx>=0.27.0
```

安装：

```bash
pip install -r requirements-test.txt
```

## Mock 策略

### 外部依赖 Mock

- **LLM API 调用**：使用 `AsyncMock` mock `llm_client.call_llm`
- **HTTP 客户端**：mock `httpx.AsyncClient`
- **数据加载**：mock `_load_seed` 函数
- **全局状态**：使用 `patch.object` mock `_store` 变量

### Fixtures

共享 fixtures 定义在 `conftest.py`：

- `basic_segments`: 基础 ASR 片段
- `basic_slices`: 基础切片
- `ideology_slice_analysis`: 包含思政的分析结果
- `non_ideology_slice_analysis`: 不包含思政的分析结果
- `default_scoring_config`: 默认评分配置
- `sample_lexicon`: 示例词库
- `sample_blacklist`: 示例黑名单
- `sample_sensitive`: 示例敏感词库
- `client`: FastAPI TestClient（已 mock 外部依赖）

## 测试最佳实践

### 1. 测试命名

- 测试文件：`test_<module>.py`
- 测试函数：`test_<scenario>_<expected_result>`
- 示例：`test_empty_segments_returns_empty_list`

### 2. 测试结构（AAA 模式）

```python
def test_example():
    # Arrange - 准备测试数据
    segments = [...]
    
    # Act - 执行被测试代码
    result = slice_segments(segments)
    
    # Assert - 验证结果
    assert len(result) == 2
```

### 3. 异步测试

```python
@pytest.mark.asyncio
async def test_async_function():
    result = await some_async_function()
    assert result is not None
```

### 4. 参数化测试

```python
@pytest.mark.parametrize("input,expected", [
    (0, 0),
    (1, 1),
    (2, 4),
])
def test_square(input, expected):
    assert input ** 2 == expected
```

## 持续集成

### GitHub Actions 示例

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.10'
      - run: pip install -r requirements.txt -r requirements-test.txt
      - run: pytest tests/ --cov=app --cov-report=xml
      - uses: codecov/codecov-action@v3
```

## 已知限制和改进建议

### 当前限制

1. **LLM 调用未完全隔离**：部分测试依赖 mock，未使用真实 LLM
2. **数据库测试缺失**：项目未使用数据库，无需数据库测试
3. **性能测试缺失**：未包含负载测试和性能基准测试
4. **端到端测试有限**：未测试完整的用户场景流程

### 改进建议

#### 1. 增加性能测试

使用 `pytest-benchmark` 或 `locust` 进行性能测试：

```python
def test_slicer_performance(benchmark):
    segments = [seg(i, i+1) for i in range(1000)]
    result = benchmark(slice_segments, segments)
    assert len(result) > 0
```

#### 2. 增加端到端测试

测试完整的用户场景：

```python
def test_full_analysis_workflow(client):
    # 1. 上传 ASR 数据
    # 2. 执行思政分析
    # 3. 检查黑名单
    # 4. 检查敏感词
    # 5. 验证所有结果一致性
    pass
```

#### 3. 增加契约测试

使用 `pact` 测试 API 契约：

```python
def test_api_contract():
    # 验证 API 响应格式符合 OpenAPI 规范
    pass
```

#### 4. 增加安全测试

测试常见安全漏洞：

```python
def test_sql_injection_protection(client):
    resp = client.post("/v1/ideology-analysis/run", json={
        "segments": [{"text": "'; DROP TABLE users; --"}]
    })
    assert resp.status_code != 500
```

#### 5. 增加并发测试

测试并发场景下的线程安全：

```python
import concurrent.futures

def test_concurrent_lexicon_updates():
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(lexicon_filter.add_category, f"cat{i}") 
                   for i in range(100)]
        results = [f.result() for f in futures]
    # 验证无数据竞争
```

## 代码质量检查

### 静态分析

```bash
# 类型检查
mypy app/

# 代码风格
ruff check app/
black --check app/

# 安全检查
bandit -r app/
```

### 复杂度分析

```bash
# 圈复杂度
radon cc app/ -a

# 可维护性指数
radon mi app/
```

## 测试覆盖率目标

- **整体覆盖率**：≥ 80%
- **核心业务逻辑**：≥ 90%
- **API 端点**：100%
- **异常处理**：≥ 80%

## 常见问题

### Q: 测试运行很慢怎么办？

A: 使用 pytest-xdist 并行运行：

```bash
pip install pytest-xdist
pytest tests/ -n auto
```

### Q: 如何跳过某些测试？

A: 使用 `@pytest.mark.skip` 或 `@pytest.mark.skipif`：

```python
@pytest.mark.skip(reason="暂时跳过")
def test_something():
    pass
```

### Q: 如何测试异常情况？

A: 使用 `pytest.raises`：

```python
def test_invalid_input():
    with pytest.raises(BadRequestException):
        slice_segments([invalid_segment])
```

### Q: 如何查看测试覆盖率？

A: 运行 `./run_tests.sh` 或：

```bash
pytest tests/ --cov=app --cov-report=html
open htmlcov/index.html
```
