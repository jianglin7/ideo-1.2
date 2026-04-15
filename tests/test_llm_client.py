"""llm_client.py 单元测试"""
import json
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from app.services import llm_client
from app.core.exceptions import ServiceUnavailableException


@pytest.mark.asyncio
async def test_call_llm_empty_user_message():
    with pytest.raises(ValueError, match="user_message 不能为空"):
        await llm_client.call_llm("  ", "system prompt")


@pytest.mark.asyncio
async def test_call_llm_empty_system_prompt():
    with pytest.raises(ValueError, match="system_prompt 不能为空"):
        await llm_client.call_llm("hello", "  ")


@pytest.mark.asyncio
async def test_call_llm_circuit_breaker_open():
    with patch("app.services.llm_client.circuit_breaker") as mock_cb:
        mock_cb.can_attempt.return_value = False
        with pytest.raises(ServiceUnavailableException):
            await llm_client.call_llm("hello", "system")


@pytest.mark.asyncio
async def test_call_llm_success():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [{"message": {"content": '{"has_ideology": true}'}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    with patch("app.services.llm_client._get_http_client", new_callable=AsyncMock, return_value=mock_client), \
         patch("app.services.llm_client.circuit_breaker") as mock_cb, \
         patch("app.services.llm_client.metrics"):
        mock_cb.can_attempt.return_value = True
        llm_client.reset_usage()
        result = await llm_client.call_llm("hello", "system")

    assert result["has_ideology"] is True


@pytest.mark.asyncio
async def test_call_llm_extracts_json_from_markdown():
    content = '```json\n{"result": "ok"}\n```'
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": content}}],
    }
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    with patch("app.services.llm_client._get_http_client", new_callable=AsyncMock, return_value=mock_client), \
         patch("app.services.llm_client.circuit_breaker") as mock_cb, \
         patch("app.services.llm_client.metrics"):
        mock_cb.can_attempt.return_value = True
        result = await llm_client.call_llm("hello", "system")

    assert result["result"] == "ok"


@pytest.mark.asyncio
async def test_call_llm_context_prepended():
    """context 参数应拼接到 user_message 前面"""
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": '{"ok": true}'}}],
    }
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response

    with patch("app.services.llm_client._get_http_client", new_callable=AsyncMock, return_value=mock_client), \
         patch("app.services.llm_client.circuit_breaker") as mock_cb, \
         patch("app.services.llm_client.metrics"):
        mock_cb.can_attempt.return_value = True
        await llm_client.call_llm("msg", "sys", context="ctx")

    call_args = mock_client.post.call_args
    payload = call_args.kwargs["json"]
    user_content = payload["messages"][1]["content"]
    assert user_content.startswith("ctx")


# ── usage tracking ────────────────────────────────────────────────────────────

def test_reset_and_get_usage():
    llm_client.reset_usage()
    usage = llm_client.get_usage()
    assert usage["prompt_tokens"] == 0
    assert usage["completion_tokens"] == 0
    assert usage["total_tokens"] == 0


def test_get_usage_without_reset():
    """未 reset 时返回默认值"""
    from contextvars import copy_context
    ctx = copy_context()
    usage = ctx.run(llm_client.get_usage)
    assert usage["total_tokens"] == 0
