"""第 4 批回归测试：M5 日程导入解析 / 时间轴规划 / 出发倒推 / 天气联动 / 行程卡。"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os
# 回归测试固定走 mock：不随全局 real 模式波动（真实源验证走 test_real_providers.py）
_os.environ["LIFE_AGENT_PROVIDERS__WEATHER__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__PLACES__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__DISTANCE__MODE"] = "mock"

from app.main import create_app  # noqa: E402,F401
from app.models.db import init_db  # noqa: E402

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL"), name, detail if not cond else "")


init_db()

# ---------------------------------------------------------------- 文本解析
from app.services import schedule_service  # noqa: E402

events, errors = schedule_service.parse_text(
    "14:00-15:30 和客户开会 在会议室A\n明天 9点 去健身房练背\n乱七八糟没有时间")
check("文本解析 2 条", len(events) == 2 and len(errors) == 1, str(errors))
e1 = events[0]
check("时间段解析", e1["starts_at"].strftime("%H:%M") == "14:00"
      and e1["ends_at"].strftime("%H:%M") == "15:30")
check("地点提取", e1["location"] == "会议室A", str(e1))
check("重要事件识别（客户→3）", e1["importance"] == 3)
check("明天日期", events[1]["starts_at"].date() == date.today() + timedelta(days=1))
check("标题清理", events[1]["title"] == "健身房练背", events[1]["title"])

# ---------------------------------------------------------------- ics 解析
ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20261105T060000Z
DTEND:20261105T070000Z
SUMMARY:跨时区会议
LOCATION:线上
END:VEVENT
BEGIN:VEVENT
DTSTART;TZID=Asia/Shanghai:20261106T100000
SUMMARY:本地事件
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20261107
SUMMARY:全天事项
END:VEVENT
BEGIN:VEVENT
SUMMARY:没有开始时间
END:VEVENT
END:VCALENDAR"""
events, errors = schedule_service.parse_ics(ICS)
check("ics 解析 3 条 + 1 错误", len(events) == 3 and len(errors) == 1)
check("UTC+8 转换", events[0]["starts_at"].strftime("%H:%M") == "14:00")
check("TZID 本地时间", events[1]["starts_at"].strftime("%H:%M") == "10:00")
check("全天事件", events[2]["starts_at"].strftime("%H:%M") == "00:00")

# ---------------------------------------------------------------- CSV 解析
CSV = """标题,开始,结束,地点,重要程度
周报,2026-11-02 10:00,2026-11-02 11:00,会议室B,3
坏时间行,2026/13/99,,,
下午茶,11-02 15:00,,,1"""
events, errors = schedule_service.parse_csv(CSV)
check("csv 解析 2 条 + 1 跳过", len(events) == 2 and len(errors) == 1, str(errors))
check("csv 完整行", events[0]["title"] == "周报" and events[0]["importance"] == 3
      and events[0]["location"] == "会议室B")
check("csv 无年份补当年", events[1]["starts_at"].year == date.today().year)

# ---------------------------------------------------------------- CRUD 与导入入库
from app.config import get_config  # noqa: E402
cfg = get_config()
uid = cfg.user_id
n0 = len(schedule_service.list_events(date.today(), uid))
aid = schedule_service.add_event("测试-见客户", datetime.now().replace(hour=16, minute=0, second=0, microsecond=0),
                                 location="公司会议室", importance=3, source="manual")["id"]
check("add_event 落库", len(schedule_service.list_events(date.today(), uid)) == n0 + 1)
check("needs_travel 随地点", any(e["id"] == aid and e["needs_travel"]
                               for e in schedule_service.list_events(date.today(), uid)))
n_imp = schedule_service.import_events(
    [{"title": "导入测试", "starts_at": datetime.now().replace(hour=18, minute=0, second=0, microsecond=0)}],
    source="text")
check("import_events 入库", n_imp == 1)

# ---------------------------------------------------------------- 距离 Provider
from app.core.providers.registry import get_provider  # noqa: E402
from app.core.providers.distance.base import mock_distance_km, MODE_TABLE  # noqa: E402

import asyncio  # noqa: E402
import app.core.providers.distance.base as dist_base  # noqa: E402
check("距离确定性", mock_distance_km("家", "公司") == mock_distance_km("公司", "家"))
_orig_md = dist_base.mock_distance_km
dist_base.mock_distance_km = lambda a, b: 2.0      # 打桩：2km 短距离
est = asyncio.run(get_provider("distance").estimate("家", "公司"))
modes = [r["mode"] for r in est]
check("短距离含步行/骑行", "步行" in modes and "骑行" in modes, str(modes))
check("短距离 2km 步行约 31 分钟（按耗时排最后）",
      any(r["mode"] == "步行" and r["minutes"] == 30 for r in est),
      str(est))
