"""find_restaurants 工具：定位 → 附近营业中餐饮 → 餐厅卡（规则版，无需模型）。"""
from __future__ import annotations

from datetime import datetime

from ..cards.envelope import envelope
from ..providers.base import ProviderError
from ..providers.registry import get_provider
from .registry import ToolSpec, registry

_NOTE = "信息来自第三方数据源，营业状态可能变化，出行前建议电话确认。"


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services.profile_service import get_user_city

    cfg = get_config()
    user_id = cfg.user_id
    city = (args.get("city") or "").strip() or get_user_city(cfg.user_id)
    cuisine = (args.get("cuisine") or "").strip() or None
    keep_closed = bool(args.get("include_closed"))

    places = get_provider("places")
    try:
        rows = await places.search_restaurants(city, cuisine=cuisine, limit=10)
    except ProviderError:
        rows = []
    now_hm = datetime.now().strftime("%H:%M")

    # B4 反馈闭环：用户点过 👎 的店过滤掉
    try:
        from ...models.db import get_session, get_config as _gcfg
        from ...models.tables import CardFeedback
        _cfg = _gcfg()
        with get_session() as s:
            disliked = {fb.ref_name for fb in s.query(CardFeedback)
                        .filter(CardFeedback.user_id == _cfg.user_id,
                                CardFeedback.card_type == "restaurant",
                                CardFeedback.verdict == "down").all()}
        if disliked:
            rows = [r for r in rows if r["name"] not in disliked]
    except Exception:  # noqa: BLE001 反馈过滤失败不影响主流程
        pass
    open_rows = [r for r in rows if r["open_status"] != "closed"]
    shown = open_rows if not keep_closed else rows
    # 优先营业中；即将打烊排后；closed（若显式要求）最后并明确标注；
    # unknown（真实数据源无营业时间）按营业中处理但排同档末位
    rank = {"open": 0, "closing_soon": 1, "unknown": 2, "closed": 3}
    shown = sorted(shown, key=lambda r: (rank[r["open_status"]], r["distance_m"]))[:6]
    for r in shown:
        # Provider 已给出真实导航链接（高德）则保留；mock 才注入示例链接
        if not r.get("nav_url"):
            r["nav_url"] = f"https://navi.example.local/?to={r['name']}&city={city}"

    payload = {
        "city": city,
        "queried_at": now_hm,
        "note": _NOTE,
        "restaurants": shown,
        "_data_source": cfg.get("providers.places.mode", "mock"),
    }

    lines = []
    if not shown:
        lines.append(f"{city} 附近暂时没有营业中的餐饮（{cuisine or '全部菜系'}），"
                     "可能太晚了，要不要自己做？可以说\"今晚吃什么\"给你菜谱。")
    else:
        lines.append(f"{city} 附近{cuisine or ''}餐饮 {len(shown)} 家"
                     f"（截至 {now_hm}，{_NOTE}）：")
        for r in shown:
            mark = {"open": "🟢", "closing_soon": "🟡", "closed": "🔴",
                    "unknown": "⚪"}[r["open_status"]]
            delivery = "可外卖" if r.get("delivery") else "堂食"
            lines.append(f"- {mark} {r['name']}（{r['cuisine']}）：{r['distance_m']}m / "
                         f"{r['rating']} 分 / 人均 ¥{r['avg_price']} / {delivery} / "
                         f"{r['open_status_text']}（{r['hours_text']}）")
    return "\n".join(lines), payload


registry.register(ToolSpec(
    name="find_restaurants",
    description="检索附近餐饮商户并判定当前营业状态（营业中/即将打烊/已打烊），"
                "返回餐厅卡。涉及'出去吃/附近餐厅/点外卖/哪家店还开着'类问题必须调用。",
    module="m4_food",
    input_schema={
        "type": "object",
        "properties": {
            "cuisine": {"type": "string",
                         "description": "菜系偏好，如 川菜/粤式烧腊；不确定留空"},
            "city": {"type": "string", "description": "留空使用当前城市"},
            "include_closed": {"type": "boolean",
                                "description": "是否包含已打烊商户（默认不包含）"},
        },
    },
    handler=_handler,
    timeout_s=10.0,
    retries=1,
    cache_ttl_s=0,     # 营业状态随时间变化，不缓存结果
    produces_card="restaurant",
    fallback_text="附近餐厅检索暂时不可用，请稍后再试。",
))
