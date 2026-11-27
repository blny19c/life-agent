"""recommend_outfit 工具：天气 + 档案 + 模型结构化输出 → 穿搭卡。

三级降级：
  L1 主/轻模型 JSON mode 严格生成 → 校验通过即用；
  L2 解析失败重试一次（更严格提示）；
  L3 规则版生成器（rule_outfit，degraded 数据源，保证永远有卡）。
"""
from __future__ import annotations

import json
import re
from datetime import date

from ..agent import memory
from ..cards.envelope import envelope
from ..gateway.registry import get_model_by_role
from ..providers.registry import get_provider, ProviderError
from .registry import ToolSpec, registry
from .rule_outfit import rule_based_outfit

_OCCASIONS = ("日常通勤", "见客户", "正式场合", "运动", "休闲")


def _parse_json(text: str) -> dict:
    """剥离代码块围栏后解析 JSON。"""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("输出不是 JSON 对象")
    return data


def _validate_outfit(data: dict) -> dict:
    tiers = data.get("tiers")
    if not isinstance(tiers, dict) or not all(
            k in tiers for k in ("conservative", "recommended", "adventurous")):
        raise ValueError("缺少三档方案")
    for name, t in tiers.items():
        items = t.get("items") or {}
        for f in ("top", "outer", "bottom", "shoes"):
            if not isinstance(items.get(f), str) or not items[f]:
                raise ValueError(f"tiers.{name}.items.{f} 缺失")
    data.setdefault("reminders", [])
    if not isinstance(data["reminders"], list):
        data["reminders"] = []
    # 模型可能把提醒输出成字符串而不是 {"text": ...}，统一归一化
    norm = []
    for x in data["reminders"]:
        if isinstance(x, dict) and x.get("text"):
            norm.append({"text": str(x["text"])})
        elif isinstance(x, str) and x.strip():
            norm.append({"text": x.strip()})
    data["reminders"] = norm
    return data


def _render_prompt(weather: dict, occasion: str, profile_summary: str, recent: str) -> str:
    from ...config import get_config
    from ...services.profile_service import get_user_city
    from ...services.profile_service import get_user_city
    tpl = (get_config().root / "prompts" / "outfit.md").read_text(encoding="utf-8")
    cur = weather["current"]
    return (tpl
            .replace("{{FEELS_LIKE}}", str(cur.get("feels_like_c", "?")))
            .replace("{{TEMP}}", str(cur.get("temp_c", "?")))
            .replace("{{PRECIP}}", str(cur.get("precip_prob_pct", "?")))
            .replace("{{CONDITION}}", cur.get("condition", "未知"))
            .replace("{{WIND}}", cur.get("wind_dir", ""))
            .replace("{{WIND_KPH}}", str(cur.get("wind_kph", "?")))
            .replace("{{UV}}", str(cur.get("uv_index", "?")))
            .replace("{{OCCASION}}", occasion)
            .replace("{{PROFILE}}", profile_summary or "（未建档）")
            .replace("{{RECENT}}", recent or "（无）"))


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services.profile_service import get_user_city
    from ...services import profile_service

    cfg = get_config()
    user_id = cfg.user_id
    city = (args.get("city") or "").strip() or get_user_city(cfg.user_id)
    occasion = args.get("occasion") if args.get("occasion") in _OCCASIONS else "日常通勤"

    weather = await get_provider("weather").get_weather(city, "today")
    profile_summary = profile_service.summary_text(user_id)
    recent = memory.recent_recommendations(3, user_id)

    data: dict | None = None
    degraded = False
    model_cfg = get_model_by_role(user_id, "light") or get_model_by_role(user_id, "primary")
    if model_cfg is not None:
        from ..gateway.registry import default_gateway
        gw = default_gateway()
        prompt = _render_prompt(weather, occasion, profile_summary, recent)
        for attempt, extra in enumerate(
                ("", "\n再次强调：只输出一个合法 JSON 对象，包含 tiers 三档，不要任何解释文字。")):
            try:
                text = await gw.complete(model_cfg,
                                         [{"role": "user", "content": prompt + extra}],
                                         json_mode=True)
                data = _validate_outfit(_parse_json(text))
                break
            except Exception:  # noqa: BLE001 L2：重试一次
                if attempt == 1:
                    data = None
    if data is None:  # L3：规则版兜底
        data = rule_based_outfit(weather, occasion)
        degraded = True
    data["_data_source"] = "degraded" if degraded else "mock"

    data["city"] = city
    data["date"] = date.today().isoformat()
    # 与天气卡数值保持一致的锚点
    data.setdefault("weather_brief", {})
    wb = data["weather_brief"]
    cur = weather["current"]
    wb.setdefault("feels_like_c", cur.get("feels_like_c"))
    wb.setdefault("condition", cur.get("condition"))
    wb.setdefault("precip_prob_pct", cur.get("precip_prob_pct"))
    wb.setdefault("wind_kph", cur.get("wind_kph"))
    wb.setdefault("temp_range_c", [(weather.get("daily_3d") or [{}])[0].get("low_c"),
                                   (weather.get("daily_3d") or [{}])[0].get("high_c")])

    # 情景记忆
    memory.log_recommendation("outfit", data, user_id)

    tiers = data["tiers"]
    lines = [f"已按 {occasion} 场合生成三档穿搭方案（{city}，"
             f"体感 {cur.get('feels_like_c')}℃）："]
    for key, label in (("conservative", "保守"), ("recommended", "推荐"), ("adventurous", "冒险")):
        items = (tiers.get(key) or {}).get("items") or {}
        outer = items.get("outer") or "无外套"
        lines.append(f"- {label}方案：{items.get('top')} + {outer} + {items.get('bottom')}，"
                     f"{items.get('shoes')}（{(tiers.get(key) or {}).get('reason', '')}）")
    if data.get("reminders"):
        lines.append("提醒：" + "；".join(r["text"] for r in data["reminders"]))
    if degraded:
        lines.append("（注：模型未配置或输出异常，本方案由规则版生成，数据源标记 degraded）")
    return "\n".join(lines), data


registry.register(ToolSpec(
    name="recommend_outfit",
    description="根据今日天气、场合与用户档案生成三档穿搭方案（保守/推荐/冒险），"
                "返回穿搭卡。涉及'今天穿什么/怎么搭配'类问题必须调用。"
                "occasion 可选：日常通勤/见客户/正式场合/运动/休闲，未指明用日常通勤。",
    module="m3_outfit",
    input_schema={
        "type": "object",
        "properties": {
            "occasion": {"type": "string", "enum": list(_OCCASIONS),
                          "description": "今日主要场合；不确定时留空"},
            "city": {"type": "string", "description": "留空使用当前城市"},
        },
    },
    handler=_handler,
    timeout_s=60.0,          # 内部含一次模型调用
    retries=0,               # 降级链在 handler 内部完成
    cache_ttl_s=0,           # 档案/模型会变，不缓存
    produces_card="outfit",
    fallback_text="穿搭推荐暂时不可用，请稍后再试，或直接告诉我气温我给你文字建议。",
))
