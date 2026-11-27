"""真实数据源验证脚本（0.6.0：和风天气 + 高德地图）。

用法：先在 .env 里填好 LIFE_AGENT_QWEATHER_KEY / LIFE_AGENT_AMAP_KEY，
并把 config/default.yaml 对应 mode 改为 real，然后运行本脚本。
没有 Key 时自动跳过（不报错）。
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app  # noqa: E402,F401
from app.models.db import init_db  # noqa: E402

PASS = []
SKIP = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL"), name, detail if not cond else "")


def skip(name, detail=""):
    SKIP.append(name)
    print("SKIP", name, detail)


init_db()

from app.config import get_config  # noqa: E402
from app.core.providers.registry import get_provider  # noqa: E402
from app.core.providers.base import ProviderError  # noqa: E402

cfg = get_config()
uid = cfg.user_id
w_key = os.environ.get("LIFE_AGENT_QWEATHER_KEY", "").strip()
a_key = os.environ.get("LIFE_AGENT_AMAP_KEY", "").strip()
city = cfg.city

# ---------------------------------------------------------------- 和风天气
if not w_key:
    skip("和风天气（未配置 LIFE_AGENT_QWEATHER_KEY）")
else:
    from app.core.providers.weather.base import RealWeatherProvider
    wp = RealWeatherProvider(cfg)
    try:
        data = asyncio.run(wp.get_weather(city, "today"))
        check("和风：实时字段完整", bool(data["current"]["temp_c"]) and
              bool(data["current"]["condition"]))
        check("和风：3 天预报且日期递增",
              len(data["daily_3d"]) == 3 and
              [d["date_offset"] for d in data["daily_3d"]] == [0, 1, 2])
        print("  实测样例：", data["current"]["condition"],
              data["current"]["temp_c"], "℃ |",
              "；".join(f"{d['condition']} {d['low_c']}~{d['high_c']}℃ 降水{d['precip_prob_pct']}%"
                        for d in data["daily_3d"]))
        check("和风：预警字段存在", isinstance(data.get("alerts"), list))
    except ProviderError as e:
        check("和风：请求成功", False, str(e))

# ---------------------------------------------------------------- 高德地图
if not a_key:
    skip("高德地图（未配置 LIFE_AGENT_AMAP_KEY）")
else:
    from app.core.providers.places.base import RealPlacesProvider
    from app.core.providers.distance.base import RealDistanceProvider
    pp = RealPlacesProvider(cfg)
    try:
        rows = asyncio.run(pp.search_restaurants(city, cuisine=None, limit=6))
        check("高德：周边搜索返回非空", len(rows) > 0, f"got {len(rows)}")
        if rows:
            r0 = rows[0]
            check("高德：字段归一化完整",
                  bool(r0["name"]) and r0["distance_m"] > 0 and
                  r0["open_status"] in ("open", "closing_soon", "closed", "unknown"))
            print("  实测样例：", "；".join(
                f"{r['name']}({r['distance_m']}m,{r['rating']}分)" for r in rows[:3]))
            check("高德：导航链接可用", bool(r0["nav_url"]))
    except ProviderError as e:
        check("高德：周边搜索", False, str(e))

    dp = RealDistanceProvider(cfg)
    try:
        est = asyncio.run(dp.estimate("家", f"{city}市政府"))  # 目的地与当前城市匹配
        check("高德：路径规划多模式", len(est) >= 2 and
              est == sorted(est, key=lambda x: x["minutes"]))
        print("  实测样例：", "；".join(
            f"{m['mode']} {m['minutes']}分钟 ¥{m['cost_yuan']}" for m in est))
    except ProviderError as e:
        check("高德：路径规划", False, str(e))

# ---------------------------------------------------------------- 汇总
print(f"\n==== {len(PASS)} passed, {len(FAIL)} failed, {len(SKIP)} skipped ====")
sys.exit(1 if FAIL else 0)
