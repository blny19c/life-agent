"""工作日 / 节假日判断。

周末本地计算；法定节假日用 fixtures/holidays_2026.json 本地表（mock 优先，
上公网/第 6 批可换真实节假日 API——走 Provider 抽象，本文件即接口位）。
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _holiday_table() -> dict[str, str]:
    path = Path(__file__).resolve().parent.parent.parent / "fixtures" / "holidays_2026.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def day_info(d: date | None = None) -> dict:
    """返回 {type: workday|weekend|holiday, name: str|None}。"""
    d = d or date.today()
    table = _holiday_table()
    iso = d.isoformat()
    if iso in table:
        return {"type": "holiday", "name": table[iso]}
    if d.weekday() >= 5:
        return {"type": "weekend", "name": None}
    return {"type": "workday", "name": None}


def day_label(d: date | None = None) -> str:
    info = day_info(d)
    if info["type"] == "holiday":
        return f"{info['name']}（法定节假日）"
    if info["type"] == "weekend":
        return "周末"
    return "工作日"
