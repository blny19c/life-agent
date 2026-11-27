"""add_schedule_event 工具：对话里直接说日程，解析后入库并回显。"""
from __future__ import annotations

from ...services import schedule_service
from .registry import ToolSpec, registry


async def _handler(args: dict) -> tuple[str, dict | None]:
    text = (args.get("text") or "").strip()
    if not text:
        return "请告诉我要加的日程，比如\"明天下午三点去公司开会\"。", None
    events, errors = schedule_service.parse_text(text)
    if not events:
        return ("没能解析出日程。" + ("；".join(errors) if errors else "")
                + "请带上时间，如\"15:00 和客户开会 在会议室A\"。"), None
    repeat = "weekly" if (args.get("repeat") or "").strip().lower() in ("weekly", "每周") \
        else "none"
    added = [schedule_service.add_event(
        title=e["title"], starts_at=e["starts_at"], ends_at=e.get("ends_at"),
        location=e.get("location"), importance=e.get("importance", 2),
        source="text", raw_text=text, repeat=repeat) for e in events]
    lines = []
    for e, a in zip(events, added):
        s = e["starts_at"].strftime("%m-%d %H:%M")
        end = e["ends_at"].strftime("%H:%M") if e.get("ends_at") else ""
        loc = f" @ {e['location']}" if e.get("location") else ""
        imp = "（重要）" if e.get("importance", 2) >= 3 else ""
        rep = "（每周重复）" if repeat == "weekly" else ""
        lines.append(f"✅ 已添加：{s}" + (f"-{end}" if end else "") + f" {e['title']}{loc}{imp}{rep}")
        for c in a.get("conflicts") or []:
            lines.append(f"⚠️ 注意：与已有日程「{c['title']}」"
                         f"（{c['starts_at'][11:16]}-{c['ends_at'][11:16]}）时间冲突")
    lines.append("说\"帮我安排下今天\"可查看时间轴与出发建议。")
    return "\n".join(lines), {"added": added}


registry.register(ToolSpec(
    name="add_schedule_event",
    description="把用户说的新日程解析入库（支持'明天 15:00 和客户开会 在会议室A'这类表述），"
                "返回确认回显与时间冲突提示。用户表达'帮我加个日程/记一下/提醒我去做'类意图时调用；"
                "用户说'每周X的例会'这类周期性日程时 repeat 传 weekly。",
    module="m5_schedule",
    input_schema={
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "用户的原话，原样传入不要改写"},
            "repeat": {"type": "string", "enum": ["none", "weekly"],
                        "description": "重复规则：用户说'每周/每周三'这类周期性日程时传 weekly"},
        },
        "required": ["text"],
    },
    handler=_handler,
    timeout_s=5.0,
    retries=0,
    cache_ttl_s=0,
    produces_card=None,
    fallback_text="日程添加暂时不可用，请到日程面板手动添加。",
))
