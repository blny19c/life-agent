"""update_profile 工具：自然语言 → 档案抽取（模型）→ 回写 → 回显确认。"""
from __future__ import annotations

from ...services import profile_service
from .registry import ToolSpec, registry


def _apply_updates(current: dict, updates: list[dict]) -> tuple[dict, list[str]]:
    """只接受合法字段；返回 (新档案, 生效描述列表)。"""
    valid = {f["key"] for f in profile_service.FIELDS}
    applied = []
    for u in updates:
        field, new = u.get("field"), u.get("new")
        if field in valid and new not in (None, ""):
            old = current.get(field, "")
            current[field] = new
            label = next(f["label"] for f in profile_service.FIELDS if f["key"] == field)
            applied.append(f"{label}：{old or '（空）'} → {new}")
    return current, applied


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ..gateway.registry import get_model_by_role, default_gateway

    text = (args.get("text") or "").strip()
    if not text:
        return "请告诉我要更新的内容。", None
    cfg = get_config()
    user_id = cfg.user_id
    profile = profile_service.get_profile(user_id)

    model_cfg = get_model_by_role(user_id, "light") or get_model_by_role(user_id, "primary")
    if model_cfg is None:
        return ("尚未配置模型，无法自动理解这句话。你可以在「设置 → 个人档案」里手动修改。", None)

    from ...config import get_config as _gc
    tpl = (_gc().root / "prompts" / "profile_extract.md").read_text(encoding="utf-8")
    gw = default_gateway()
    try:
        raw = await gw.complete(model_cfg,
                                [{"role": "user", "content": tpl.replace("{{TEXT}}", text)}],
                                json_mode=True)
        import json, re
        m = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
        if m:
            raw = m.group(1)
        data = json.loads(raw.strip())
    except Exception as e:  # noqa: BLE001
        return f"没理解这句话的档案更新（{type(e).__name__}），请换个说法试试。", None

    updates = data.get("updates") or []
    if not updates:
        unclear = "；".join(data.get("unclear") or [])
        return ("这句话里没有找到需要更新的档案信息。"
                + (f"不确定的部分：{unclear}" if unclear else "")), None

    new_structured, applied = _apply_updates(dict(profile["structured"]), updates)
    profile_service.save_profile(structured=new_structured, user_id=user_id)
    return ("已更新档案：" + "；".join(applied)
            + "。请向用户复述以上内容确认。"
            + ("；未处理：" + "；".join(data.get("unclear") or []) if data.get("unclear") else "")), None


registry.register(ToolSpec(
    name="update_profile",
    description="当用户表达个人偏好/信息的变化时调用（如'我不吃辣了''我最近在减脂'）。"
                "text 传用户原话。调用后必须向用户复述更新内容让其确认。",
    module="m1_profile",
    input_schema={
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "用户关于个人档案的原话"},
        },
        "required": ["text"],
    },
    handler=_handler,
    timeout_s=20.0,
    retries=0,
    cache_ttl_s=0,
    produces_card=None,
    fallback_text="档案更新暂时不可用，请到「设置 → 个人档案」手动修改。",
))
