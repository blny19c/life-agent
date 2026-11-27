"""用户档案服务：结构化字段 + 自由文本，支持导出/清空。

结构化字段放在 JSON 扩展位里（字段增删不改表结构）；
自由文本原样保存，摘要检索进对话上下文。
"""
from __future__ import annotations

import json
from typing import Any

from ..config import get_config
from ..models.db import get_session
from ..models.tables import Profile

# 档案字段定义（前端表单与摘要共用；新增字段只改这里，不改表）
FIELDS: list[dict[str, Any]] = [
    {"key": "gender", "label": "性别", "type": "select", "options": ["", "男", "女", "保密"]},
    {"key": "age", "label": "年龄", "type": "number"},
    {"key": "height_cm", "label": "身高 (cm)", "type": "number"},
    {"key": "weight_kg", "label": "体重 (kg)", "type": "number"},
    {"key": "clothing_style", "label": "穿衣风格", "type": "text",
     "placeholder": "如：极简 / 街头 / 通勤 / 国风"},
    {"key": "taboo_colors", "label": "忌讳颜色", "type": "text", "placeholder": "如：荧光绿"},
    {"key": "diet_prefs", "label": "饮食偏好", "type": "text", "placeholder": "如：清淡、爱吃鱼"},
    {"key": "diet_avoid", "label": "忌口 / 过敏", "type": "text", "placeholder": "如：不吃辣、香菜过敏"},
    {"key": "spice_level", "label": "辣度接受", "type": "select", "options": ["", "不吃辣", "微辣", "中辣", "重辣"]},
    {"key": "budget", "label": "预算档位", "type": "text", "placeholder": "如：人均 30–80 元"},
    {"key": "health_goal", "label": "健康目标", "type": "select", "options": ["", "减脂", "增肌", "控糖", "无特别目标"]},
    {"key": "city", "label": "所在城市", "type": "text",
     "placeholder": "如：中山市；可用右侧 📍 定位按钮自动填写"},
    {"key": "commute", "label": "常用通勤方式", "type": "select",
     "options": ["", "步行", "骑行", "公交", "地铁", "打车", "自驾"]},
    {"key": "wake_time", "label": "起床时间", "type": "time"},
    {"key": "sleep_time", "label": "入睡时间", "type": "time"},
]


def get_profile(user_id: str | None = None) -> dict:
    user_id = user_id or get_config().user_id
    with get_session() as s:
        row = s.get(Profile, user_id)
        return {
            "structured": (row.structured_json if row else {}) or {},
            "free_text": (row.free_text if row else "") or "",
        }


def save_profile(structured: dict | None = None, free_text: str | None = None,
                 user_id: str | None = None) -> dict:
    user_id = user_id or get_config().user_id
    # 手动改城市时清掉旧定位坐标（避免"城市名与坐标不匹配"的错位检索）
    if structured and structured.get("city"):
        with get_session() as s:
            old_row = s.get(Profile, user_id)
            if old_row:
                try:
                    old_struct = json.loads(old_row.structured_json or "{}")
                    if old_struct.get("city") != structured.get("city"):
                        structured.pop("location_coords", None)
                        structured.pop("location_district", None)
                        structured.pop("location_text", None)
                except Exception:  # noqa: BLE001
                    pass
    with get_session() as s:
        row = s.get(Profile, user_id)
        if row is None:
            row = Profile(user_id=user_id, structured_json={}, free_text="")
            s.add(row)
        if structured is not None:
            row.structured_json = structured
        if free_text is not None:
            row.free_text = free_text
        s.commit()
        return {"structured": row.structured_json, "free_text": row.free_text}


def clear_profile(user_id: str | None = None) -> None:
    user_id = user_id or get_config().user_id
    with get_session() as s:
        row = s.get(Profile, user_id)
        if row:
            s.delete(row)
            s.commit()


def export_profile(user_id: str | None = None) -> str:
    data = get_profile(user_id)
    return json.dumps(data, ensure_ascii=False, indent=2)


def summary_text(user_id: str | None = None, max_chars: int = 400) -> str:
    """注入 prompt / 右栏的档案摘要（紧凑、有值才写）。"""
    data = get_profile(user_id)
    parts = []
    for f in FIELDS:
        val = data["structured"].get(f["key"])
        if val not in (None, "",):
            parts.append(f"{f['label']}: {val}")
    free = (data["free_text"] or "").strip()
    if free:
        parts.append(f"补充: {free[:120]}")
    # 用户评价记录（最近 5 条）——模型可自然引用"你喜欢/不合适"的店铺
    try:
        from ..models.tables import CardFeedback
        with get_session() as s:
            rows = (s.query(CardFeedback)
                    .filter(CardFeedback.user_id == user_id or get_config().user_id)
                    .order_by(CardFeedback.id.desc()).limit(5).all())
        for r in rows:
            mark = "喜欢" if r.verdict == "up" else "不合适"
            parts.append(f"{r.ref_name}({mark})")
    except Exception:  # noqa: BLE001 评价读取失败不拖垮档案
        pass
    text = "；".join(parts)
    return text[:max_chars] if text else ""


def get_user_city(user_id: str | None = None) -> str:
    """用户生效城市：档案 city 字段优先，无则全局默认（多用户各自位置的核心）。"""
    uid = user_id or get_config().user_id
    try:
        data = get_profile(uid)
        city = (data.get("structured") or {}).get("city")
        if city and str(city).strip():
            return str(city).strip()
    except Exception:  # noqa: BLE001 档案不可用回落全局
        pass
    return get_config().city


def get_user_coords(user_id: str | None = None) -> str | None:
    """用户精确定位坐标 "lng,lat"（定位功能写入）；未定位返回 None。"""
    uid = user_id or get_config().user_id
    try:
        data = get_profile(uid)
        coords = (data.get("structured") or {}).get("location_coords")
        if coords and "," in str(coords):
            return str(coords)
    except Exception:  # noqa: BLE001
        pass
    return None
