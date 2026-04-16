import json
import logging
from pathlib import Path
from typing import Callable, TypeVar

import httpx

T = TypeVar("T")


def fetch_remote_model(
    *,
    url: str,
    model_validate: Callable[[object], T],
    entity_name: str,
    logger: logging.Logger,
    count_getter: Callable[[T], int] | None = None,
    count_label: str = "项",
) -> T:
    """从远端获取并校验数据模型。"""
    resp = httpx.get(url, timeout=10.0)
    resp.raise_for_status()
    data = model_validate(resp.json())
    if count_getter is not None:
        logger.info(
            "%s从远端加载成功：%s，共 %d %s",
            entity_name,
            url,
            count_getter(data),
            count_label,
        )
    else:
        logger.info("%s从远端加载成功：%s", entity_name, url)
    return data


def load_local_model(
    *,
    local_path: Path,
    model_validate: Callable[[object], T],
    empty_factory: Callable[[], T],
    entity_name: str,
    logger: logging.Logger,
    count_getter: Callable[[T], int] | None = None,
    count_label: str = "项",
) -> tuple[T, str]:
    """从本地文件加载并校验数据模型，失败时返回空模型。"""
    if not local_path.exists():
        logger.warning("本地种子文件不存在：%s，%s为空", local_path, entity_name)
        return empty_factory(), "空"

    try:
        json_data = json.loads(local_path.read_text(encoding="utf-8"))
        data = model_validate(json_data)
        if count_getter is not None:
            logger.info(
                "%s从本地种子文件加载：%s，共 %d %s",
                entity_name,
                local_path,
                count_getter(data),
                count_label,
            )
        else:
            logger.info("%s从本地种子文件加载：%s", entity_name, local_path)
        return data, f"本地: {local_path}"
    except json.JSONDecodeError as e:
        logger.error(
            "%s JSON 格式错误：%s (行 %d, 列 %d)，%s为空",
            entity_name,
            e.msg,
            e.lineno,
            e.colno,
            entity_name,
        )
        return empty_factory(), "空"
    except Exception as e:
        logger.error("%s加载失败：%s，%s为空", entity_name, e, entity_name)
        return empty_factory(), "空"


def persist_model_to_local(
    *,
    data: T,
    local_path: Path,
    entity_name: str,
    logger: logging.Logger,
    success_verb: str = "持久化",
) -> None:
    """持久化模型到本地文件。"""
    try:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text(
            json.dumps(data.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("%s已%s到本地: %s", entity_name, success_verb, local_path)
    except Exception as e:
        logger.error("%s%s到本地失败: %s", entity_name, success_verb, e)
