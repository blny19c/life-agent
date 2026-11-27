"""声明式工具注册表。

每个工具 = ToolSpec（name/description/JSON Schema/handler/超时/重试/缓存/降级/模块开关）。
Agent Loop 只从注册表拿 OpenAI tools 定义与执行入口，不感知具体工具。
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from ..cards.envelope import envelope
from ...models.db import ToolLog, get_session
from ...observability import now_ms

log = logging.getLogger("life_agent.tools")

Handler = Callable[[dict], Awaitable[tuple[str, dict | None]]]
# handler 约定：args -> (summary_for_llm: str, card_payload: dict | None)


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict                       # OpenAI function parameters
    module: str                              # 所属功能模块（开关）
    handler: Handler
    timeout_s: float = 5.0
    retries: int = 1
    cache_ttl_s: int = 0                     # 0 = 不缓存
    cache_key: str | None = None             # 模板，如 "weather:{city}:{scope}"
    fallback_text: str = "该工具暂时不可用，请基于已有信息回答，并明确告知用户数据不可用。"
    produces_card: str | None = None         # 直出卡片类型；None = 纯文本工具


@dataclass
class ToolResult:
    summary_for_llm: str
    card: dict | None = None
    ok: bool = True
    error_kind: str | None = None


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"工具重复注册：{spec.name}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        return self._tools[name]

    def openai_tools(self, enabled_modules: set[str]) -> list[dict]:
        """只暴露已启用模块的工具。"""
        out = []
        for spec in self._tools.values():
            if spec.module not in enabled_modules:
                continue
            out.append({
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.input_schema,
                },
            })
        return out

    async def execute(self, name: str, args_json: str, *,
                      user_id: str = "local", conversation_id: int | None = None) -> ToolResult:
        spec = self._tools.get(name)
        if spec is None:
            return ToolResult(summary_for_llm=f"工具 {name} 不存在。", ok=False,
                              error_kind="unknown_tool")

        try:
            args: dict = json.loads(args_json) if args_json else {}
        except json.JSONDecodeError:
            return ToolResult(summary_for_llm="参数不是合法 JSON。", ok=False,
                              error_kind="bad_args")

        # 缓存
        cache_key = None
        if spec.cache_ttl_s and spec.cache_key:
            try:
                cache_key = f"{name}:" + spec.cache_key.format(**args)
            except KeyError:
                cache_key = None
        # (缓存读写由子类/内置逻辑简化为注册表内部 dict)
        cached = self._cache_get(cache_key, spec.cache_ttl_s)
        if cached is not None:
            return cached

        started = now_ms()
        result: ToolResult | None = None
        last_err: Exception | None = None
        for attempt in range(spec.retries + 1):
            try:
                summary, payload = await asyncio.wait_for(spec.handler(args), spec.timeout_s)
                card = None
                if payload is not None and spec.produces_card:
                    data_source = payload.pop("_data_source", "mock")
                    card = envelope(spec.produces_card, payload,
                                    data_source=data_source)
                result = ToolResult(summary_for_llm=summary, card=card)
                break
            except asyncio.TimeoutError:
                last_err = TimeoutError(f"{spec.name} 超时（>{spec.timeout_s}s）")
            except Exception as e:  # noqa: BLE001 工具层兜底，绝不让异常冒泡到 SSE
                last_err = e
                await asyncio.sleep(0.2 * (attempt + 1))
        if result is None:
            log.warning("tool %s failed: %r", name, last_err)
            result = ToolResult(summary_for_llm=spec.fallback_text, ok=False,
                                error_kind=type(last_err).__name__ if last_err else "error")

        duration = now_ms() - started
        self._cache_put(cache_key, result, spec.cache_ttl_s)
        # 留痕
        try:
            with get_session() as s:
                s.add(ToolLog(user_id=user_id, conversation_id=conversation_id,
                              tool_name=name, args_json=args, duration_ms=duration,
                              ok=result.ok, error_kind=result.error_kind))
                s.commit()
        except Exception:  # noqa: BLE001 留痕失败不影响主流程
            log.exception("tool log 写入失败")
        return result

    # 简化版 TTL 缓存（单进程内存；registry 是全局单例，类属性共享即可）
    _store: dict[str, tuple[float, "ToolResult"]] = {}

    def _cache_get(self, key: str | None, ttl: int) -> ToolResult | None:
        if not key or not ttl:
            return None
        hit = self._store.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        if hit:
            del self._store[key]
        return None

    def _cache_put(self, key: str | None, val: ToolResult, ttl: int) -> None:
        if key and ttl:
            self._store[key] = (time.time() + ttl, val)


# 全局单例；各工具模块在导入时注册
registry = ToolRegistry()
