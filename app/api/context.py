"""GET /api/context —— 右侧上下文面板数据源（今日天气 / 城市 / 日程 / 档案摘要）。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter

from ..config import get_config
from ..core.cards.envelope import envelope
from ..core.providers.registry import get_provider
from ..core.providers.base import ProviderError
from ..services import profile_service, schedule_service
from ..services.holiday import day_label

router = APIRouter(prefix="/api/context", tags=["context"])


@router.get("")
async def today_context():
    cfg = get_config()
    city = profile_service.get_user_city(cfg.user_id)
    weather_card = None
    weather_note = None
    if cfg.module_enabled("m2_environment"):
        try:
            data = await get_provider("weather").get_weather(city, "today")
            data = dict(data)
            data["date"] = date.today().isoformat()
            weather_card = envelope("weather", data,
                                    data_source=cfg.get("providers.weather.mode", "mock"))
        except ProviderError as e:
            weather_note = f"天气数据不可用：{e}"
    today_events = []
    if cfg.module_enabled("m5_schedule"):
        try:
            today_events = schedule_service.list_events(date.today(), cfg.user_id)
        except Exception:  # noqa: BLE001 日程面板不可用不应拖垮整个 context
            today_events = []
    # 即将到来（未来 2 小时内开始的事件 → 右栏提醒块）
    upcoming = []
    now_dt = datetime.now()
    try:
        for e in schedule_service.list_events(now_dt.date(), cfg.user_id):
            st = datetime.fromisoformat(e["starts_at"]) if e.get("starts_at") else None
            if st is None or st < now_dt:
                continue
            mins = int((st - now_dt).total_seconds() // 60)
            if mins <= 120:
                upcoming.append({"title": e["title"], "starts_at": e["starts_at"],
                                 "minutes_left": mins})
    except Exception:  # noqa: BLE001 提醒不可用不拖垮 context
        upcoming = []

    return {
        "city": city,
        "date": date.today().isoformat(),
        "day_label": day_label(date.today()),
        "upcoming": upcoming,
        "weather": weather_card,
        "weather_note": weather_note,          # 降级提示，UI 明示"数据不可用"
        "today_events": today_events,
        "profile_summary": (profile_service.summary_text(cfg.user_id) or None)
                           if cfg.module_enabled("m1_profile") else None,
    }
