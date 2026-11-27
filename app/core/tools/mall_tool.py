"""find_malls 工具：附近商场/购物中心 → 商场卡。

v3 + extensions=all 提供商场本体的评分/营业时间；内部店铺走 mall_shops 工具
（v5 children 二级查询），二者分离便于用户按需消耗配额。
"""
from __future__ import annotations

from datetime import datetime

from ..cards.envelope import envelope
from ..providers.base import ProviderError, ProviderNotConfigured
from ..providers.registry import get_provider
from .registry import ToolSpec, registry

_NOTE = "信息来自第三方数据源，营业状态可能变化，出行前建议电话确认。"


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services.profile_service import get_user_city

    cfg = get_config()
    city = (args.get("city") or "").strip() or get_user_city(cfg.user_id)
    keywords = (args.get("keywords") or "").strip() or None

    places = get_provider("places")
    if not hasattr(places, "search_pois"):
        raise ProviderNotConfigured(
            "商场检索需要真实数据源：请到设置页把数据源切换到 real 模式（已配置高德 Key）。")
    # 组合检索（0.7.1）：多关键词 + 全城关键字路 + 腾讯双源（若配置）
    queries = ([{"types": "060100", "keywords": keywords}]
               if keywords else
               [{"types": "060100", "keywords": "购物中心"},
                {"types": "060100", "keywords": "商场"}])
    try:
        rows = await places.search_pois_multi(city, queries, limit=10)
    except ProviderError:
        rows = []
    now_hm = datetime.now().strftime("%H:%M")

    rank = {"open": 0, "closing_soon": 1, "unknown": 2, "closed": 3}
    shown = rows[:6]
    for r in shown:
        if not r.get("nav_url"):
            r["nav_url"] = f"https://navi.example.local/?to={r['name']}&city={city}"

    payload = {
        "city": city,
        "queried_at": now_hm,
        "note": _NOTE + " 商场内部店铺请通过 mall_shops 工具按商场查询。",
        "malls": shown,
        "_data_source": cfg.get("providers.places.mode", "mock"),
    }

    lines = []
    if not shown:
        lines.append(f"{city} 附近暂时没有找到购物中心（{keywords or '全部'}）。")
    else:
        lines.append(f"{city} 附近购物中心 {len(shown)} 家"
                     f"（截至 {now_hm}，{_NOTE}）：")
        for r in shown:
            mark = {"open": "🟢", "closing_soon": "🟡", "closed": "🔴",
                    "unknown": "⚪"}[r["open_status"]]
            rating = f"{r['rating']} 分 / " if r["rating"] else ""
            lines.append(f"- {mark} {r['name']}：{r['distance_m']}m / "
                         f"{rating}{r['open_status_text']}（{r['hours_text']}）")
        lines.append("想看某个商场里有什么店，可以说\"中山万象城里有什么店\"。")
    return "\n".join(lines), payload


registry.register(ToolSpec(
    name="find_malls",
    description="检索附近商场/购物中心，返回商场卡（评分/营业时间/距离/导航）。"
                "涉及'逛商场/去哪里购物/商场里有什么/买衣服去哪'类问题必须调用。"
                "查询某个商场内部的店铺用 mall_shops 工具。",
    module="m4_food",
    input_schema={
        "type": "object",
        "properties": {
            "keywords": {"type": "string",
                          "description": "购物偏好，如 万达/奥特莱斯；不确定留空"},
            "city": {"type": "string", "description": "留空使用当前城市"},
        },
    },
    handler=_handler,
    timeout_s=15.0,
    retries=1,
    cache_ttl_s=0,
    produces_card="mall",
    fallback_text="商场检索暂时不可用，请稍后再试。",
))
