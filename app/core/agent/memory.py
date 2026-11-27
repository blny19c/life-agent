"""情景记忆：最近推荐记录（避免重复推荐同一套搭配/同一家餐厅）。"""
from __future__ import annotations

import json
from datetime import datetime

from ...config import get_config
from ...models.db import get_session
from ...models.tables import RecommendationLog

# 各卡片类型里用于"去重"的身份字段路径
_IDENTITY_KEYS = {
    "outfit": ("occasion",),
    "recipe": ("recipes",),
    "restaurant": ("restaurants",),
}


def log_recommendation(kind: str, payload: dict, user_id: str | None = None) -> None:
    user_id = user_id or get_config().user_id
    with get_session() as s:
        s.add(RecommendationLog(user_id=user_id, kind=kind,
                                payload_json=payload))
        s.commit()


def recent_recommendations(n: int = 5, user_id: str | None = None) -> str:
    """注入 prompt 的紧凑摘要：最近 n 条推荐的一行描述。"""
    user_id = user_id or get_config().user_id
    with get_session() as s:
        rows = (s.query(RecommendationLog)
                .filter(RecommendationLog.user_id == user_id)
                .order_by(RecommendationLog.id.desc())
                .limit(n).all())
    lines = []
    for r in rows:
        when = r.created_at.strftime("%m-%d %H:%M")
        p = r.payload_json or {}
        if r.kind == "outfit":
            tiers = p.get("tiers") or {}
            rec = (tiers.get("recommended") or {}).get("items") or {}
            desc = f"穿搭（{p.get('occasion', '?')}）：{rec.get('top', '?')}+{rec.get('outer', '?')}"
        elif r.kind == "recipe":
            names = [x.get("name", "?") for x in (p.get("recipes") or [])[:3]]
            desc = "菜谱：" + "、".join(names)
        elif r.kind == "restaurant":
            names = [x.get("name", "?") for x in (p.get("restaurants") or [])[:3]]
            desc = "餐厅：" + "、".join(names)
        else:
            desc = str(p)[:60]
        lines.append(f"- {when} {desc}")
    return "\n".join(lines) if lines else ""
