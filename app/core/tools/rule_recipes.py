"""规则版菜谱生成器（无模型兜底）：按忌口/辣度/目标过滤 fixtures/recipes.json。"""
from __future__ import annotations


def _constraint_hits(structured: dict) -> tuple[list[str], list[str], str, list[str]]:
    """返回 (avoid 关键词列表, 已生效约束文案, 健康目标, 偏好关键词)。"""
    avoid_text = (structured.get("diet_avoid") or "").strip()
    spice = (structured.get("spice_level") or "").strip()
    goal = (structured.get("health_goal") or "").strip()
    prefs = (structured.get("diet_prefs") or "").strip()

    applied: list[str] = []
    avoid_kw: list[str] = []
    if avoid_text:
        avoid_kw = [w.strip() for w in avoid_text.replace("，", ",").split(",") if w.strip()]
        applied.append(avoid_text)
    if spice in ("不吃辣",):
        applied.append("不吃辣")
    elif spice:
        applied.append(f"{spice}以内")
    if goal and goal != "无特别目标":
        applied.append(f"健康目标：{goal}")
    return avoid_kw, applied, goal, ([prefs] if prefs else [])


def rule_based_recipes(structured: dict, meal: str = "晚餐",
                       time_budget: int = 60, limit: int = 3) -> dict:
    import json
    from pathlib import Path
    from ...config import get_config

    path = Path(get_config().root) / "fixtures" / "recipes.json"
    pool = json.loads(path.read_text(encoding="utf-8"))["recipes"]

    avoid_kw, applied, goal, prefs = _constraint_hits(structured)
    no_spice = "不吃辣" in applied

    def banned(r: dict) -> bool:
        text = r["name"] + r["steps"] + "".join(i["name"] for i in r["ingredients"])
        return any(kw in text for kw in avoid_kw)

    def spicy_ok(r: dict) -> bool:
        return not (no_spice and r.get("spicy"))

    def goal_ok(r: dict) -> bool:
        if goal == "减脂":
            return "减脂" in r.get("healthy_tags", []) or r["kcal_per_serving"] <= 250
        if goal == "增肌":
            return "高蛋白" in r.get("healthy_tags", [])
        if goal == "控糖":
            return "控糖" in r.get("healthy_tags", []) or "高纤维" in r.get("healthy_tags", [])
        return True

    scored = []
    for r in pool:
        if r["meal"] != meal and "晚餐" not in r["meal"]:
            continue
        if not banned(r) and spicy_ok(r) and goal_ok(r) and r["total_minutes"] <= time_budget:
            # 偏好命中加权
            score = sum(1 for p in prefs if p and (p in r["name"] or any(p in t for t in r["taste_tags"])))
            scored.append((score, r["kcal_per_serving"], r))
    scored.sort(key=lambda x: (-x[0], x[1]))

    picked = [r for _, _, r in scored[:limit]]
    if not picked:  # 约束过严时放宽目标过滤
        picked = [r for _, _, r in sorted(
            ((banned(r) and -1 or 0, r["kcal_per_serving"], r) for r in pool
             if spicy_ok(r) and r["total_minutes"] <= time_budget),
            key=lambda x: (x[0], x[1]))[:limit]]

    out = []
    for r in picked:
        out.append({
            "name": r["name"],
            "ingredients": r["ingredients"],
            "steps": r["steps"],
            "total_minutes": r["total_minutes"],
            "difficulty": r["difficulty"],
            "taste_tags": r["taste_tags"],
            "kcal_per_serving": r["kcal_per_serving"],
        })
    return {"occasion_note": f"按你的约束筛选的{meal}家常菜",
            "avoid_applied": applied, "recipes": out}
