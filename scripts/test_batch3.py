"""第 3 批回归测试：M4 饮食（营业状态边界 / 菜谱约束 / 卡片契约 / 模块开关）。"""
from __future__ import annotations

import asyncio
import sys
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

# ---------------------------------------------------------------- 营业状态纯函数
from app.core.providers.places.base import open_status_of, hours_text  # noqa: E402

# 跨午夜 [660,1560] = 11:00–次日02:00
check("跨午夜 23:30 营业中", open_status_of([[660, 1560]], 23 * 60 + 30) == "open")
check("跨午夜 01:30 营业中", open_status_of([[660, 1560]], 1 * 60 + 30) == "open")
check("跨午夜 01:45 即将打烊", open_status_of([[660, 1560]], 1 * 60 + 45) == "closing_soon")
check("跨午夜 02:30 已打烊", open_status_of([[660, 1560]], 2 * 60 + 30) == "closed")
check("跨午夜 10:00 未开门", open_status_of([[660, 1560]], 10 * 60) == "closed")
# 跨午夜另一种写法 [1140,360] = 19:00–次日06:00
check("跨午夜B 00:30 营业中", open_status_of([[1140, 360]], 30) == "open")
check("跨午夜B 05:50 即将打烊", open_status_of([[1140, 360]], 5 * 60 + 50) == "closing_soon")
check("跨午夜B 07:00 已打烊", open_status_of([[1140, 360]], 7 * 60) == "closed")
# 午休闭店 [[660,840],[1020,1260]]
check("午休 15:00 已闭店", open_status_of([[660, 840], [1020, 1260]], 15 * 60) == "closed")
check("午休 13:45 即将打烊", open_status_of([[660, 840], [1020, 1260]], 13 * 60 + 45) == "closing_soon")
check("午休 12:00 营业中", open_status_of([[660, 840], [1020, 1260]], 12 * 60) == "open")
# 只开上午 [360,660]
check("上午店 15:00 closed", open_status_of([[360, 660]], 15 * 60) == "closed")
# 常规 21:30 打烊
check("常规 20:15 营业中", open_status_of([[660, 1290]], 20 * 60 + 15) == "open")
check("常规 21:10 即将打烊", open_status_of([[660, 1290]], 21 * 60 + 10) == "closing_soon")
check("hours_text 跨午夜", hours_text([[660, 1560]]) == "11:00–02:00(+1)", hours_text([[660, 1560]]))

# ---------------------------------------------------------------- mock places provider
from app.core.providers.registry import get_provider  # noqa: E402

places = get_provider("places")
rows = asyncio.run(places.search_restaurants("杭州市"))
check("places 返回 8 家", len(rows) == 8)
check("运行时字段齐全", all({"open_status", "open_status_text", "hours_text"} <= set(r) for r in rows))
check("按距离排序", [r["distance_m"] for r in rows] == sorted(r["distance_m"] for r in rows))
check("菜系过滤", all("川" in r["cuisine"] or "川" in r["tags"] for r in
                    asyncio.run(places.search_restaurants("杭州市", cuisine="川菜"))))

# ---------------------------------------------------------------- 工具注册与模块开关
from app.config import get_config  # noqa: E402
from app.core.tools.registry import registry  # noqa: E402
import app.core.tools.recipe_tool  # noqa: E402,F401
import app.core.tools.restaurant_tool  # noqa: E402,F401

check("m4_food 开关已开", get_config().get("modules.m4_food") is True)
check("工具已注册", registry.get("recommend_recipes").name == "recommend_recipes"
      and registry.get("find_restaurants").module == "m4_food")

# ---------------------------------------------------------------- 餐厅工具 + 卡片契约
from app.core.cards.envelope import validate_payload  # noqa: E402

r = asyncio.run(registry.execute("find_restaurants", "{}"))
check("餐厅工具成功", r.ok, r.error_kind or "")
payload = r.card["payload"]
check("餐厅卡 schema 通过", validate_payload("restaurant", payload) == [])
statuses = [x["open_status"] for x in payload["restaurants"]]
check("默认不含已打烊", all(s != "closed" for s in statuses), str(statuses))
check("含 queried_at 与合规提示", payload.get("queried_at") and payload.get("note"))
summary = r.summary_for_llm
check("summary 含营业状态", ("营业中" in summary) or ("已打烊" in summary or "即将打烊" in summary))

# ---------------------------------------------------------------- 菜谱工具（无模型 → 规则版）
from app.services import profile_service  # noqa: E402

profile_service.save_profile(structured={
    "diet_avoid": "香菜", "spice_level": "不吃辣", "health_goal": "减脂",
    "diet_prefs": "清淡",
}, free_text="喜欢简单快手的")
r = asyncio.run(registry.execute("recommend_recipes", "{}"))
check("菜谱工具成功", r.ok, r.error_kind or "")
rp = r.card["payload"]
check("菜谱卡 schema 通过", validate_payload("recipe", rp) == [])
check("2–3 道菜", 2 <= len(rp["recipes"]) <= 3)
check("忌口生效记录", rp["avoid_applied"], str(rp.get("avoid_applied")))
check("无辣菜（不吃辣）", all(not x.get("spicy") for x in rp["recipes"]))
check("减脂约束（低卡）", all(x["kcal_per_serving"] <= 450 for x in rp["recipes"]))
# 有模型→mock（个性化生成）；无模型→degraded（规则筛选），两条路径都合法
from app.core.gateway.registry import get_model_by_role  # noqa: E402
from app.config import get_config as _gcfg  # noqa: E402
_has_model = get_model_by_role(_gcfg().user_id, "light") or \
             get_model_by_role(_gcfg().user_id, "primary")
check("数据源符合当前模式", r.card["data_source"] == ("mock" if _has_model else "degraded"),
      r.card["data_source"])
from app.models.db import get_session  # noqa: E402
from app.models.tables import RecommendationLog  # noqa: E402
with get_session() as _s:
    _row = (_s.query(RecommendationLog)
            .filter(RecommendationLog.kind == "recipe")
            .order_by(RecommendationLog.id.desc()).first())
check("情景记忆已写", _row is not None and bool(_row.payload_json.get("recipes")))

# 忌口硬排除验证
profile_service.save_profile(structured={"diet_avoid": "香菜", "spice_level": "不吃辣",
                                          "health_goal": "减脂"}, free_text="")
from app.core.tools.rule_recipes import rule_based_recipes  # noqa: E402
data = rule_based_recipes({"diet_avoid": "豆腐", "spice_level": "不吃辣"})
check("忌口硬排除豆腐", all("豆腐" not in x["name"] and "豆腐" not in x["steps"]
                        for x in data["recipes"]))

print(f"\n==== {len(PASS)} passed, {len(FAIL)} failed ====")
sys.exit(1 if FAIL else 0)