dist_base.mock_distance_km = lambda a, b: 12.0     # 打桩：12km 远距离
est_far = asyncio.run(get_provider("distance").estimate("家", "萧山机场远端"))
check("远距离排除步行/骑行", "步行" not in [r["mode"] for r in est_far]
      and "骑行" not in [r["mode"] for r in est_far])
dist_base.mock_distance_km = _orig_md  # 恢复
check("耗时升序", [r["minutes"] for r in est] == sorted(r["minutes"] for r in est))

# ---------------------------------------------------------------- 规划器
from app.core.tools.planner import build_timeline, build_departures, weather_flags  # noqa: E402

now = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
evs = [
    {"title": "晨会", "starts_at": now.replace(hour=9).isoformat(timespec="minutes"),
     "ends_at": now.replace(hour=9, minute=30).isoformat(timespec="minutes"),
     "location": None, "needs_travel": False, "importance": 2},
    {"title": "见客户", "starts_at": now.replace(hour=16).isoformat(timespec="minutes"),
     "ends_at": now.replace(hour=17).isoformat(timespec="minutes"),
     "location": "客户公司", "needs_travel": True, "importance": 3},
]
tl = build_timeline(evs, now)
kinds = [t["kind"] for t in tl]
check("时间轴含事件+餐+缓冲", "event" in kinds and "meal" in kinds and "buffer" in kinds, str(kinds))
check("午餐已排（10 点后窗口空闲）", any(t["kind"] == "meal" and t["title"] == "午餐" for t in tl))
check("早餐已过点不排", not any(t["title"] == "早餐" for t in tl))

wf = weather_flags({"current": {"precip_prob_pct": 70, "condition": "小雨",
                                 "feels_like_c": 20, "wind_kph": 12}})
check("雨天禁步行骑行自驾", set(wf[0]) == {"步行", "骑行", "自驾"}, str(wf[0]))
check("雨天有原因文案", "降水" in wf[1])

dist_rows = {"客户公司": [{"mode": "打车", "distance_km": 5.0, "minutes": 15, "cost_yuan": 23.5, "note": ""},
                        {"mode": "骑行", "distance_km": 5.0, "minutes": 29, "cost_yuan": 1.5, "note": ""}]}
dep = build_departures(evs, dist_rows, ["步行", "骑行", "自驾"])
check("出发建议生成", len(dep) == 1)
d = dep[0]
check("推荐打车（雨天）", d["options"][0]["mode"] == "打车" and d["options"][0]["recommended"])
check("骑行标注不推荐", any(o["mode"] == "骑行" and not o["recommended"] for o in d["options"]))
start_dt = datetime.fromisoformat(evs[1]["starts_at"])
sg = datetime.strptime(d["suggested_departure"], "%H:%M")
diff_min = (start_dt.hour * 60 + start_dt.minute) - (sg.hour * 60 + sg.minute)
check("出发=开始-路程-缓冲30", diff_min == 15 + 30,
      f"{d['suggested_departure']} vs {start_dt.strftime('%H:%M')} diff={diff_min}")

# ---------------------------------------------------------------- 工具注册 + 行程卡
from app.core.tools.registry import registry  # noqa: E402
import app.core.tools.schedule_tool  # noqa: E402,F401
import app.core.tools.schedule_add_tool  # noqa: E402,F401
from app.core.cards.envelope import validate_payload  # noqa: E402

check("m5_schedule 开关已开", cfg.get("modules.m5_schedule") is True)
check("工具已注册", registry.get("plan_today_timeline").module == "m5_schedule"
      and registry.get("add_schedule_event").module == "m5_schedule")

r = asyncio.run(registry.execute("plan_today_timeline", "{}"))
check("行程工具成功", r.ok, r.error_kind or "")
check("行程卡 schema 通过", validate_payload("itinerary", r.card["payload"]) == [])
check("卡片含天气联动说明", bool(r.card["payload"]["weather_note"]))

r2 = asyncio.run(registry.execute("add_schedule_event",
                                  '{"text": "今晚 21:00 去游泳馆游泳 在游泳馆"}'))
check("加日程工具成功", r2.ok and "已添加" in r2.summary_for_llm, r2.error_kind or "")
with_del = schedule_service.list_events(date.today(), uid)
check("新日程已入库", any(e["title"] == "游泳馆游泳" for e in with_del))

# 清理测试数据
for e in schedule_service.list_events(date.today(), uid):
    if e["title"] in ("测试-见客户", "导入测试") or "游泳" in e["title"]:
        schedule_service.delete_event(e["id"], uid)
check("清理完成", len(schedule_service.list_events(date.today(), uid)) == n0)

print(f"\n==== {len(PASS)} passed, {len(FAIL)} failed ====")
sys.exit(1 if FAIL else 0)
