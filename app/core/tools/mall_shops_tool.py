"""mall_shops 工具：按商场查询内部店铺（高德父子 POI，v5 children 二级查询）。

数据边界：高德仅对大型商场提供 children 子 POI；小店/新商场可能为空——如实提示。
v5 深度数据已被清空：内部店铺只有名称/分类/位置，无评分与营业时间，不冒充已知。
"""
from __future__ import annotations

from datetime import datetime

import httpx

from ..cards.envelope import envelope
from ..providers.base import ProviderError, ProviderNotConfigured
from ..providers.registry import get_provider
from .registry import ToolSpec, registry


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services.profile_service import get_user_city

    cfg = get_config()
    city = (args.get("city") or "").strip() or get_user_city(cfg.user_id)
    mall_id = (args.get("mall_id") or "").strip()
    mall_name = (args.get("mall_name") or "").strip()

    if not mall_id:
        # 未给 id：先用关键字搜商场拿 id（消耗 1 次配额）
        places = get_provider("places")
        if not hasattr(places, "search_pois"):
            raise ProviderNotConfigured("商场内部店铺检索需要真实数据源（real 模式）。")
        rows = await places.search_pois(city, types="060100",
                                        keywords=mall_name or "购物中心 商场", limit=1)
        if not rows or not rows[0].get("id"):
            raise ProviderError(f"没找到{f'「{mall_name}」' if mall_name else '匹配的商场'}，"
                                "请先确认商场名称。")
        mall_id = rows[0]["id"]
        mall_name = mall_name or rows[0]["name"]

    places = get_provider("places")
    if not hasattr(places, "_key"):
        raise ProviderNotConfigured("商场内部店铺检索需要真实数据源（real 模式）。")
    key = places._key()
    r = httpx.get("https://restapi.amap.com/v5/place/detail",
                  params={"key": key, "id": mall_id,
                          "show_fields": "children,biz_ext"},
                  timeout=15)
    data = r.json()
    if data.get("status") != "1":
        raise ProviderError(f"高德详情查询失败：{data.get('info')}")
    poi = (data.get("pois") or [{}])[0]
    children = poi.get("children") or []
    mall_name = mall_name or poi.get("name") or "该商场"

    shops = []
    for c in children:
        shops.append({
            "name": c.get("name", ""),
            "category": (c.get("type") or "").split(";")[-1] if c.get("type") else "",
            "location": c.get("location") or "",
        })

    now_hm = datetime.now().strftime("%H:%M")
    payload = {
        "city": city,
        "queried_at": now_hm,
        "mall_name": mall_name,
        "note": ("内部店铺来自高德室内 POI，仅覆盖大型商场；"
                 "店铺级评分/营业时间数据源未提供。"),
        "shops": shops,
        "_data_source": "real",
    }

    lines = []
    if not shops:
        lines.append(f"高德数据里「{mall_name}」暂无内部店铺明细"
                     "（小型商场通常没有录入），建议直接导航过去逛。")
    else:
        lines.append(f"「{mall_name}」内部店铺 {len(shops)} 家（高德室内 POI，{now_hm} 查询）：")
        for s in shops[:15]:
            cat = f"（{s['category']}）" if s["category"] else ""
            lines.append(f"- {s['name']}{cat}")
        if len(shops) > 15:
            lines.append(f"…共 {len(shops)} 家，卡片可查看全部")
    return "\n".join(lines), payload


registry.register(ToolSpec(
    name="mall_shops",
    description="查询某个商场内部的店铺列表（高德室内 POI，仅大型商场有数据）。"
                "涉及'XX商场里有什么店/里面能买到什么'类问题必须调用，"
                "mall_id 优先传 find_malls 返回的商场 id；没传 id 时用 mall_name 关键字检索。",
    module="m4_food",
    input_schema={
        "type": "object",
        "properties": {
            "mall_id": {"type": "string",
                         "description": "商场 POI id（find_malls 返回）；优先使用"},
            "mall_name": {"type": "string",
                           "description": "商场名称关键字；未提供 mall_id 时必填"},
            "city": {"type": "string", "description": "留空使用当前城市"},
        },
    },
    handler=_handler,
    timeout_s=15.0,
    retries=1,
    cache_ttl_s=600,
    cache_key="amap:children:{mall_id}:{mall_name}",
    produces_card="mall",
    fallback_text="商场内部店铺检索暂时不可用，请稍后再试。",
))
