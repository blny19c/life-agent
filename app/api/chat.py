"""POST /api/chat —— SSE 流式对话。

前端用 fetch + ReadableStream 消费（EventSource 不支持 POST）。
事件流格式：`data: {"event": "<kind>", ...}\n\n`
"""
from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..config import get_config
from ..core.agent.loop import AgentLoop
from ..core.gateway.registry import default_gateway
from ..models.db import get_session
from ..models.tables import Conversation

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatIn(BaseModel):
    conversation_id: int | None = None
    content: str


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


async def _stream(conversation_id: int, content: str, user_id: str) -> AsyncIterator[str]:
    yield _sse({"event": "meta", "conversation_id": conversation_id})
    try:
        loop = AgentLoop(default_gateway(), user_id)
        async for ev in loop.run(conversation_id, content):
            yield _sse({"event": ev["kind"], **{k: v for k, v in ev.items() if k != "kind"}})
    except Exception as e:  # noqa: BLE001 SSE 层兜底：给用户人话，不给栈
        yield _sse({"event": "error",
                    "message": f"对话服务出现内部错误，请重试。（{type(e).__name__}）"})
        yield _sse({"event": "done", "meta": {"degraded": "internal"}})


@router.post("")
async def chat(body: ChatIn):
    cfg = get_config()
    user_id = cfg.user_id
    with get_session() as s:
        if body.conversation_id is None:
            conv = Conversation(user_id=user_id)
            s.add(conv)
            s.commit()
            conv_id = conv.id
        else:
            conv = s.get(Conversation, body.conversation_id)
            if conv is None or conv.user_id != user_id:
                return StreamingResponse(
                    iter([_sse({"event": "error", "message": "会话不存在。"}),
                          _sse({"event": "done"})]),
                    media_type="text/event-stream")
            conv_id = conv.id
    return StreamingResponse(
        _stream(conv_id, body.content, user_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
