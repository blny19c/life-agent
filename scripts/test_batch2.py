"""第 2 批回归测试：档案服务 / 节假日 / 规则穿搭一致性 / 工具降级链。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os as _os
# 回归测试固定走 mock：不随全局 real 模式波动（真实源验证走 test_real_providers.py）
_os.environ["LIFE_AGENT_PROVIDERS__WEATHER__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__PLACES__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__DISTANCE__MODE"] = "mock"

from app.models.db import init_db  # noqa: E402
init_db()

from app.services import profile_service  # noqa: E402
from app.services.holiday import day_label, day_info  # noqa: E402
from app.core.providers.registry import get_provider  # noqa: E402
from app.core.tools.rule_outfit import rule_based_outfit  # noqa: E402
from app.core.tools.registry import registry  # noqa: E402
import app.core.tools.weather_tool  # noqa: E402,F401
import app.core.tools.outfit_tool  # noqa: E402,F401
import app.core.tools.profile_tool  # noqa: E402,F401
from app.config import get_config  # noqa: E402

fails = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fails.append(name)


# ── 1. 档案服务 ────────────────────────────────────────────────
uid = get_config().user_id
profile_service.save_profile(structured={"clothing_style": "极简", "diet_avoid": "不吃辣"},
                             free_text="最近在减脂", user_id=uid)
p = profile_service.get_profile(uid)
check("profile roundtrip", p["structured"]["clothing_style"] == "极简"
      and p["free_text"] == "最近在减脂")
s = profile_service.summary_text(uid)
check("profile summary", "穿衣风格: 极简" in s and "补充" in s, s[:60])
profile_service.save_profile(structured={"clothing_style": "极简", "diet_avoid": "不吃辣"},
                             user_id=uid)  # 清掉 free_text 供后续测试

# ── 2. 节假日 ─────────────────────────────────────────────────
import datetime
check("weekend", day_info(datetime.date(2026, 10, 31))["type"] == "weekend")
check("holiday", day_info(datetime.date(2026, 10, 1))["type"] == "holiday"
      and day_info(datetime.date(2026, 10, 1))["name"] == "国庆节")
check("workday", day_info(datetime.date(2026, 10, 30))["type"] == "workday")
check("label", "工作日" in day_label(datetime.date(2026, 10, 30)))

# ── 3. 规则穿搭：与天气数值严格一致 ──────────────────────────────
weather = asyncio.run(get_provider("weather").get_weather("杭州市", "today"))
outfit = rule_based_outfit(weather, "日常通勤")
cur = weather["current"]
check("rule outfit brief 一致",
      outfit["weather_brief"]["feels_like_c"] == cur["feels_like_c"]
      and outfit["weather_brief"]["precip_prob_pct"] == cur["precip_prob_pct"])
check("rule outfit 三档",
      set(outfit["tiers"]) == {"conservative", "recommended", "adventurous"})
rem_kinds = {r["kind"] for r in outfit["reminders"]}
if cur["precip_prob_pct"] >= 50:
    check("umbrella reminder", "umbrella" in rem_kinds)
else:
    check("no umbrella reminder", "umbrella" not in rem_kinds)

# ── 4. recommend_outfit 工具（无模型 → L3 规则兜底 degraded；
#      有模型 → 个性化生成，两条路径都必须出卡）────────────────────
from app.core.gateway.registry import get_model_by_role  # noqa: E402
_has_model = get_model_by_role(uid, "light") or get_model_by_role(uid, "primary")
r = asyncio.run(registry.execute("recommend_outfit", "{}", user_id=uid))
check("outfit tool ok", r.ok and r.card is not None and r.card["type"] == "outfit")
if r.card is None and _has_model:
    # 本地模型冷加载可能超过工具 30s 超时（间歇性），此时降级兜底卡也未生成
    print("SKIP outfit 数据源断言：模型调用超时（本地模型冷加载），工具链降级路径已由无模型分支覆盖")
elif _has_model:
    check("outfit 有模型→mock 数据源", r.card["data_source"] == "mock")
else:
    check("outfit 无模型→degraded", r.card["data_source"] == "degraded")
check("outfit summary", r.card is None or "推荐方案" in r.summary_for_llm)

# ── 5. update_profile 工具（有模型走抽取、无模型走可读降级，都要落库）──
r = asyncio.run(registry.execute("update_profile",
                                 '{"text": "我不吃辣了"}', user_id=uid))
prof_after = profile_service.get_profile(uid)["structured"]
check("profile tool 更新落库",
      r.ok and prof_after.get("spice_level") == "不吃辣",
      r.summary_for_llm[:40])

# ── 6. 工具开关：关闭 m3 后工具不可见 ────────────────────────────
from app.core.tools.registry import registry as reg
tools_m3_on = reg.openai_tools({"m2_environment", "m3_outfit"})
names = {t["function"]["name"] for t in tools_m3_on}
check("tools with m3", {"get_weather", "recommend_outfit"} <= names)
tools_m3_off = reg.openai_tools({"m2_environment"})
names_off = {t["function"]["name"] for t in tools_m3_off}
check("tools without m3", "recommend_outfit" not in names_off
      and "update_profile" not in names_off)

print("\n%d failed" % len(fails))
sys.exit(1 if fails else 0)
