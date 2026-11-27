"""get_weather 工具：天气 Provider + weather 卡直出。"""
from __future__ import annotations

from datetime import date, timedelta as _timedelta

from ..providers.registry import get_provider, ProviderError
from .registry import ToolSpec, registry


def _fmt_current(cur: dict) -> str:
    return (f"{cur.get('condition','未知')}，气温 {cur.get('temp_c','?')}℃"
            f"（体感 {cur.get('feels_like_c','?')}℃），湿度 {cur.get('humidity_pct','?')}%，"
            f"降水概率 {cur.get('precip_prob_pct','?')}%，"
            f"{cur.get('wind_dir','')}风 {cur.get('wind_kph','?')} km/h，"
            f"UV {cur.get('uv_index','?')}，AQI {cur.get('aqi','?')}"
            f"（{cur.get('aqi_level','')}）")


async def _handler(args: dict) -> tuple[str, dict | None]:
    city = (args.get("city") or "").strip() or None
    scope = args.get("scope") or "today"
    provider = get_provider("weather")
    from ...config import get_config
    from ...services.profile_service import get_user_city
    city = city or get_user_city(get_config().user_id)
    data = await provider.get_weather(city, scope)
    data = dict(data)
    from ...config import get_config as _g
    data["_data_source"] = _g().get("providers.weather.mode", "mock")
    data["date"] = date.today().isoformat()
    # 供模型引用的摘要（数值与卡片一致；带真实日期，防止模型自己编日期）
    weekdays = "一二三四五六日"
    today = date.today()

    def _day_label(offset: int) -> str:
        d = today + _timedelta(days=offset)
        return f"{'今天' if offset == 0 else '明天' if offset == 1 else '后天' if offset == 2 else f'+{offset}天'}（{d.month}月{d.day}日，周{weekdays[d.weekday()]}）"

    lines = [f"{city} 今日天气：{_fmt_current(data['current'])}"]
    # 生活指数（免费订阅真实数据）：穿衣/运动/旅游，供模型引用官方建议
    by_type = {ix.get("type"): ix for ix in (data.get("indices") or [])}
    ix_line = []
    if by_type.get(3):
        ix_line.append(f"穿衣指数：{by_type[3].get('category')}（{by_type[3].get('text', '')[:40]}）")
    if by_type.get(1):
        ix_line.append(f"运动指数：{by_type[1].get('category')}")
    if by_type.get(6):
        ix_line.append(f"旅游指数：{by_type[6].get('category')}")
    if ix_line:
        lines.append("生活指数：" + "；".join(ix_line))
    for d in data.get("daily_3d", []):
        offset = d.get("date_offset", 0)
        lines.append(f"{_day_label(offset)}：{d['condition']} {d['low_c']}–{d['high_c']}℃，"
                     f"降水概率 {d['precip_prob_pct']}%")
    alerts = data.get("alerts") or []
    if alerts:
        lines.append("预警：" + "；".join(a["text"] for a in alerts))
    n = len(data.get("daily_3d") or [])
    lines.append(f"（以上是数据源提供的全部预报，共 {n} 天；超出范围的数据不存在，禁止编造。）")
    return "\n".join(lines), data


registry.register(ToolSpec(
    name="get_weather",
    description="查询城市当日及未来3天天气：温度、体感、降水概率、风力、紫外线、空气质量。"
                "凡是穿衣、出门、行程、规划类问题，回答前必须先调用本工具。"
                "用户未指定城市时，city 参数留空即可（自动使用当前城市）。",
    module="m2_environment",
    input_schema={
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "城市名；留空使用当前城市"},
            "scope": {"type": "string", "enum": ["today", "hourly", "3day"],
                      "description": "today=当日概要+三日预报；hourly=逐小时；3day=三日预报"},
        },
    },
    handler=_handler,
    timeout_s=5.0,
    retries=1,
    cache_ttl_s=3600,
    cache_key="weather:{city}:{scope}",
    produces_card="weather",
    fallback_text="天气数据暂时不可用（数据源未就绪），无法给出基于天气的具体建议，请如实告知用户。",
))


__all__ = ["registry", "ProviderError"]
