# Docker 部署指南

## 构建镜像

```bash
docker build -t ideology-analysis:v1.0 -t ideology-analysis:latest .
```

## 运行容器

### 基本运行

```bash
docker run -d \
  --name ideology-api \
  -p 8003:8003 \
  -v $(pwd)/.env:/app/.env \
  -v $(pwd)/logs:/app/logs \
  ideology-analysis:latest
```

### 使用环境变量

```bash
docker run -d \
  --name ideology-api \
  -p 8003:8003 \
  -e LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3 \
  -e LLM_API_KEY=your-api-key \
  -e LLM_MODEL=doubao-seed-2-0-mini-260215 \
  -e LLM_MAX_CONCURRENCY=300 \
  -v $(pwd)/logs:/app/logs \
  ideology-analysis:latest
```

## 常用命令

```bash
# 查看日志
docker logs -f ideology-api

# 停止容器
docker stop ideology-api

# 启动容器
docker start ideology-api

# 删除容器
docker rm -f ideology-api

# 进入容器
docker exec -it ideology-api bash
```

## 使用 Docker Compose（推荐）

### 启动服务

```bash
# 后台启动
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

### 配置说明

docker-compose会自动读取.env文件中的环境变量，包括：
- LLM_BASE_URL
- LLM_API_KEY
- LLM_MODEL
- LLM_MAX_CONCURRENCY
- CIRCUIT_BREAKER_FAILURE_THRESHOLD
- CIRCUIT_BREAKER_TIMEOUT_SECONDS

### 常用命令

```bash
# 重启服务
docker-compose restart

# 查看服务状态
docker-compose ps

# 查看实时日志
docker-compose logs -f ideology-api

# 进入容器
docker-compose exec ideology-api bash

# 重新构建并启动
docker-compose up -d --build
```

## 注意事项

1. 需要在项目根目录创建.env文件配置环境变量
2. logs和app/data目录会自动挂载到宿主机
3. 确保LLM服务可访问
4. 生产环境推荐使用docker-compose
