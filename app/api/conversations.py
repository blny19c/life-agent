"""会话 CRUD：列表 / 详情 / 删除 / 重命名。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import get_config
from ..models.db import get_session
from ..models.tables import Conversation, Message

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
def list_conversations():
    with get_session() as s:
        rows = (s.query(Conversation)
                .filter(Conversation.user_id == get_config().user_id)
                .order_by(Conversation.updated_at.desc())
                .limit(100).all())
        return [{"id": r.id, "title": r.title,
                 "created_at": r.created_at.isoformat(timespec="seconds"),
                 "updated_at": r.updated_at.isoformat(timespec="seconds")} for r in rows]


@router.post("")
def create_conversation():
    with get_session() as s:
        conv = Conversation(user_id=get_config().user_id)
        s.add(conv)
        s.commit()
        return {"id": conv.id, "title": conv.title}


@router.get("/{conv_id}")
def get_conversation(conv_id: int):
    with get_session() as s:
        conv = s.get(Conversation, conv_id)
        if conv is None or conv.user_id != get_config().user_id:
            raise HTTPException(404, "会话不存在")
        msgs = (s.query(Message)
                .filter(Message.conversation_id == conv_id,
                        Message.role.in_(["user", "assistant"]))
                .order_by(Message.id).all())
        return {
            "id": conv.id, "title": conv.title,
            "messages": [{
                "id": m.id, "role": m.role, "content": m.content,
                "cards": m.cards_json or [],
                "model": m.model, "created_at": m.created_at.isoformat(timespec="seconds"),
            } for m in msgs],
        }


class RenameIn(BaseModel):
    title: str


@router.patch("/{conv_id}")
def rename_conversation(conv_id: int, body: RenameIn):
    with get_session() as s:
        conv = s.get(Conversation, conv_id)
        if conv is None or conv.user_id != get_config().user_id:
            raise HTTPException(404, "会话不存在")
        conv.title = body.title[:100]
        s.commit()
        return {"ok": True}


@router.delete("/{conv_id}")
def delete_conversation(conv_id: int):
    with get_session() as s:
        conv = s.get(Conversation, conv_id)
        if conv is None or conv.user_id != get_config().user_id:
            raise HTTPException(404, "会话不存在")
        s.query(Message).filter(Message.conversation_id == conv_id).delete()
        s.delete(conv)
        s.commit()
        return {"ok": True}
