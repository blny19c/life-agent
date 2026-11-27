"""Agent Loop：意图识别（function calling）→ 工具调用 → 汇总 → 流式输出。

伪代码见 docs/方案_第0批.md §三。产出统一为异步事件流：
  {"kind": "delta", "text"}            助手文本增量
  {"kind": "tool_status", name, status} 工具执行状态（running/done/failed）
  {"kind": "card", "card": {...}}       卡片（工具直出，原样透传）
  {"kind": "error", "message"}          可读错误（不抛栈）
  {"kind": "done", meta}                结束
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from typing import AsyncIterator

from ...models.db import get_session
from ...models.tables import Conversation, LLMLog, Message
from ...observability import now_ms
from ..cards.envelope import envelope as card_envelope  # noqa: F401
from ..gateway.base import BaseModelGateway, NoModelConfigured
from ..gateway.registry import get_gateway, require_primary
from ..tools.registry import registry
from ..tools import weather_tool, outfit_tool, profile_tool, recipe_tool, restaurant_tool, \
    schedule_tool, schedule_add_tool, mall_tool, mall_shops_tool, \
    attraction_tool  # noqa: F401 导入即注册
from . import memory

log = logging.getLogger("life_agent.loop")


def _render_system_prompt(city: str) -> str:
    from ...config import get_config
    from ...services import profile_service
    from ...services.holiday import day_label
    from ...services import memory_notes
    cfg = get_config()
    tpl = (cfg.root / "prompts" / "orchestrator.md").read_text(encoding="utf-8")
    now = datetime.now()
    weekdays = "一二三四五六日"
    return (tpl
            .replace("{{CITY}}", city)
            .replace("{{DATE}}", now.strftime("%Y-%m-%d"))
            .replace("{{WEEKDAY}}", "周" + weekdays[now.weekday()]
                     + "，" + day_label(now.date()))
            .replace("{{TODAY_EVENTS}}", "（暂无）")
            .replace("{{PROFILE_SUMMARY}}",
                     profile_service.summary_text(cfg.user_id) or "（未建档）")
            .replace("{{RECENT_RECO}}",
                     memory.recent_recommendations(3, cfg.user_id) or "（无）")
            .replace("{{MEMORY}}",
                     memory_notes.context_text(cfg.user_id) or "（暂无沉淀）"))


def _enabled_modules() -> set[str]:
    from ...config import get_config
    cfg = get_config()
    return {m for m in ("m1_profile", "m2_environment", "m3_outfit",
                        "m4_food", "m5_schedule") if cfg.module_enabled(m)}


class AgentLoop:
    def __init__(self, gateway: BaseModelGateway | None, user_id: str):
        self.gateway = gateway  # None 时按模型配置的 provider 自动选适配器
        self.user_id = user_id

    async def run(self, conversation_id: int, user_content: str) -> AsyncIterator[dict]:
        from ...config import get_config
        cfg = get_config()
        from ...services import profile_service as _ps
        city = _ps.get_user_city(cfg.user_id)
        max_steps = int(cfg.get("conversation.max_tool_steps", 5))
        started = now_ms()

        # A3 记忆沉淀：本会话开始时检查是否需要摘要上一段对话（节流+轻任务模型）
        try:
            import asyncio as _asyncio
            from ...services import memory_notes as _mem
            _asyncio.create_task(_mem.summarize_if_due(conversation_id, cfg.user_id))
        except Exception:  # noqa: BLE001
            pass

        # ── 组装消息 ────────────────────────────────────────────────
        system = _render_system_prompt(city)
        with get_session() as s:
            conv = s.get(Conversation, conversation_id)
            history = (s.query(Message)
                       .filter(Message.conversation_id == conversation_id,
                               Message.role.in_(["user", "assistant"]))
                       .order_by(Message.id.desc())
                       .limit(int(cfg.get("conversation.history_window", 20)))
                       .all())
            history = list(reversed(history))
            s.add(Message(conversation_id=conversation_id, role="user",
                          content=user_content))
            conv.title = conv.title or "新对话"
            if conv.title == "新对话":
                conv.title = user_content[:24] or "新对话"
            s.commit()

        messages: list[dict] = [{"role": "system", "content": system}]
        for m in history:
            messages.append({"role": m.role, "content": m.content})
        messages.append({"role": "user", "content": user_content})

        try:
            model_cfg = require_primary(self.user_id)
            gateway = self.gateway or get_gateway(model_cfg.provider)
        except NoModelConfigured as e:
            yield {"kind": "error", "message": str(e)}
            yield {"kind": "done", "meta": {"degraded": "no_model"}}
            return

        tools = registry.openai_tools(_enabled_modules())
        cards: list[dict] = []
        assistant_text_parts: list[str] = []
        tokens_in = sum(gateway.estimate_tokens(m["content"]) for m in messages)

        # ── 主循环：模型 ↔ 工具 ────────────────────────────────────
        for _step in range(max_steps):
            pending_calls: dict[int, dict] = {}
            async for ev in gateway.stream_chat(model_cfg, messages, tools or None):
                etype = ev["type"]
                if etype == "text_delta":
                    assistant_text_parts.append(ev["text"])
                    yield {"kind": "delta", "text": ev["text"]}
                elif etype == "tool_call_delta":
                    slot = pending_calls.setdefault(ev["index"],
                                                    {"id": None, "name": "", "args": ""})
                    if ev.get("id"):
                        slot["id"] = ev["id"]
                    if ev.get("name"):
                        slot["name"] = ev["name"]
                    slot["args"] += ev.get("args_delta") or ""
                elif etype == "finish":
                    if ev.get("finish_reason") != "tool_calls":
                        pending_calls.clear()
                elif etype == "error":
                    yield {"kind": "error", "message": ev["message"]}
                    self._persist(conversation_id, messages, assistant_text_parts,
                                  cards, model_cfg, tokens_in, started, ok=False,
                                  gateway=gateway)
                    yield {"kind": "done", "meta": {"degraded": "gateway_error"}}
                    return

            if not pending_calls:
                break  # 模型直接回答完毕

            # ── 执行工具并回填 ──────────────────────────────────────
            tool_call_msgs = []
            for idx in sorted(pending_calls):
                call = pending_calls[idx]
                if not call["name"]:
                    continue
                tool_call_msgs.append({
                    "id": call["id"] or f"call_{idx}",
                    "type": "function",
                    "function": {"name": call["name"], "arguments": call["args"] or "{}"},
                })
            messages.append({"role": "assistant", "content": "",
                             "tool_calls": tool_call_msgs})

            for idx in sorted(pending_calls):
                call = pending_calls[idx]
                name = call["name"]
                if not name:
                    continue
                yield {"kind": "tool_status", "name": name, "status": "running"}
                result = await registry.execute(
                    name, call["args"] or "{}",
                    user_id=self.user_id, conversation_id=conversation_id)
                if result.card:
                    cards.append(result.card)
                    yield {"kind": "card", "card": result.card}
                yield {"kind": "tool_status", "name": name,
                       "status": "done" if result.ok else "failed"}
                messages.append({"role": "tool",
                                 "tool_call_id": call["id"] or f"call_{idx}",
                                 "content": result.summary_for_llm})
            # 继续循环：模型基于工具结果汇总

        self._persist(conversation_id, messages, assistant_text_parts, cards,
                      model_cfg, tokens_in, started, ok=True, gateway=gateway)
        yield {"kind": "done", "meta": {"cards": len(cards)}}

    def _persist(self, conversation_id, messages, text_parts, cards,
                 model_cfg, tokens_in, started_ms, ok: bool,
                 gateway: BaseModelGateway | None = None) -> None:
        gateway = gateway or self.gateway
        try:
            with get_session() as s:
                s.add(Message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content="".join(text_parts),
                    cards_json=cards or None,
                    model=model_cfg.model,
                    tokens_in=tokens_in,
                    tokens_out=gateway.estimate_tokens("".join(text_parts)),
                    latency_ms=now_ms() - started_ms,
                ))
                s.add(LLMLog(
                    user_id=self.user_id, conversation_id=conversation_id,
                    model=model_cfg.model, purpose="chat",
                    tokens_in=tokens_in,
                    tokens_out=gateway.estimate_tokens("".join(text_parts)),
                    latency_ms=now_ms() - started_ms, ok=ok))
                s.commit()
        except Exception:  # noqa: BLE001
            log.exception("对话持久化失败")
