"""plan_today_timeline 工具：某日日程 → 时间轴 + 出发建议 → 行程卡（纯规则版）。

0.6.1：支持任意日期（date 参数），scope today/week 保留兼容。
"""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta

from ..cards.envelope import envelope
from ..providers.base import ProviderError
from ..providers.registry import get_provider
from ...services import schedule_service
from .planner import build_departures, build_timeline, weather_flags
from .registry import ToolSpec, registry


def _resolve_date(raw: str) -> tuple[date, str]:
    """'明天/后天/ISO日期' → (目标日期, 显示标签)；解析失败回落今天。"""
    raw = (raw or "").strip()
    today = datetime.now().date()
    if not raw or raw in ("今天", "今日"):
        return today, "今天"
    if raw in ("明天", "次日"):
        return today + timedelta(days=1), "明天"
    if raw == "后天":
        return today + timedelta(days=2), "后天"
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, fmt).date(), raw
        except ValueError:
            continue
    return today, "今天"


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services.profile_service import get_user_city

    cfg = get_config()
    user_id = cfg.user_id
    scope = args.get("scope") if args.get("scope") in ("today", "week") else "today"
    target, label = _resolve_date(args.get("date") or "")
    today = datetime.now().date()

    if target == today:
        events = schedule_service.list_events(today, user_id)
    else:
        # 未来日期从周视图里筛出目标日
        events = [e for e in schedule_service.list_week(today, user_id)
                  if e.get("starts_at") and e["starts_at"][:10] == target.isoformat()]
    events = [e for e in events if e["starts_at"]]
    events.sort(key=lambda e: e["starts_at"])

    # 天气联动（不可用时降级为空建议）
    weather = None
    weather_note = ""
    try:
        weather = await get_provider("weather").get_weather(get_user_city(cfg.user_id), "today")
        bad_modes, weather_note = weather_flags(weather)
    except ProviderError as e:
        bad_modes, weather_note = [], f"天气数据不可用（{e}），出行方式未做天气修正"

    # 需出行的事件 → 距离估算
    distance_rows: dict[str, list[dict]] = {}
    try:
        dist = get_provider("distance")
        for e in events:
            if e.get("needs_travel") and e.get("location") \
                    and e["location"] not in distance_rows:
                distance_rows[e["location"]] = await dist.estimate("家", e["location"])
    except ProviderError as e:
        weather_note += f"；距离数据不可用（{e}），无法给出发建议"

    # 时间轴基准：今天用当前时刻（跳过已过点），未来日期用当天零点（三餐全排）
    base = datetime.now() if target == today else \
        datetime.combine(target, dtime(0, 0))
    timeline = build_timeline(events, base) if events else []
    # 用户通勤偏好（档案 commute 字段）→ 命中的出行方式优先推荐
    pref_mode = None
    try:
        from ...services import profile_service
        pref_mode = (profile_service.get_profile(user_id) or {}).get("commute") or None
    except Exception:  # noqa: BLE001 档案不可用不拖垮规划
        pref_mode = None
    departures = build_departures(events, distance_rows, bad_modes,
                                  pref_mode=pref_mode) if events else []

    payload = {
        "city": get_user_city(cfg.user_id),
        "date": target.isoformat(),
        "date_label": label,
        "weather_note": weather_note or "天气不影响出行方式",
        "timeline": timeline,
        "departures": departures,
    }

    lines = [f"{label}（{payload['date']}，{get_user_city(cfg.user_id)}）共 {len(events)} 项日程："]
    for t in timeline:
        icon = {"event": "📌", "meal": "🍚", "buffer": "☕"}[t["kind"]]
        loc = f" @{t['location']}" if t.get("location") else ""
        lines.append(f"- {t['time']} {icon} {t['title']}{loc}")
    if departures:
        lines.append("出发建议：")
        for d in departures:
            best = next((o for o in d["options"] if o["recommended"]), None)
            if best:
                lines.append(f"- 「{d['event_title']}」{d['starts_at']} 开始 → 建议 "
                             f"{d['suggested_departure']} 出发，{best['mode']}约 "
                             f"{best['minutes']} 分钟（¥{best['cost_yuan']}），"
                             f"含 {d['buffer_minutes']} 分钟缓冲")
    if payload["weather_note"]:
        lines.append("天气提示：" + payload["weather_note"])
    if not events:
        lines.append(f"{label}还没有日程。可以直接告诉我（如\"明天下午三点去公司开会\"），"
                     "或到日程面板导入 ics / CSV / 粘贴文本。")
    return "\n".join(lines), payload


registry.register(ToolSpec(
    name="plan_today_timeline",
    description="基于已导入的日程生成某日时间轴（含三餐与缓冲）与出行出发建议，返回行程卡。"
                "涉及'帮我安排今天/明天/周五/某天/今天做什么/几点出发/怎么去'类问题必须调用。"
                "date 参数传目标日期：'明天'/'后天' 或 YYYY-MM-DD；留空=今天。",
    module="m5_schedule",
    input_schema={
        "type": "object",
        "properties": {
            "date": {"type": "string",
                      "description": "目标日期：'明天'/'后天' 或 YYYY-MM-DD；留空=今天"},
            "scope": {"type": "string", "enum": ["today", "week"],
                       "description": "旧参数，保留兼容；已传 date 时忽略"},
        },
    },
    handler=_handler,
    timeout_s=15.0,
    retries=1,
    cache_ttl_s=0,
    produces_card="itinerary",
    fallback_text="日程规划暂时不可用，请稍后再试。",
))
