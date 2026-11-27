"""OpenAI 兼容协议适配器。

覆盖：OpenAI / DeepSeek / Kimi / 通义 / 豆包(OpenAI兼容端点) / 智谱 / 硅基流动 /
     Ollama(/v1) / vLLM 等一切 /v1/chat/completions 端点。
新增端点只需在设置页加一条配置（base_url + api_key + model），不改代码。
"""
from __future__ import annotations

import json
import time
from typing import AsyncIterator

import httpx

from .base import BaseModelGateway, ModelCfg


class OpenAICompatibleGateway(BaseModelGateway):
    vendor = "openai_compatible"

    def __init__(self, timeout_s: float = 60.0,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.timeout_s = timeout_s
        self._transport = transport  # 测试注入点（httpx.MockTransport）

    # -- 内部 ------------------------------------------------------------
    @staticmethod
    def _endpoint(base_url: str) -> str:
        base = base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        if base.endswith("/v1"):
            return base + "/chat/completions"
        return base + "/v1/chat/completions"

    @staticmethod
    def _sse_chunks(resp: httpx.Response) -> AsyncIterator[str]:
        async def gen():
            buf = b""
            async for chunk in resp.aiter_bytes():
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    text = line.decode("utf-8", errors="replace").strip()
                    if text:
                        yield text
            tail = buf.decode("utf-8", errors="replace").strip()
            if tail:
                yield tail
        return gen()

    # -- 对外 ------------------------------------------------------------
    async def stream_chat(self, cfg: ModelCfg, messages: list[dict],
                          tools: list[dict] | None = None) -> AsyncIterator[dict]:
        payload: dict = {
            "model": cfg.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        headers = {"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"}
        try:
            client = httpx.AsyncClient(timeout=self.timeout_s, transport=self._transport)
            req = client.build_request("POST", self._endpoint(cfg.base_url),
                                       json=payload, headers=headers)
            resp = await client.send(req, stream=True)
        except httpx.HTTPError as e:
            yield {"type": "error",
                   "message": f"无法连接模型服务（{type(e).__name__}）。请检查网络与 base_url 是否正确。"}
            return
        if resp.status_code != 200:
            body = (await resp.aread()).decode("utf-8", errors="replace")[:500]
            await resp.aclose()
            yield {"type": "error",
                   "message": f"模型服务返回 {resp.status_code}：{body}"}
            return
        try:
            async for line in self._sse_chunks(resp):
                if line.startswith("data:"):
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    for ev in self._parse_chunk(obj):
                        yield ev
        except httpx.HTTPError as e:
            yield {"type": "error",
                   "message": f"模型连接中断（{type(e).__name__}），已收到的内容保持不变。"}
        finally:
            await resp.aclose()
            await client.aclose()

    @staticmethod
    def _parse_chunk(obj: dict) -> list[dict]:
        choices = obj.get("choices") or []
        if not choices:
            return []
        delta = choices[0].get("delta") or {}
        events = []
        if delta.get("content"):
            events.append({"type": "text_delta", "text": delta["content"]})
        for tc in delta.get("tool_calls") or []:
            fn = tc.get("function") or {}
            events.append({
                "type": "tool_call_delta",
                "index": tc.get("index", 0),
                "id": tc.get("id"),
                "name": fn.get("name"),
                "args_delta": fn.get("arguments") or "",
            })
        fr = choices[0].get("finish_reason")
        if fr:
            events.append({"type": "finish", "finish_reason": fr})
        return events

    async def complete(self, cfg: ModelCfg, messages: list[dict],
                       json_mode: bool = False, max_tokens: int = 1024) -> str:
        payload: dict = {"model": cfg.model, "messages": messages,
                         "stream": False, "max_tokens": max_tokens}
        if json_mode:
            # Qwen3 + Ollama 组合下 response_format=json_object 有兼容 bug：
            # 触发思考模板异常、content 返回空、耗时翻数倍。对该系列改用
            # 官方软开关 /no_think 关思考 + 提示词约束，由调用方解析校验兜底。
            if "qwen3" in cfg.model.lower():
                messages = [dict(m) for m in messages]
                last = messages[-1]
                last["content"] = (last.get("content") or "") + "\n/no_think"
                payload["messages"] = messages
            else:
                # 其余 OpenAI 兼容端点普遍支持 response_format
                payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=self.timeout_s, transport=self._transport) as client:
            r = await client.post(self._endpoint(cfg.base_url),
                                  json=payload, headers=headers)
        if r.status_code != 200:
            raise RuntimeError(f"模型服务返回 {r.status_code}：{r.text[:200]}")
        try:
            return r.json()["choices"][0]["message"]["content"] or ""
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"响应格式无法解析：{e}") from e

    async def test_connectivity(self, cfg: ModelCfg) -> dict:
        started = time.time()
        try:
            async with httpx.AsyncClient(timeout=20.0, transport=self._transport) as client:
                r = await client.post(
                    self._endpoint(cfg.base_url),
                    json={"model": cfg.model, "stream": False,
                          "messages": [{"role": "user", "content": "连通性测试，请回复：OK"}],
                          "max_tokens": 16},
                    headers={"Authorization": f"Bearer {cfg.api_key}"})
        except httpx.HTTPError as e:
            return {"ok": False, "latency_ms": 0,
                    "error": f"连接失败：{type(e).__name__}"}
        latency = int((time.time() - started) * 1000)
        if r.status_code != 200:
            return {"ok": False, "latency_ms": latency,
                    "error": f"HTTP {r.status_code}：{r.text[:200]}"}
        try:
            reply = r.json()["choices"][0]["message"]["content"]
        except Exception:  # noqa: BLE001
            return {"ok": False, "latency_ms": latency, "error": "响应格式无法解析"}
        return {"ok": True, "latency_ms": latency, "reply": reply.strip()[:50]}
