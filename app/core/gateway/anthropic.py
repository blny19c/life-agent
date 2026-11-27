"""Anthropic Messages API 适配器。

覆盖 Claude 全系。与 OpenAI 格式的差异都在适配器内转换，业务零改动：
- system 消息 → 顶层 system 参数；
- 工具定义 {function:{name,description,parameters}} → {name,description,input_schema}；
- assistant.tool_calls → assistant content[{type:tool_use}]；
- role:"tool" 结果 → user content[{type:tool_result}]。
"""
from __future__ import annotations

import json
import time
from typing import AsyncIterator

import httpx

from .base import BaseModelGateway, ModelCfg

_API_VERSION = "2023-06-01"


def _endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/v1/messages"):
        return base
    if base.endswith("/v1"):
        return base + "/messages"
    return base + "/v1/messages"


def _convert_messages(messages: list[dict]) -> tuple[str, list[dict]]:
    system_parts: list[str] = []
    out: list[dict] = []
    for m in messages:
        role, content = m.get("role"), m.get("content") or ""
        if role == "system":
            system_parts.append(content)
        elif role == "assistant":
            blocks: list[dict] = []
            if content:
                blocks.append({"type": "text", "text": content})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                blocks.append({"type": "tool_use", "id": tc.get("id") or "toolu_0",
                               "name": fn.get("name"), "input": args})
            if blocks:
                out.append({"role": "assistant", "content": blocks})
        elif role == "tool":
            out.append({"role": "user", "content": [
                {"type": "tool_result",
                 "tool_use_id": m.get("tool_call_id") or "toolu_0",
                 "content": str(content)}]})
        elif role == "user":
            out.append({"role": "user", "content": str(content)})
    return "\n\n".join(system_parts), out


def _convert_tools(tools: list[dict] | None) -> list[dict] | None:
    if not tools:
        return None
    out = []
    for t in tools:
        fn = t.get("function") or t
        out.append({"name": fn["name"], "description": fn.get("description", ""),
                    "input_schema": fn.get("parameters") or {"type": "object"}})
    return out


class AnthropicGateway(BaseModelGateway):
    vendor = "anthropic"

    def __init__(self, timeout_s: float = 60.0,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.timeout_s = timeout_s
        self._transport = transport  # 测试注入点（httpx.MockTransport）

    def _headers(self, cfg: ModelCfg) -> dict:
        return {"x-api-key": cfg.api_key, "anthropic-version": _API_VERSION,
                "Content-Type": "application/json"}

    async def stream_chat(self, cfg: ModelCfg, messages: list[dict],
                          tools: list[dict] | None = None) -> AsyncIterator[dict]:
        system, msgs = _convert_messages(messages)
        payload: dict = {"model": cfg.model, "max_tokens": 2048, "stream": True,
                         "messages": msgs}
        if system:
            payload["system"] = system
        conv_tools = _convert_tools(tools)
        if conv_tools:
            payload["tools"] = conv_tools

        try:
            client = httpx.AsyncClient(timeout=self.timeout_s, transport=self._transport)
            req = client.build_request("POST", _endpoint(cfg.base_url),
                                       json=payload, headers=self._headers(cfg))
            resp = await client.send(req, stream=True)
        except httpx.HTTPError as e:
            yield {"type": "error",
                   "message": f"无法连接 Anthropic（{type(e).__name__}）。请检查网络与 base_url。"}
            return
        if resp.status_code != 200:
            body = (await resp.aread()).decode("utf-8", errors="replace")[:500]
            await resp.aclose()
            yield {"type": "error", "message": f"Anthropic 返回 {resp.status_code}：{body}"}
            return

        block_name: str | None = None
        try:
            buf = b""
            async for chunk in resp.aiter_bytes():
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    text = line.decode("utf-8", errors="replace").strip()
                    if not text.startswith("data:"):
                        continue
                    try:
                        obj = json.loads(text[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    etype = obj.get("type")
                    if etype == "content_block_start":
                        cb = obj.get("content_block") or {}
                        if cb.get("type") == "tool_use":
                            block_name = cb.get("name")
                            yield {"type": "tool_call_delta", "index": 0,
                                   "id": cb.get("id"), "name": cb.get("name"),
                                   "args_delta": ""}
                    elif etype == "content_block_delta":
                        delta = obj.get("delta") or {}
                        if delta.get("type") == "text_delta":
                            yield {"type": "text_delta", "text": delta.get("text", "")}
                        elif delta.get("type") == "input_json_delta":
                            yield {"type": "tool_call_delta", "index": 0, "id": None,
                                   "name": None, "args_delta": delta.get("partial_json", "")}
                    elif etype == "message_delta":
                        stop = (obj.get("delta") or {}).get("stop_reason")
                        if stop:
                            yield {"type": "finish",
                                   "finish_reason": "tool_calls" if stop == "tool_use" else "stop"}
        except httpx.HTTPError as e:
            yield {"type": "error",
                   "message": f"Anthropic 连接中断（{type(e).__name__}），已收到的内容保持不变。"}
        finally:
            await resp.aclose()
            await client.aclose()

    async def complete(self, cfg: ModelCfg, messages: list[dict],
                       json_mode: bool = False, max_tokens: int = 1024) -> str:
        system, msgs = _convert_messages(messages)
        payload: dict = {"model": cfg.model, "max_tokens": max_tokens, "messages": msgs}
        if system:
            payload["system"] = system
        if json_mode:
            payload["system"] = (system + "\n\n只输出一个合法 JSON 对象，不要解释。").strip()
        async with httpx.AsyncClient(timeout=self.timeout_s, transport=self._transport) as client:
            r = await client.post(_endpoint(cfg.base_url), json=payload,
                                  headers=self._headers(cfg))
        if r.status_code != 200:
            raise RuntimeError(f"Anthropic 返回 {r.status_code}：{r.text[:200]}")
        try:
            blocks = r.json().get("content") or []
            return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"响应格式无法解析：{e}") from e

    async def test_connectivity(self, cfg: ModelCfg) -> dict:
        started = time.time()
        try:
            async with httpx.AsyncClient(timeout=20.0, transport=self._transport) as client:
                r = await client.post(_endpoint(cfg.base_url), headers=self._headers(cfg),
                                      json={"model": cfg.model, "max_tokens": 16,
                                            "messages": [{"role": "user",
                                                          "content": "连通性测试，请回复：OK"}]})
        except httpx.HTTPError as e:
            return {"ok": False, "latency_ms": 0, "error": f"连接失败：{type(e).__name__}"}
        latency = int((time.time() - started) * 1000)
        if r.status_code != 200:
            return {"ok": False, "latency_ms": latency,
                    "error": f"HTTP {r.status_code}：{r.text[:200]}"}
        try:
            reply = "".join(b.get("text", "") for b in r.json().get("content", [])
                            if b.get("type") == "text")
        except Exception:  # noqa: BLE001
            return {"ok": False, "latency_ms": latency, "error": "响应格式无法解析"}
        return {"ok": True, "latency_ms": latency, "reply": reply.strip()[:50]}
