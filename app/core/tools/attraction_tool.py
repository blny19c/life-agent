"""find_attractions 工具：附近公园/景点 → 景点卡（评分/门票/开放时间/距离）。"""
from __future__ import annotations

from datetime import datetime

from ..cards.envelope import envelope
from ..providers.base import ProviderError, ProviderNotConfigured
from ..providers.registry import get_provider
from .registry import ToolSpec, registry

_NOTE = "信息来自第三方数据源，开放情况可能变化，出行前建议电话或官方渠道确认。"


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services.profile_service import get_user_city

    cfg = get_config()
    city = (args.get("city") or "").strip() or get_user_city(cfg.user_id)
    keywords = (args.get("keywords") or "").strip() or None

    places = get_provider("places")
    if not hasattr(places, "search_pois"):
        raise ProviderNotConfigured(
            "景点检索需要真实数据源：请到设置页把数据源切换到 real 模式（已配置高德 Key）。")
    # 组合检索（0.7.1）：意图拆解多关键词（公园/旅游景点/广场）+ 全城关键字路 + 腾讯双源
    queries = ([{"types": "110000", "keywords": keywords}]
               if keywords else
               [{"types": "110000", "keywords": "公园"},
                {"types": "110000", "keywords": "旅游景点"},
                {"types": "110000", "keywords": "广场"}])
    try:
        rows = await places.search_pois_multi(city, queries, limit=10)
    except ProviderError:
        rows = []
    now_hm = datetime.now().strftime("%H:%M")

    rank = {"open": 0, "closing_soon": 1, "unknown": 2, "closed": 3}
    shown = sorted(rows, key=lambda r: (rank.get(r["open_status"], 2), r["distance_m"]))[:6]

    payload = {
        "city": city,
        "queried_at": now_hm,
        "note": _NOTE,
        "attractions": shown,
        "_data_source": cfg.get("providers.places.mode", "mock"),
    }

    lines = []
    if not shown:
        lines.append(f"{city} 附近暂时没有找到公园/景点（{keywords or '全部'}）。")
    else:
        lines.append(f"{city} 附近公园/景点 {len(shown)} 个"
                     f"（截至 {now_hm}，{_NOTE}）：")
        for r in shown:
            mark = {"open": "🟢", "closing_soon": "🟡", "closed": "🔴",
                    "unknown": "⚪"}[r["open_status"]]
            rating = f"{r['rating']} 分 / " if r["rating"] else ""
            ticket = f"门票约 ¥{r['avg_price']} / " if r["avg_price"] else "免费或未提供门票 / "
            hours = r["hours_text"] if r["hours_text"] != "数据源未提供" else "开放时间未提供"
            lines.append(f"- {mark} {r['name']}：{r['distance_m']}m / "
                         f"{rating}{ticket}{hours}")
    return "\n".join(lines), payload


registry.register(ToolSpec(
    name="find_attractions",
    description="检索附近公园/景点/旅游景点，返回景点卡（评分/门票/开放时间/距离/导航）。"
                "涉及'去哪玩/附近有什么公园/景点/周末去哪逛'类问题必须调用。",
    module="m2_environment",
    input_schema={
        "type": "object",
        "properties": {
            "keywords": {"type": "string",
                          "description": "景点偏好，如 公园/爬山/博物馆；不确定留空"},
            "city": {"type": "string", "description": "留空使用当前城市"},
        },
    },
    handler=_handler,
    timeout_s=15.0,
    retries=1,
    cache_ttl_s=0,
    produces_card="attraction",
    fallback_text="景点检索暂时不可用，请稍后再试。",
))
