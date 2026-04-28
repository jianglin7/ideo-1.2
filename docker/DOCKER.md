# Docker 部署指南

## 命名规则（版本 + 时间）

建议先设置：

```bash
export APP_VERSION=v1.0.0
export BUILD_TIME=$(date +%Y%m%d%H%M%S)
export IMAGE_TAG=${APP_VERSION}-${BUILD_TIME}
export IMAGE_NAME=ideology-analysis:${IMAGE_TAG}
export CONTAINER_NAME=ideology-api-${IMAGE_TAG}
```

## 构建镜像

```bash
docker build -f docker/Dockerfile -t ${IMAGE_NAME} .
```

## 运行容器

### 基本运行

```bash
docker run -d \
  --name ${CONTAINER_NAME} \
  -p 8003:8003 \
  -v $(pwd)/.env:/app/.env \
  -v $(pwd)/config.json:/app/config.json \
  -v $(pwd)/logs:/app/logs \
  ${IMAGE_NAME}
```

### 使用环境变量

```bash
docker run -d \
  --name ${CONTAINER_NAME} \
  -p 8003:8003 \
  -e LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3 \
  -e LLM_API_KEY=your-api-key \
  -e LLM_MODEL=doubao-seed-2-0-mini-260215 \
  -e LLM_MAX_CONCURRENCY=300 \
  -v $(pwd)/config.json:/app/config.json \
  -v $(pwd)/logs:/app/logs \
  ${IMAGE_NAME}
```

## 常用命令

```bash
# 查看日志
docker logs -f ${CONTAINER_NAME}

# 停止容器
docker stop ${CONTAINER_NAME}

# 启动容器
docker start ${CONTAINER_NAME}

# 删除容器
docker rm -f ${CONTAINER_NAME}

# 进入容器
docker exec -it ${CONTAINER_NAME} bash
```

## 使用 Docker Compose（推荐）

`docker/docker-compose.yml` 已配置：

- image: `ideology-analysis:${APP_VERSION}-${BUILD_TIME}`
- container_name: `ideology-api-${APP_VERSION}-${BUILD_TIME}`

### 启动服务

```bash
# 方式1：当前 shell 临时传参
APP_VERSION=v1.0.0 BUILD_TIME=$(date +%Y%m%d%H%M%S) \
  docker compose -f docker/docker-compose.yml up -d --build

# 方式2：写入 .env 后启动
docker compose -f docker/docker-compose.yml up -d --build

# 查看日志
docker compose -f docker/docker-compose.yml logs -f

# 停止服务
docker compose -f docker/docker-compose.yml down
```

### 配置说明

docker compose 会自动读取项目根目录 `.env` 文件中的变量，包括：

- `APP_VERSION`
- `BUILD_TIME`
- `LLM_BASE_URL`
- `LLM_API_KEY`
- `LLM_MODEL`
- `LLM_MAX_CONCURRENCY`

低频业务参数（输入上限、接口超时、熔断阈值）来自 `config.json`，compose 已挂载：

- `../config.json:/app/config.json`

### 常用命令

```bash
# 重启服务
docker compose -f docker/docker-compose.yml restart

# 查看服务状态
docker compose -f docker/docker-compose.yml ps

# 查看实时日志
docker compose -f docker/docker-compose.yml logs -f ideology-api

# 进入容器（按服务名）
docker compose -f docker/docker-compose.yml exec ideology-api bash

# 重新构建并启动
docker compose -f docker/docker-compose.yml up -d --build
```

## 注意事项

1. 需要在项目根目录准备 `.env` 和 `config.json`。
2. `logs` 和 `app/data` 目录会挂载到宿主机。
3. 确保 LLM 服务可访问。
4. 生产环境建议使用 `docker compose`。
