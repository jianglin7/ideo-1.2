import json
import logging
import asyncio
import time
import httpx
from contextvars import ContextVar
from app.core.config import settings
from app.infra.llm.metrics import metrics
from app.infra.llm.circuit_breaker import circuit_breaker
from app.core.exceptions import CircuitBreakerOpenException, ServiceUnavailableException

logger = logging.getLogger(__name__)

# 全局 HTTP 客户端，复用连接池
_http_client: httpx.AsyncClient | None = None
_http_client_config_key: tuple | None = None
_client_lock: asyncio.Lock | None = None

# 使用 ContextVar 实现请求级别的 usage 隔离
_request_usage: ContextVar[dict] = ContextVar('request_usage', default=None)


def _get_client_lock() -> asyncio.Lock:
    """延迟创建 asyncio.Lock（必须在事件循环内创建）"""
    global _client_lock
    if _client_lock is None:
        _client_lock = asyncio.Lock()
    return _client_lock


async def _get_http_client() -> httpx.AsyncClient:
    """双重检查锁定，防止并发协程创建多个客户端实例"""
    global _http_client, _http_client_config_key
    config_key = (
        settings.llm_http_client.connect_timeout_seconds,
        settings.llm_http_client.read_timeout_seconds,
        settings.llm_http_client.write_timeout_seconds,
        settings.llm_http_client.pool_timeout_seconds,
        settings.llm_http_client.max_connections,
        settings.llm_http_client.max_keepalive_connections,
    )
    if _http_client is None or _http_client_config_key != config_key:
        async with _get_client_lock():
            if _http_client is None or _http_client_config_key != config_key:
                old_client = _http_client
                _http_client = httpx.AsyncClient(
                    timeout=httpx.Timeout(
                        connect=settings.llm_http_client.connect_timeout_seconds,
                        read=settings.llm_http_client.read_timeout_seconds,
                        write=settings.llm_http_client.write_timeout_seconds,
                        pool=settings.llm_http_client.pool_timeout_seconds,
                    ),
                    limits=httpx.Limits(
                        max_connections=settings.llm_http_client.max_connections,
                        max_keepalive_connections=settings.llm_http_client.max_keepalive_connections,
                    ),
                )
                _http_client_config_key = config_key
                if old_client is not None:
                    await old_client.aclose()
    return _http_client


async def close_http_client() -> None:
    """关闭 HTTP 客户端，释放连接资源"""
    global _http_client, _http_client_config_key
    async with _get_client_lock():
        if _http_client is not None:
            await _http_client.aclose()
            _http_client = None
            _http_client_config_key = None


