"""设置：模型配置（BYOK，密钥加密存储、只回显后四位）+ 功能状态 + 连通性测试。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import get_config
from ..core.gateway.base import ModelCfg
from ..core.gateway.registry import get_gateway, load_model_cfg
from ..models.db import ModelConfig, SettingKV, get_session
from ..services.crypto import encrypt, mask_key

router = APIRouter(prefix="/api/settings", tags=["settings"])


# ── 模型配置 -----------------------------------------------------------
class ModelConfigIn(BaseModel):
    provider: str = "openai_compatible"
    base_url: str
    api_key: str
    model: str
    role: str = "primary"                      # primary | fallback | light
    capabilities: dict = {"tool_calling": True, "vision": False, "long_context": False}


@router.get("/models")
def list_models():
    with get_session() as s:
        rows = (s.query(ModelConfig)
                .filter(ModelConfig.user_id == get_config().user_id)
                .order_by(ModelConfig.id).all())
        return [{
            "id": r.id, "provider": r.provider, "base_url": r.base_url,
            "model": r.model, "role": r.role,
            "api_key_masked": mask_key(r.api_key_encrypted),
            "capabilities": r.capabilities_json or {},
            "is_active": r.is_active,
        } for r in rows]


@router.post("/models")
def save_model(body: ModelConfigIn):
    if not body.model:
        raise HTTPException(400, "model 不能为空")
    if body.provider not in ("openai_compatible", "anthropic", "gemini"):
        raise HTTPException(400, f"不支持的厂商 {body.provider}；支持 openai_compatible / anthropic / gemini")
    if not body.base_url.strip():
        from ..core.gateway.registry import presets
        preset = presets().get(body.provider)
        if not preset:
            raise HTTPException(400, "base_url 不能为空")
        body.base_url = preset["base_url"]
    with get_session() as s:
        cfg = get_config()
        # 同 role 唯一：新配置接管该角色
        (s.query(ModelConfig)
         .filter(ModelConfig.user_id == cfg.user_id, ModelConfig.role == body.role)
         .update({"is_active": False}))
        row = ModelConfig(
            user_id=cfg.user_id, provider=body.provider,
            base_url=body.base_url.strip(),
            api_key_encrypted=encrypt(body.api_key.strip()),
            model=body.model.strip(), role=body.role,
            capabilities_json=body.capabilities, is_active=True)
        s.add(row)
        s.commit()
        return {"id": row.id, "ok": True}


@router.post("/models/{cfg_id}/activate")
def activate_model(cfg_id: int):
    """手动切换主模型：目标配置启用并标记为 primary，其余 primary 全部停用。

    解决"存了 2 个以上模型想主动选一个"的需求；切换立即生效（对话按
    is_active 的 primary 行路由），无需重启服务。light 角色的轻任务模型不受影响。
    """
    with get_session() as s:
        row = s.get(ModelConfig, cfg_id)
        if row is None or row.user_id != get_config().user_id:
            raise HTTPException(404, "配置不存在")
        (s.query(ModelConfig)
         .filter(ModelConfig.user_id == get_config().user_id,
                 ModelConfig.role == "primary", ModelConfig.id != cfg_id)
         .update({"is_active": False, "role": "fallback"}))
        row.is_active = True
        row.role = "primary"
        s.commit()
        return {"ok": True, "activated": {"id": row.id, "model": row.model,
                                           "provider": row.provider}}


@router.delete("/models/{cfg_id}")
def delete_model(cfg_id: int):
    with get_session() as s:
        row = s.get(ModelConfig, cfg_id)
        if row is None or row.user_id != get_config().user_id:
            raise HTTPException(404, "配置不存在")
        s.delete(row)
        s.commit()
        return {"ok": True}


@router.post("/models/{cfg_id}/test")
async def test_model(cfg_id: int):
    with get_session() as s:
        row = s.get(ModelConfig, cfg_id)
        if row is None or row.user_id != get_config().user_id:
            raise HTTPException(404, "配置不存在")
    gw = get_gateway(row.provider)
    return await gw.test_connectivity(load_model_cfg(row))


# ── 通用设置 -----------------------------------------------------------
@router.get("")
def get_settings():
    cfg = get_config()
    with get_session() as s:
        kvs = {k.key: k.value_json for k in
               s.query(SettingKV).filter(SettingKV.user_id == cfg.user_id).all()}

    def _plain(v, default):
        """历史存量可能是 {"value": ...} 包装结构，解包兼容。"""
        if isinstance(v, dict) and "value" in v:
            v = v["value"]
        return v if isinstance(v, str) and v else default

    return {
        "city": _plain(kvs.get("city"), cfg.city),
        "theme": _plain(kvs.get("theme"), "light"),
        "provider_mode": cfg.get("providers.weather.mode", "mock"),
        "modules": cfg.get("modules", {}),
        "has_primary_model": _has_primary(),
    }


def _has_primary() -> bool:
    from ..core.gateway.registry import get_model_by_role
    return get_model_by_role(get_config().user_id, "primary") is not None


class SettingsIn(BaseModel):
    city: str | None = None
    theme: str | None = None


@router.post("")
def update_settings(body: SettingsIn):
    cfg = get_config()
    with get_session() as s:
        if body.city:
            s.merge(SettingKV(user_id=cfg.user_id, key="city",
                              value_json=body.city.strip()))      # 纯字符串，写读对称
        if body.theme:
            s.merge(SettingKV(user_id=cfg.user_id, key="theme",
                              value_json=body.theme.strip()))
        s.commit()
    return {"ok": True}


@router.get("/feature-status")
def feature_status():
    """首次引导/无密钥提示用：哪些能力可用、缺什么。"""
    cfg = get_config()
    return {
        "chat_enabled": _has_primary(),
        "modules": cfg.get("modules", {}),
        "provider_mode": {k: cfg.get(f"providers.{k}.mode") for k in ("weather",)},
        "missing": [] if _has_primary() else
                   ["模型未配置——对话能力未启用。到「设置 → 模型与密钥」添加 OpenAI 兼容配置后可用。"],
    }


@router.get("/memory")
def list_memory():
    from ..services import memory_notes
    return {"notes": memory_notes.list_notes()}


@router.delete("/memory/{note_id}")
def remove_memory(note_id: int):
    from ..services import memory_notes
    ok = memory_notes.delete_note(note_id)
    if not ok:
        from fastapi import HTTPException
        raise HTTPException(404, "记忆不存在")
    return {"ok": True}


@router.post("/feedback")
def card_feedback(body: dict):
    """卡片 👍/👎 反馈（替换语义：同一店/菜的旧评价会被新评价覆盖）。

    body: {card_type, ref_name, verdict}
    """
    from ..models.tables import CardFeedback
    from ..models.db import get_session
    cfg = get_config()
    card_type = (body.get("card_type") or "").strip()[:20]
    ref_name = (body.get("ref_name") or "").strip()[:120]
    verdict = body.get("verdict")
    if not card_type or not ref_name or verdict not in ("up", "down"):
        from fastapi import HTTPException
        raise HTTPException(400, "参数不完整")
    with get_session() as s:
        s.query(CardFeedback).filter(
            CardFeedback.user_id == cfg.user_id,
            CardFeedback.card_type == card_type,
            CardFeedback.ref_name == ref_name).delete()
        s.add(CardFeedback(user_id=cfg.user_id, card_type=card_type,
                           ref_name=ref_name, verdict=verdict))
        s.commit()
    return {"ok": True}


@router.delete("/feedback")
def clear_feedback(card_type: str, ref_name: str):
    """取消反馈：删除该店/菜的全部评价记录（用户再点一次已选中的按钮时调用）。"""
    from ..models.tables import CardFeedback
    from ..models.db import get_session
    cfg = get_config()
    with get_session() as s:
        n = s.query(CardFeedback).filter(
            CardFeedback.user_id == cfg.user_id,
            CardFeedback.card_type == card_type.strip()[:20],
            CardFeedback.ref_name == ref_name.strip()[:120]).delete()
        s.commit()
    return {"ok": True, "removed": n}


@router.get("/feedback")
def list_feedback():
    from ..models.tables import CardFeedback
    from ..models.db import get_session
    cfg = get_config()
    with get_session() as s:
        rows = (s.query(CardFeedback)
                .filter(CardFeedback.user_id == cfg.user_id)
                .order_by(CardFeedback.id.desc()).limit(50).all())
        return {"feedback": [{"card_type": r.card_type, "ref_name": r.ref_name,
                              "verdict": r.verdict,
                              "created_at": r.created_at.strftime("%m-%d %H:%M")}
                             for r in rows]}
