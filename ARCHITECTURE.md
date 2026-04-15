# 架构与分层约束

本项目采用“业务域模块化 + 轻量分层”的模块化单体结构。

## 目录职责

- `app/modules/<domain>/router.py`: API 入参校验、响应组装、调用 usecase/repository。
- `app/modules/<domain>/usecase.py|analyzer.py|pipeline.py`: 业务编排层，不直接处理 HTTP 协议细节。
- `app/modules/<domain>/repository.py`: 领域数据访问层（词库、黑名单、敏感词）。
- `app/shared/*`: 跨域可复用的纯业务工具（如切片策略），不包含 HTTP 或外部客户端。
- `app/infra/llm/*`: LLM 基础设施层（client、metrics、circuit breaker、executor）。
- `app/core/*`: 全局配置、异常、日志、通用中间件。
- `app/models/schemas.py`: 对外契约模型（请求/响应）。

## 依赖方向（必须遵守）

1. `router` -> `usecase/repository/infra`
2. `usecase` -> `repository/infra`
3. `repository` 不能依赖 `router`
4. `usecase/repository` 可依赖 `shared`
5. `infra` 不依赖业务域 `modules/*`
6. `core` 不依赖业务域 `modules/*`

## 迁移状态

历史兼容层（`app/api/v1/routes/*`、`app/services/*`）已移除。
当前仅保留 `app/modules/*` 与 `app/infra/*` 作为业务与基础设施实现目录。

## 新功能落点规则

1. 新业务接口：先建 `app/modules/<domain>/router.py`
2. 新业务流程：放 `app/modules/<domain>/usecase.py` 或 `pipeline.py`
3. 新存储访问：放 `app/modules/<domain>/repository.py`
4. 新公共 LLM 能力：放 `app/infra/llm/*`
5. 新跨域纯函数：放 `app/shared/*`
