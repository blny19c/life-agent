"""今日时间轴规划 + 出发时间倒推（纯计算，无模型依赖）。

时间轴：日程 + 三餐窗口（空闲才插入）+ 机动缓冲（空闲 ≥60 分钟插一段）。
出发倒推：事件时间 − 路程耗时 − 缓冲（重要 3 → 30 分钟，否则 15 分钟）。
天气联动：有雨 → 打车优先；≥33℃ 或大风 ≥25kph → 步行/骑行降权。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

MEAL_WINDOWS = {
    "早餐": (7 * 60, 8 * 60 + 30),
    "午餐": (11 * 60 + 30, 13 * 60),
    "晚餐": (17 * 60 + 30, 19 * 60),
}
DEFAULT_BUFFER_MIN = 15
IMPORTANT_BUFFER_MIN = 30
BUSY_THRESHOLD_MIN = 45   # 吃饭/事件占用视为忙碌的时间窗


def _busy_intervals(events: list[dict]) -> list[tuple[int, int]]:
    out = []
    for e in events:
        s = datetime.fromisoformat(e["starts_at"])
        end = datetime.fromisoformat(e["ends_at"]) if e.get("ends_at") else s + timedelta(hours=1)
        out.append((s.hour * 60 + s.minute, end.hour * 60 + end.minute))
    return out


def _free(intervals: list[tuple[int, int]], ws: int, we: int) -> bool:
    return all(we <= s or e <= ws for s, e in intervals)


def build_timeline(events: list[dict], now: datetime) -> list[dict]:
    """events 已按时间排序。插入三餐与机动缓冲（只看今天还没过去的窗口）。"""
    busy = _busy_intervals(events)
    timeline = []
    for e in events:
        s = datetime.fromisoformat(e["starts_at"])
        timeline.append({"time": s.strftime("%H:%M"), "kind": "event",
                         "title": e["title"], "location": e.get("location"),
                         "importance": e.get("importance", 2)})

    for meal, (ws, we) in MEAL_WINDOWS.items():
        if ws < now.hour * 60 + now.minute:
            continue  # 已过点的饭不排
        if _free(busy, ws, we):
            timeline.append({"time": f"{ws // 60:02d}:{ws % 60:02d}", "kind": "meal",
                             "title": meal, "location": None, "importance": 1})

    # 事件之间的空闲 ≥60 分钟插机动缓冲（零点起始的整夜空档不算，避免未来日期出现 00:00 缓冲）
    occupied = sorted(busy)
    gaps = []
    prev_end = now.hour * 60 + now.minute
    for s, e in occupied:
        if s - prev_end >= 60 and prev_end >= 360:
            gaps.append((prev_end, s))
        prev_end = max(prev_end, e)
    for gs, ge in gaps:
        timeline.append({"time": f"{gs // 60:02d}:{gs % 60:02d}", "kind": "buffer",
                         "title": "机动 / 休息", "location": None, "importance": 1})

    timeline.sort(key=lambda x: x["time"])
    return timeline


def weather_flags(weather: dict) -> tuple[list[str], str]:
    """返回 (不建议的方式, 原因文案)。"""
    cur = weather.get("current") or {}
    bad_modes, reasons = [], []
    if (cur.get("precip_prob_pct") or 0) >= 50 or "雨" in (cur.get("condition") or ""):
        bad_modes += ["步行", "骑行", "自驾"]
        reasons.append("今天降水概率较高，优先打车/公交/地铁，出门带伞")
    if (cur.get("feels_like_c") or 0) >= 33:
        bad_modes += ["步行", "骑行"]
        reasons.append("体感温度偏高，避免长时间户外步行/骑行")
    if (cur.get("wind_kph") or 0) >= 25:
        bad_modes += ["骑行"]
        reasons.append("风较大，骑行不稳，建议公共交通或打车")
    return bad_modes, "；".join(reasons)


def build_departures(events: list[dict], distance_rows: dict[str, list[dict]],
                     bad_modes: list[str],
                     pref_mode: str | None = None) -> list[dict]:
    """distance_rows: {event_key: estimate rows}；只对 needs_travel 的事件。

    pref_mode: 用户通勤方式偏好（档案 commute 字段），命中时该方式优先推荐。
    """
    out = []
    for e in events:
        if not e.get("needs_travel") or not e.get("location"):
            continue
        s = datetime.fromisoformat(e["starts_at"])
        rows = distance_rows.get(e["location"]) or []
        options = []
        best = None
        for r in rows:
            # 推荐优先级：天气排除 > 用户通勤偏好 > 最快。
            # recommended 语义 = 天气允许（保持不变）；preferred = 偏好命中单独标注。
            preferred = bool(pref_mode) and r["mode"] == pref_mode \
                and r["mode"] not in bad_modes
            recommended = (r["mode"] not in bad_modes)
            if recommended and best is None:
                best = r["mode"]
            options.append({**r, "recommended": recommended, "preferred": preferred,
                            "note": r.get("note") or ("天气原因不推荐" if r["mode"] in bad_modes else "")})
        # 缓冲：重要事件 30 分钟，否则 15
        buf = IMPORTANT_BUFFER_MIN if e.get("importance", 2) >= 3 else DEFAULT_BUFFER_MIN
        # 推荐方式 = 偏好命中优先，否则首个天气允许且最快
        best_row = next((o for o in options if o.get("preferred")), None) \
            or next((o for o in options if o["recommended"]), None)
        if best_row is None and options:
            best_row = options[0]
        depart = s - timedelta(minutes=(best_row["minutes"] if best_row else 15) + buf)
        out.append({
            "event_title": e["title"],
            "starts_at": s.strftime("%H:%M"),
            "suggested_departure": depart.strftime("%H:%M"),
            "buffer_minutes": buf,
            "options": options,
        })
    return out
