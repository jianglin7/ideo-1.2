import json
import logging
import asyncio
import time
import httpx
from pathlib import Path
from app.core.config import settings
from app.services.metrics import metrics
from app.services.circuit_breaker import circuit_breaker

logger = logging.getLogger(__name__)

# 全局 HTTP 客户端，复用连接池
_http_client: httpx.AsyncClient | None = None


def _get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=5.0),
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)
        )
    return _http_client


async def close_http_client():
    """关闭 HTTP 客户端，释放连接资源"""
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None


def _load_prompt() -> str:
    path: Path = settings.prompt_path
    if path.exists():
        return path.read_text(encoding="utf-8")
    return "你是一个思政融入度分析助手，请分析以下课堂文本是否包含思政内容。"


async def call_llm(text: str, matched_context: str = "") -> dict:
    """
    调用 LLM 分析切片文本，返回解析后的 JSON dict。
    matched_context: 命中的关键词上下文（带三级结构）
    失败时返回降级结果 {has_ideology: False}。
    """
    # 熔断检查
    if not circuit_breaker.can_attempt():
        logger.warning("熔断器开启，跳过 LLM 调用")
        metrics.record_llm_call(success=False, latency=0, error_type="circuit_open")
        return {"has_ideology": False}

    system_prompt = _load_prompt()
    user_content = f"{matched_context}\n\n{text}" if matched_context else text

    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.2,
        "stream": False,
        "enable_reasoning": False,
    }

    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }

    max_retries = 3
    start_time = time.time()

    for attempt in range(max_retries):
        try:
            client = _get_http_client()
            resp = await client.post(
                f"{settings.llm_base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

            logger.info(f"=== LLM完整响应 ===\n{content}\n=== 响应结束 ===")

            # 多种方式提取JSON
            import re

            # 方法1: 查找JSON_RESULT:标记
            if "JSON_RESULT:" in content:
                content = content.split("JSON_RESULT:")[-1].strip()
                logger.info(f"方法1提取: {content[:100]}")

            # 方法2: 移除markdown代码块
            if "```json" in content:
                start = content.find("```json") + 7
                end = content.find("```", start)
                if end > start:
                    content = content[start:end].strip()
                    logger.info(f"方法2提取: {content[:100]}")
            elif "```" in content:
                parts = content.split("```")
                for part in parts:
                    if part.strip().startswith("{"):
                        content = part.strip()
                        logger.info(f"方法2b提取: {content[:100]}")
                        break

            # 方法3: 正则提取最后一个完整JSON对象
            json_pattern = r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}'
            matches = list(re.finditer(json_pattern, content, re.DOTALL))
            if matches:
                content = matches[-1].group(0)
                logger.info(f"方法3提取JSON: {content}")

            result = json.loads(content)

            # 增强解析容错
            if not isinstance(result, dict):
                result = {"has_ideology": False}
            if "has_ideology" not in result:
                result["has_ideology"] = False

            latency = time.time() - start_time
            metrics.record_llm_call(success=True, latency=latency)
            circuit_breaker.record_success()
            return result
        except httpx.TimeoutException as e:
            logger.warning(f"LLM 调用超时 (尝试 {attempt + 1}/{max_retries}): {e}")
            circuit_breaker.record_failure()
            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)
            else:
                logger.error(f"LLM 调用超时，已达最大重试次数")
                metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="timeout")
        except httpx.HTTPStatusError as e:
            logger.error(f"LLM API 返回错误状态 {e.response.status_code}: {e.response.text}")
            circuit_breaker.record_failure()
            if e.response.status_code >= 500 and attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)
            else:
                metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type=f"http_{e.response.status_code}")
                break
        except (KeyError, json.JSONDecodeError) as e:
            logger.error(f"LLM 响应解析失败: {e}")
            # 结构校验：解析失败时返回默认值
            logger.warning("使用默认降级结果")
            metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="parse_error")
            return {"has_ideology": False, "naturalness": "低", "evidence": ""}
        except Exception as e:
            logger.error(f"LLM 调用未知错误 (尝试 {attempt + 1}/{max_retries}): {e}")
            circuit_breaker.record_failure()
            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)
            else:
                metrics.record_llm_call(success=False, latency=time.time() - start_time, error_type="unknown")

    return {"has_ideology": False, "naturalness": "低", "evidence": ""}
