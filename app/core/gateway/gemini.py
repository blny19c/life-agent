"""Google Gemini 适配器（generativelanguage.googleapis.com，OpenAI 兼容端点之外的原生协议）。

差异转换：
- system 消息 → systemInstruction；
- 工具定义 → tools[{functionDeclarations}]；
- assistant.tool_calls → model content parts[{functionCall}]（Gemini 无 id，合成 gem_N）；
- role:"tool" 结果 → user parts[{functionResponse}]。
"""
from __future__ import annotations

import json
import time
from typing import AsyncIterator

import httpx

from .base import BaseModelGateway, ModelCfg


def _endpoint(cfg: ModelCfg, stream: bool) -> str:
    base = cfg.base_url.rstrip("/")
    if not base.endswith("/v1beta"):
        base += "/v1beta"
    method = "streamGenerateContent?alt=sse" if stream else "generateContent"
    return f"{base}/models/{cfg.model}:{method}"


def _convert_messages(messages: list[dict]) -> tuple[dict | None, list[dict]]:
    sys_parts: list[str] = []
    contents: list[dict] = []
    seq = 0
    for m in messages:
        role, content = m.get("role"), m.get("content") or ""
        if role == "system":
            sys_parts.append(content)
        elif role == "assistant":
            parts: list[dict] = []
            if content:
                parts.append({"text": content})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                parts.append({"functionCall": {"name": fn.get("name"), "args": args}})
            if parts:
                contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            seq += 1
            try:
                resp_obj = {"result": content}
            except Exception:  # noqa: BLE001
                resp_obj = {"result": str(content)}
            contents.append({"role": "user", "parts": [
                {"functionResponse": {"name": f"tool_{seq}", "response": resp_obj}}]})
        elif role == "user":
            contents.append({"role": "user", "parts": [{"text": str(content)}]})
    system = {"parts": [{"text": "\n\n".join(sys_parts)}]} if sys_parts else None
    return system, contents


def _convert_tools(tools: list[dict] | None) -> list[dict] | None:
    if not tools:
        return None
    decls = []
    for t in tools:
        fn = t.get("function") or t
        decls.append({"name": fn["name"], "description": fn.get("description", ""),
                      "parameters": fn.get("parameters") or {"type": "object"}})
    return [{"functionDeclarations": decls}]


class GeminiGateway(BaseModelGateway):
    vendor = "gemini"

    def __init__(self, timeout_s: float = 60.0,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.timeout_s = timeout_s
        self._transport = transport  # 测试注入点（httpx.MockTransport）

    def _headers(self, cfg: ModelCfg) -> dict:
        return {"x-goog-api-key": cfg.api_key, "Content-Type": "application/json"}

    async def stream_chat(self, cfg: ModelCfg, messages: list[dict],
                          tools: list[dict] | None = None) -> AsyncIterator[dict]:
        system, contents = _convert_messages(messages)
        payload: dict = {"contents": contents}
        if system:
            payload["systemInstruction"] = system
        conv_tools = _convert_tools(tools)
        if conv_tools:
            payload["tools"] = conv_tools

        try:
            client = httpx.AsyncClient(timeout=self.timeout_s, transport=self._transport)
            req = client.build_request("POST", _endpoint(cfg, stream=True),
                                       json=payload, headers=self._headers(cfg))
            resp = await client.send(req, stream=True)
        except httpx.HTTPError as e:
            yield {"type": "error",
                   "message": f"无法连接 Gemini（{type(e).__name__}）。请检查网络与 base_url。"}
            return
        if resp.status_code != 200:
            body = (await resp.aread()).decode("utf-8", errors="replace")[:500]
            await resp.aclose()
            yield {"type": "error", "message": f"Gemini 返回 {resp.status_code}：{body}"}
            return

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
                    for ev in self._parse_chunk(obj):
                        yield ev
        except httpx.HTTPError as e:
            yield {"type": "error",
                   "message": f"Gemini 连接中断（{type(e).__name__}），已收到的内容保持不变。"}
        finally:
            await resp.aclose()
            await client.aclose()

    @staticmethod
    def _parse_chunk(obj: dict) -> list[dict]:
        events: list[dict] = []
        for cand in obj.get("candidates") or []:
            content = cand.get("content") or {}
            for part in content.get("parts") or []:
                if "text" in part:
                    events.append({"type": "text_delta", "text": part["text"]})
                elif "functionCall" in part:
                    fc = part["functionCall"]
                    events.append({
                        "type": "tool_call_delta", "index": 0,
                        "id": f"gem_{fc.get('name', 'call')}",
                        "name": fc.get("name"),
                        "args_delta": json.dumps(fc.get("args") or {}, ensure_ascii=False),
                    })
            if cand.get("finishReason"):
                events.append({"type": "finish", "finish_reason": "stop"})
        return events

    async def complete(self, cfg: ModelCfg, messages: list[dict],
                       json_mode: bool = False, max_tokens: int = 1024) -> str:
        system, contents = _convert_messages(messages)
        payload: dict = {"contents": contents,
                         "generationConfig": {"maxOutputTokens": max_tokens}}
        if system:
            payload["systemInstruction"] = system
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        async with httpx.AsyncClient(timeout=self.timeout_s, transport=self._transport) as client:
            r = await client.post(_endpoint(cfg, stream=False), json=payload,
                                  headers=self._headers(cfg))
        if r.status_code != 200:
            raise RuntimeError(f"Gemini 返回 {r.status_code}：{r.text[:200]}")
        try:
            parts = r.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"响应格式无法解析：{e}") from e

    async def test_connectivity(self, cfg: ModelCfg) -> dict:
        started = time.time()
        try:
            async with httpx.AsyncClient(timeout=20.0, transport=self._transport) as client:
                r = await client.post(_endpoint(cfg, stream=False), headers=self._headers(cfg),
                                      json={"contents": [{"role": "user", "parts": [
                                          {"text": "连通性测试，请回复：OK"}]}],
                                          "generationConfig": {"maxOutputTokens": 16}})
        except httpx.HTTPError as e:
            return {"ok": False, "latency_ms": 0, "error": f"连接失败：{type(e).__name__}"}
        latency = int((time.time() - started) * 1000)
        if r.status_code != 200:
            return {"ok": False, "latency_ms": latency,
                    "error": f"HTTP {r.status_code}：{r.text[:200]}"}
        try:
            parts = r.json()["candidates"][0]["content"]["parts"]
            reply = "".join(p.get("text", "") for p in parts)
        except Exception:  # noqa: BLE001
            return {"ok": False, "latency_ms": latency, "error": "响应格式无法解析"}
        return {"ok": True, "latency_ms": latency, "reply": reply.strip()[:50]}
