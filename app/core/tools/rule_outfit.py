"""规则版穿搭生成器：无模型/模型失败时的确定性兜底（degraded 数据源）。

温度分档只依赖天气数值，保证与天气卡严格一致。
"""
from __future__ import annotations

_OUTFIT_BY_TEMP = [
    # (temp_upper, conservative, recommended, adventurous, temp_fit)
    (5, {"top": "加绒保暖内衣+厚毛衣", "outer": "长款羽绒服", "bottom": "加绒裤", "shoes": "雪地靴", "accessories": ["围巾", "手套"]},
        {"top": "厚毛衣", "outer": "羽绒服", "bottom": "厚牛仔裤", "shoes": "保暖运动鞋", "accessories": ["围巾"]},
        {"top": "卫衣", "outer": "厚夹克", "bottom": "牛仔裤", "shoes": "运动鞋", "accessories": []}, "适合体感 0℃ 以下"),
    (12, {"top": "长袖打底+毛衣", "outer": "厚大衣", "bottom": "厚休闲裤", "shoes": "皮鞋", "accessories": ["围巾"]},
         {"top": "长袖T恤", "outer": "风衣或大衣", "bottom": "直筒裤", "shoes": "休闲皮鞋", "accessories": []},
         {"top": "长袖衬衫", "outer": "夹克", "bottom": "牛仔裤", "shoes": "帆布鞋", "accessories": []}, "适合体感 5–12℃"),
    (18, {"top": "长袖T恤", "outer": "中厚风衣", "bottom": "深色直筒裤", "shoes": "休闲皮鞋", "accessories": ["薄围巾"]},
         {"top": "衬衫", "outer": "针织开衫", "bottom": "卡其休闲裤", "shoes": "小白鞋", "accessories": []},
         {"top": "条纹长袖", "outer": "无", "bottom": "牛仔裤", "shoes": "帆布鞋", "accessories": []}, "适合体感 12–18℃"),
    (24, {"top": "薄长袖", "outer": "薄外套", "bottom": "休闲裤", "shoes": "运动鞋", "accessories": []},
         {"top": "长袖衬衫", "outer": "无", "bottom": "休闲裤", "shoes": "板鞋", "accessories": []},
         {"top": "短袖", "outer": "无", "bottom": "九分裤", "shoes": "帆布鞋", "accessories": []}, "适合体感 18–24℃"),
    (30, {"top": "短袖", "outer": "防晒衣", "bottom": "薄长裤", "shoes": "透气运动鞋", "accessories": ["遮阳帽"]},
         {"top": "短袖", "outer": "无", "bottom": "休闲裤", "shoes": "运动鞋", "accessories": []},
         {"top": "速干短袖", "outer": "无", "bottom": "短裤", "shoes": "凉鞋", "accessories": []}, "适合体感 24–30℃"),
    (99, {"top": "速干短袖", "outer": "防晒衣", "bottom": "短裤", "shoes": "凉鞋", "accessories": ["遮阳帽", "小风扇"]},
         {"top": "短袖", "outer": "无", "bottom": "短裤", "shoes": "凉鞋", "accessories": ["遮阳帽"]},
         {"top": "背心", "outer": "无", "bottom": "短裤", "shoes": "拖鞋", "accessories": []}, "适合体感 30℃ 以上"),
]


def _reminders(cur: dict) -> list[dict]:
    out = []
    precip = cur.get("precip_prob_pct", 0)
    if precip >= 50:
        out.append({"kind": "umbrella", "text": f"降水概率 {precip}%，出门带伞"})
    uv = cur.get("uv_index", 0)
    if uv >= 6:
        out.append({"kind": "sunscreen", "text": f"紫外线 UV {uv}，注意防晒"})
    wind = cur.get("wind_kph", 0)
    if wind >= 25:
        out.append({"kind": "wind", "text": f"风速 {wind} km/h，防风保暖"})
    temp = cur.get("temp_c", 99)
    feels = cur.get("feels_like_c", temp)
    if feels <= 5 or temp <= 5:
        out.append({"kind": "cold", "text": f"体感仅 {feels}℃，注意防寒"})
    return out


def rule_based_outfit(weather: dict, occasion: str = "日常通勤") -> dict:
    """从归一化天气数据生成三档穿搭（与天气卡数值严格一致）。"""
    cur = weather.get("current") or {}
    feels = cur.get("feels_like_c", cur.get("temp_c", 15))
    daily = (weather.get("daily_3d") or [{}])[0]
    low, high = daily.get("low_c"), daily.get("high_c")
    for upper, cons, reco, adven, temp_fit in _OUTFIT_BY_TEMP:
        if feels <= upper:
            break
    tier = lambda items, reason: {"items": items, "reason": reason, "temp_fit": temp_fit}
    return {
        "city": weather.get("city", ""),
        "weather_brief": {
            "temp_range_c": [low, high] if low is not None else [cur.get("temp_c")] * 2,
            "feels_like_c": feels,
            "condition": cur.get("condition", ""),
            "precip_prob_pct": cur.get("precip_prob_pct", 0),
            "wind_kph": cur.get("wind_kph", 0),
        },
        "occasion": occasion,
        "tiers": {
            "conservative": tier(cons, f"体感 {feels}℃，多备一层最稳妥"),
            "recommended": tier(reco, f"体感 {feels}℃ 的平衡选择"),
            "adventurous": tier(adven, "少穿一层的大胆选项，怕冷勿选"),
        },
        "reminders": _reminders(cur),
    }
