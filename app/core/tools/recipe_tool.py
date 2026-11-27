"""recommend_recipes 工具：忌口/目标联动 → 菜谱卡。

降级链与穿搭一致：模型 JSON mode → 重试一次 → 规则版（degraded）。
"""
from __future__ import annotations

import json
import re

from ..agent import memory
from ..gateway.registry import get_model_by_role
from .registry import ToolSpec, registry
from .rule_recipes import rule_based_recipes


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("输出不是 JSON 对象")
    return data


def _validate(data: dict) -> dict:
    recipes = data.get("recipes")
    if not isinstance(recipes, list) or not (2 <= len(recipes) <= 3):
        raise ValueError("recipes 必须是 2–3 道菜")
    for r in recipes:
        for f in ("name", "ingredients", "steps", "total_minutes", "difficulty",
                  "kcal_per_serving"):
            if f not in r:
                raise ValueError(f"菜谱缺少字段 {f}")
    data.setdefault("avoid_applied", [])
    data.setdefault("occasion_note", "家常晚餐")
    return data


def _profile_for_recipes(structured: dict) -> tuple[str, str, str, str, int]:
    spice = (structured.get("spice_level") or "不限").strip() or "不限"
    goal = (structured.get("health_goal") or "无特别目标").strip()
    avoid = (structured.get("diet_avoid") or "无").strip() or "无"
    prefs = (structured.get("diet_prefs") or "无").strip()
    return avoid, spice, goal, prefs, 60


def _render_prompt(avoid: str, spice: str, goal: str, prefs: str,
                   time_budget: int, recent: str) -> str:
    from ...config import get_config
    tpl = (get_config().root / "prompts" / "recipe.md").read_text(encoding="utf-8")
    return (tpl
            .replace("{{AVOID}}", avoid)
            .replace("{{SPICE}}", spice)
            .replace("{{GOAL}}", goal)
            .replace("{{TIME_BUDGET}}", str(time_budget))
            .replace("{{PREFS}}", prefs or "无")
            .replace("{{RECENT}}", recent or "（无）"))


async def _handler(args: dict) -> tuple[str, dict | None]:
    from ...config import get_config
    from ...services import profile_service

    cfg = get_config()
    user_id = cfg.user_id
    profile = profile_service.get_profile(user_id)
    structured = profile.get("structured") or {}
    avoid, spice, goal, prefs, time_budget = _profile_for_recipes(structured)
    recent = memory.recent_recommendations(3, user_id)
    meal = "晚餐" if "早餐" not in (args.get("meal") or "") else "早餐"
    if args.get("meal") == "午餐":
        meal = "午餐"

    data: dict | None = None
    degraded = False
    model_cfg = get_model_by_role(user_id, "light") or get_model_by_role(user_id, "primary")
    if model_cfg is not None:
        from ..gateway.registry import default_gateway
        gw = default_gateway()
        prompt = _render_prompt(avoid, spice, goal, prefs, time_budget, recent)
        for attempt, extra in enumerate(
                ("", "\n再次强调：只输出一个合法 JSON 对象，recipes 为 2–3 道菜，不要解释。")):
            try:
                text = await gw.complete(model_cfg,
                                         [{"role": "user", "content": prompt + extra}],
                                         json_mode=True)
                data = _validate(_parse_json(text))
                break
            except Exception:  # noqa: BLE001
                if attempt == 1:
                    data = None
    if data is None:
        data = rule_based_recipes(structured, meal=meal,
                                  time_budget=time_budget)
        degraded = True
    data["_data_source"] = "degraded" if degraded else "mock"

    memory.log_recommendation("recipe", data, user_id)

    lines = [f"{data.get('occasion_note', '家常菜')}，给你 {len(data['recipes'])} 道菜"
             f"（忌口已生效：{('、'.join(data.get('avoid_applied')) or '无')}）："]
    for r in data["recipes"]:
        lines.append(f"- {r['name']}：{r['total_minutes']} 分钟 / {r['difficulty']} / "
                     f"约 {r['kcal_per_serving']} kcal——{r['steps']}")
    if degraded:
        lines.append("（注：模型未配置或输出异常，本推荐由规则库筛选，数据源标记 degraded）")
    return "\n".join(lines), data


registry.register(ToolSpec(
    name="recommend_recipes",
    description="按忌口/过敏、辣度、健康目标推荐 2–3 道家常菜（含食材、步骤、耗时、热量），"
                "返回菜谱卡。涉及'吃什么/做什么菜/今晚吃什么'类问题必须调用。",
    module="m4_food",
    input_schema={
        "type": "object",
        "properties": {
            "meal": {"type": "string", "enum": ["早餐", "午餐", "晚餐"],
                      "description": "哪一餐，不确定时留空按晚餐"},
        },
    },
    handler=_handler,
    timeout_s=60.0,
    retries=0,
    cache_ttl_s=0,
    produces_card="recipe",
    fallback_text="菜谱推荐暂时不可用，请稍后再试。",
))
