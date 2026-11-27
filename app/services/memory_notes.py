"""A3 长期记忆：沉淀 / 查询 / 摘要触发（节流）。"""
from __future__ import annotations

from datetime import datetime

from ..config import get_config
from ..models.db import get_session
from ..models.tables import MemoryNote, Message, SettingKV


def add_notes(user_id: str, notes: list[dict], source_msg_id: int | None = None) -> int:
    with get_session() as s:
        for n in notes:
            content = (n.get("content") or "").strip()
            if not content:
                continue
            s.add(MemoryNote(user_id=user_id,
                             kind=(n.get("kind") or "preference")[:20],
                             content=content[:500],
                             source_msg_id=source_msg_id))
        s.commit()
        return len(notes)


def list_notes(user_id: str | None = None, limit: int = 20) -> list[dict]:
    user_id = user_id or get_config().user_id
    with get_session() as s:
        rows = (s.query(MemoryNote)
                .filter(MemoryNote.user_id == user_id)
                .order_by(MemoryNote.id.desc()).limit(limit).all())
        return [{"id": r.id, "kind": r.kind, "content": r.content,
                 "created_at": r.created_at.strftime("%m-%d %H:%M")} for r in rows]


def delete_note(note_id: int, user_id: str | None = None) -> bool:
    user_id = user_id or get_config().user_id
    with get_session() as s:
        row = (s.query(MemoryNote)
               .filter(MemoryNote.id == note_id, MemoryNote.user_id == user_id)
               .first())
        if row:
            s.delete(row)
            s.commit()
            return True
        return False


def context_text(user_id: str | None = None, limit: int = 10) -> str:
    """注入 system prompt 的记忆文本。"""
    notes = list_notes(user_id, limit=limit)
    if not notes:
        return ""
    kind_label = {"preference": "偏好", "experience": "经历", "commitment": "约定"}
    return "\n".join(f"- [{kind_label.get(n['kind'], n['kind'])}] {n['content']}"
                     for n in notes)


def _get_cursor(user_id: str) -> int:
    with get_session() as s:
        row = (s.query(SettingKV)
               .filter(SettingKV.user_id == user_id, SettingKV.key == "memory.cursor").first())
    return int(row.value_json) if row else 0


def _set_cursor(user_id: str, msg_id: int) -> None:
    with get_session() as s:
        s.merge(SettingKV(user_id=user_id, key="memory.cursor", value_json=msg_id))
        s.commit()


async def summarize_if_due(conversation_id: int, user_id: str | None = None,
                           threshold: int = 6) -> int:
    """节流摘要：会话内新增用户消息 ≥ threshold 条才调一次轻任务模型。

    提取偏好/经历/约定 → 入库。失败静默（记忆是锦上添花）。
    """
    user_id = user_id or get_config().user_id
    cursor = _get_cursor(user_id)
    with get_session() as s:
        msgs = (s.query(Message)
                .filter(Message.conversation_id == conversation_id,
                        Message.role == "user", Message.id > cursor)
                .order_by(Message.id).all())
        new_msgs = msgs[:]
        last_id = max((m.id for m in msgs), default=cursor)
        texts = [m.content for m in msgs if m.content]
    if len(new_msgs) < threshold:
        return 0

    from ..core.gateway.registry import get_model_by_role, get_gateway
    from .profile_service import summary_text as _profile_summary
    profile_hint = _profile_summary(user_id) or ""
    profile_note = (f"\n注意：以下信息用户已在个人档案中设置，视为已知，"
                    f"不要重复提取：\n{profile_hint}\n" if profile_hint else "")
    cfg_cfg = get_config()
    cfg_row = (get_model_by_role(user_id, "light") or get_model_by_role(user_id, "primary"))
    if cfg_row is None:
        return 0
    gw = get_gateway(cfg_row.provider)
    prompt = (
        "从以下用户对话中提取值得长期记住的信息（个人偏好/生活经历/约定承诺），"
        "输出 JSON 数组，每项 {\"kind\": \"preference|experience|commitment\", "
        "\"content\": \"一句话事实\"}。只提取明确的信息，没有输出 []。\n"
        + profile_note + "\n用户对话：\n"
        + "\n".join(f"- {t}" for t in texts[-12:]))
    try:
        out = await gw.complete(cfg_row, [{"role": "user", "content": prompt}],
                                json_mode=True, max_tokens=500)
        import json as _json
        notes = _json.loads(out.strip().removeprefix("```json").removesuffix("```").strip())
        if isinstance(notes, list) and notes:
            n = add_notes(user_id, notes, source_msg_id=last_id)
            _set_cursor(user_id, last_id)
            return n
        _set_cursor(user_id, last_id)
        return 0
    except Exception:  # noqa: BLE001 记忆沉淀失败静默
        return 0