async def call_llm(
    user_message: str,
    system_prompt: str,
    context: str = ""
) -> dict:
    """
    通用 LLM 调用接口

    Args:
        user_message: 用户消息内容
        system_prompt: 系统提示词（必填）
        context: 额外上下文，会附加到 user_message 前面

    Returns:
        LLM 返回的 JSON dict

    Raises:
        ServiceUnavailableException: 熔断器开启或 LLM 服务不可用
        ValueError: 参数验证失败
    """
    # 参数验证
    if not user_message.strip():
        raise ValueError("user_message 不能为空")
    if not system_prompt.strip():
        raise ValueError("system_prompt 不能为空")

    # 熔断检查
    if not circuit_breaker.can_attempt():
        logger.warning("熔断器开启，跳过 LLM 调用")
        metrics.record_llm_call(success=False, latency=0, error_type="circuit_open")
        raise CircuitBreakerOpenException("LLM 服务熔断中，请稍后重试")

    # 构建最终的 user message
    if context:
        final_user_message = f"{context}\n\n{user_message}"
    else:
        final_user_message = user_message

    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": final_user_message},
        ],
        "temperature": 0.2,
        "stream": False,
        "enable_reasoning": False,
    }

    # 豆包 prompt caching 支持
    if "doubao" in settings.llm_model.lower():
        payload["enable_prompt_caching"] = True

    headers = {
        "Authorization": f"Bearer {settings.llm_api_key.get_secret_value()}",
        "Content-Type": "application/json",
    }

    max_retries = max(1, settings.llm_retry.max_retries)
    retry_base = settings.llm_retry.retry_base_seconds
    start_time = time.time()

    for attempt in range(max_retries):
        try:
            client = await _get_http_client()
            resp = await client.post(
                f"{settings.llm_base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            resp_json = resp.json()
            content = resp_json["choices"][0]["message"]["content"]

            # 提取并累加 usage
            usage = resp_json.get("usage")
            if usage and isinstance(usage, dict):
                await _add_usage(usage)

            # 提取 JSON（支持多种格式）
            import re

            # 移除 markdown 代码块
            if "```json" in content:
                start = content.find("```json") + 7
                end = content.find("```", start)
                if end > start:
                    content = content[start:end].strip()
            elif "```" in content:
                parts = content.split("```")
                for part in parts:
                    if part.strip().startswith("{"):
                        content = part.strip()
                        break

            # 提取 JSON_RESULT: 标记后的内容
            if "JSON_RESULT:" in content:
                content = content.split("JSON_RESULT:")[-1].strip()

            # 正则提取最后一个完整 JSON 对象
            json_pattern = r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}'
            matches = list(re.finditer(json_pattern, content, re.DOTALL))
            if matches:
                content = matches[-1].group(0)
            else:
                # 如果没有找到 JSON 对象，尝试将整个内容作为 JSON
                content = content.strip()
                if not content.startswith('{'):
                    # 如果不是 JSON，包装成 JSON 对象
                    content = json.dumps({"content": content})

            result = json.loads(content)

            # 验证返回结果是字典
            if not isinstance(result, dict):
                raise ValueError(f"LLM 返回非字典类型: {type(result)}")

            latency = time.time() - start_time
            metrics.record_llm_call(success=True, latency=latency)
            circuit_breaker.record_success()
            return result
        except httpx.TimeoutException as e:
            logger.warning(f"LLM 调用超时 (尝试 {attempt + 1}/{max_retries}): {e}")
            circuit_breaker.record_failure()
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="timeout")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_base * (2 ** attempt))
            else:
                raise ServiceUnavailableException("LLM 服务超时")
        except httpx.HTTPStatusError as e:
            logger.error(f"LLM API 返回错误状态 {e.response.status_code}: {e.response.text}")
            circuit_breaker.record_failure()
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type=f"http_{e.response.status_code}")
            # 5xx 错误重试，4xx 错误直接失败
            if e.response.status_code >= 500 and attempt < max_retries - 1:
                await asyncio.sleep(retry_base * (2 ** attempt))
            else:
                raise ServiceUnavailableException(f"LLM API 错误: {e.response.status_code}")
        except json.JSONDecodeError as e:
            logger.error(f"LLM 响应 JSON 解析失败: {e}, 原始内容: {content[:200]}")
            circuit_breaker.record_failure()
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="json_decode_error")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_base * (2 ** attempt))
            else:
                raise ServiceUnavailableException(f"LLM 响应 JSON 格式错误")
        except (KeyError, ValueError) as e:
            logger.error(f"LLM 响应字段缺失或格式错误: {e}")
            circuit_breaker.record_failure()
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="parse_error")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_base * (2 ** attempt))
            else:
                raise ServiceUnavailableException(f"LLM 响应格式错误: {e}")
        except httpx.RequestError as e:
            logger.error(f"LLM 请求网络错误 (尝试 {attempt + 1}/{max_retries}): {e}")
            circuit_breaker.record_failure()
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="network_error")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_base * (2 ** attempt))
            else:
                raise ServiceUnavailableException(f"LLM 网络错误: {e}")
        except Exception as e:
            logger.error(f"LLM 调用未知错误 (尝试 {attempt + 1}/{max_retries}): {e}")
            circuit_breaker.record_failure()
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="unknown")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_base * (2 ** attempt))
            else:
                raise ServiceUnavailableException(f"LLM 服务异常: {e}")



def reset_usage() -> None:
    """重置当前请求的 usage 计数器"""
    _request_usage.set({"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})


def get_usage() -> dict:
    """获取当前请求的累计 usage"""
    usage = _request_usage.get()
    if usage is None:
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    return usage.copy()


async def _add_usage(usage: dict) -> None:
    """累加当前请求的 usage"""
    current = _request_usage.get()
    if current is None:
        current = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    current["prompt_tokens"] += usage.get("prompt_tokens", 0)
    current["completion_tokens"] += usage.get("completion_tokens", 0)
    current["total_tokens"] += usage.get("total_tokens", 0)

    _request_usage.set(current)
