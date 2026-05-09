import logging
import threading
import uuid

from app.core.config import settings
from app.models.schemas import (
    RedlineRule,
    RedlineRuleCreateRequest,
    RedlineRuleData,
    RedlineRuleUpdateRequest,
)
from app.shared.repository_io import (
    fetch_remote_model,
    load_local_model,
    persist_model_to_local,
)

logger = logging.getLogger(__name__)

_store_lock = threading.RLock()


def _load_seed() -> RedlineRuleData:
    """从远端或本地加载思政红线规则"""
    url = settings.ideology_redline_rules_source_url
    if url:
        try:
            data = fetch_remote_model(
                url=url,
                model_validate=RedlineRuleData.model_validate,
                entity_name="思政红线规则",
                logger=logger,
                count_getter=lambda x: len(x.rules),
                count_label="条规则",
            )
            persist_model_to_local(
                data=data,
                local_path=settings.ideology_redline_rules_seed_path,
                entity_name="思政红线规则",
                logger=logger,
                success_verb="保存",
            )
            return data
        except Exception as e:
            logger.warning("思政红线规则远端加载失败（%s），降级读本地种子文件：%s", url, e)

    data, _ = load_local_model(
        local_path=settings.ideology_redline_rules_seed_path,
        model_validate=RedlineRuleData.model_validate,
        empty_factory=RedlineRuleData,
        entity_name="思政红线规则",
        logger=logger,
        count_getter=lambda x: len(x.rules),
        count_label="条规则",
    )
    return data


_store: RedlineRuleData = _load_seed()


def get_data() -> RedlineRuleData:
    with _store_lock:
        return _store


def list_rules(
    *,
    enabled: bool | None = None,
    risk_level: str | None = None,
) -> list[RedlineRule]:
    with _store_lock:
        rules = list(_store.rules)
    if enabled is not None:
        rules = [r for r in rules if r.enabled == enabled]
    if risk_level is not None:
        rules = [r for r in rules if r.risk_level == risk_level]
    return rules


def get_enabled_rules() -> list[RedlineRule]:
    with _store_lock:
        return [r for r in _store.rules if r.enabled]


def get_rule(rule_id: str) -> RedlineRule | None:
    with _store_lock:
        for r in _store.rules:
            if r.id == rule_id:
                return r
    return None


def reload_from_source() -> RedlineRuleData:
    """从远端或本地重新加载思政红线规则"""
    global _store
    try:
        url = settings.ideology_redline_rules_source_url
        if url:
            new_data = fetch_remote_model(
                url=url,
                model_validate=RedlineRuleData.model_validate,
                entity_name="思政红线规则",
                logger=logger,
                count_getter=lambda x: len(x.rules),
                count_label="条规则",
            )
            with _store_lock:
                _store = new_data
                _persist_to_local()
            logger.info("思政红线规则已从远程加载并保存到本地")
            return _store

        new_data, _ = load_local_model(
            local_path=settings.ideology_redline_rules_seed_path,
            model_validate=RedlineRuleData.model_validate,
            empty_factory=RedlineRuleData,
            entity_name="思政红线规则",
            logger=logger,
            count_getter=lambda x: len(x.rules),
            count_label="条规则",
        )
        with _store_lock:
            _store = new_data
        return _store
    except Exception as e:
        logger.error(f"思政红线规则刷新失败: {e}")
        with _store_lock:
            return _store


def _persist_to_local() -> None:
    persist_model_to_local(
        data=_store,
        local_path=settings.ideology_redline_rules_seed_path,
        entity_name="思政红线规则",
        logger=logger,
        success_verb="持久化",
    )


def _name_exists(name: str, exclude_id: str | None = None) -> bool:
    return any(r.name == name and r.id != exclude_id for r in _store.rules)


def create_rule(req: RedlineRuleCreateRequest) -> RedlineRule:
    with _store_lock:
        if _name_exists(req.name):
            raise ValueError(f"规则名称 '{req.name}' 已存在")
        rule = RedlineRule(
            id=str(uuid.uuid4()),
            name=req.name,
            risk_level=req.risk_level,
            business_scenario=req.business_scenario,
            enabled=req.enabled,
            category_names=list(dict.fromkeys(req.category_names)),
            judgment_mode=req.judgment_mode,
        )
        _store.rules.append(rule)
        _persist_to_local()
        return rule


def update_rule(rule_id: str, req: RedlineRuleUpdateRequest) -> RedlineRule:
    with _store_lock:
        for idx, r in enumerate(_store.rules):
            if r.id != rule_id:
                continue
            data = r.model_dump()
            patch = req.model_dump(exclude_unset=True, exclude_none=True)
            if "name" in patch and _name_exists(patch["name"], exclude_id=rule_id):
                raise ValueError(f"规则名称 '{patch['name']}' 已存在")
            if "category_names" in patch:
                patch["category_names"] = list(dict.fromkeys(patch["category_names"]))
            data.update(patch)
            new_rule = RedlineRule.model_validate(data)
            _store.rules[idx] = new_rule
            _persist_to_local()
            return new_rule
        raise KeyError(f"规则 '{rule_id}' 不存在")


def delete_rule(rule_id: str) -> None:
    with _store_lock:
        original_len = len(_store.rules)
        _store.rules = [r for r in _store.rules if r.id != rule_id]
        if len(_store.rules) == original_len:
            raise KeyError(f"规则 '{rule_id}' 不存在")
        _persist_to_local()


def set_enabled(rule_id: str, enabled: bool) -> RedlineRule:
    with _store_lock:
        for idx, r in enumerate(_store.rules):
            if r.id != rule_id:
                continue
            data = r.model_dump()
            data["enabled"] = enabled
            new_rule = RedlineRule.model_validate(data)
            _store.rules[idx] = new_rule
            _persist_to_local()
            return new_rule
        raise KeyError(f"规则 '{rule_id}' 不存在")
