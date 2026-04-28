# 架构与分层约束

本项目采用“业务域模块化 + 轻量分层”的模块化单体结构。

## 目录职责

- `app/main.py`
  - FastAPI 应用入口、挂载版本路由、生命周期管理（scheduler 与资源清理）。
- `app/api/v1/router.py`
  - API 版本聚合层：统一挂载 `/v1` 前缀并组合各业务模块路由。
- `app/modules/<domain>/router.py`
  - 业务 HTTP 接口层：维护业务前缀（不带 `/v1`）、入参接收、超时包裹、调用 usecase/repository。
- `app/modules/<domain>/usecase.py | analyzer.py | pipeline.py`
  - 业务编排层：规则校验、流程调度、结果组装。
- `app/modules/<domain>/repository.py`
  - 领域数据访问层：词库/黑名单/敏感词等数据加载、刷新、持久化。
- `app/shared/*`
  - 跨域复用的纯业务函数（如切片、文本处理），不依赖 HTTP。
- `app/infra/llm/*`
  - LLM 基础设施：client / metrics / circuit_breaker / executor。
- `app/core/*`
  - 全局配置、异常定义、日志与中间件等通用能力。
- `app/models/domain/*` + `app/models/schemas.py`
  - 对外契约模型；`schemas.py` 为统一导出入口。
- `app/prompts/*.md`
  - 运行时提示词（按请求读取，支持热更新）。
- `docker/*`
  - Docker 相关资产（`Dockerfile`、`docker-compose.yml`、部署文档）。
- `config.json`
  - 非环境类、低频变更业务参数（按 `business_limits` / `timeouts` / `circuit_breaker` 分组）。

## 依赖方向（必须遵守）

1. `router` -> `usecase/repository/infra/core`
2. `usecase/analyzer/pipeline` -> `repository/infra/shared/core/models`
3. `repository` -> `shared/core/models`（不能依赖 `router`）
4. `shared` -> `core/models`（不依赖 `router`、不直接依赖业务域）
5. `infra` 不依赖业务域 `app/modules/*`
6. `core` 不依赖业务域 `app/modules/*`

## 当前迁移状态

- 旧实现目录 `app/services/*`、`app/api/v1/routes/*` 已退场。
- 当前在 `app/api/v1/*`（版本聚合）、`app/modules/*`（业务域）与 `app/infra/*`（基础设施）继续演进。

## 新功能落点规则

1. 新 API 版本聚合（如 `v2`）：`app/api/<version>/router.py`
2. 新业务接口：`app/modules/<domain>/router.py`
3. 新业务流程：`app/modules/<domain>/usecase.py` 或 `pipeline.py`
4. 新领域数据访问：`app/modules/<domain>/repository.py`
5. 新 LLM 通用能力：`app/infra/llm/*`
6. 新跨域工具函数：`app/shared/*`
7. 新请求/响应契约：`app/models/domain/*` 并由 `app/models/schemas.py` 导出

## 运行时约束与约定

- Prompt 文件按请求读取，修改后无需重启服务。
- 配置以 `app/core/config.py` 为统一入口，支持 `POST /v1/ideology-analysis/reload-config` 热重载。
- 配置来源优先级：环境变量 > `.env` > `config.json` > 代码默认值。
- 约定：环境相关参数放 `.env`，不常变化业务参数放 `config.json`。
- 词库与黑名单 CRUD 会持久化回本地 `app/data/*.json`；敏感词当前无 CRUD API。
- 限流逻辑在代码中预留但默认未启用（注释状态）。
