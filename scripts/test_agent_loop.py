"""Agent Loop 闭环回归测试：桩网关模拟 OpenAI 兼容流式 + tool_call，不依赖真实密钥。

用法: python scripts/test_agent_loop.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os as _os
# 回归测试固定走 mock：不随全局 real 模式波动（真实源验证走 test_real_providers.py）
_os.environ["LIFE_AGENT_PROVIDERS__WEATHER__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__PLACES__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__DISTANCE__MODE"] = "mock"

from app.models.db import init_db  # noqa: E402
init_db()

from app.core.agent.loop import AgentLoop  # noqa: E402
from app.core.gateway.base import BaseModelGateway, ModelCfg  # noqa: E402
from app.core.gateway import registry as gw_registry  # noqa: E402
from app.models.tables import Conversation  # noqa: E402
from app.config import get_config  # noqa: E402


class StubGateway(BaseModelGateway):
    """第一轮要求调 get_weather；第二轮基于工具结果流式输出。"""

    def stream_chat(self, cfg, messages, tools=None):
        async def gen():
            has_tool_result = any(m.get("role") == "tool" for m in messages)
            if not has_tool_result:
                assert tools, "第一轮必须带工具定义"
                names = [t["function"]["name"] for t in tools]
                assert "get_weather" in names, f"工具未注册: {names}"
                yield {"type": "tool_call_delta", "index": 0, "id": "c1",
                       "name": "get_weather", "args_delta": "{}"}
                yield {"type": "finish", "finish_reason": "tool_calls"}
            else:
                tool_content = next(m["content"] for m in messages if m["role"] == "tool")
                assert "16.9" in tool_content or "℃" in tool_content, "工具结果未回填"
                for t in ["今天多云 16.9℃。", "早晚偏凉，建议加件外套。"]:
                    yield {"type": "text_delta", "text": t}
                yield {"type": "finish", "finish_reason": "stop"}
        return gen()

    async def test_connectivity(self, cfg):
        return {"ok": True, "latency_ms": 1, "reply": "OK"}

    async def complete(self, cfg, messages, json_mode=False, max_tokens=1024):
        return "{}"


async def main() -> int:
    cfg = ModelCfg(id=0, provider="openai_compatible", base_url="http://stub",
                   api_key="sk-stub", model="stub-model")
    from app.core.agent import loop as loop_mod  # noqa: E402
    loop_mod.require_primary = lambda *_: cfg  # monkeypatch（loop 模块持有该名字的引用）

    with gw_registry.get_session() as s:
        conv = Conversation(user_id=get_config().user_id)
        s.add(conv)
        s.commit()
        conv_id = conv.id

    events = {"delta": "", "tool": [], "cards": [], "done": None}
    loop = AgentLoop(StubGateway(), get_config().user_id)
    async for ev in loop.run(conv_id, "今天天气怎么样"):
        kind = ev["kind"]
        if kind == "delta":
            events["delta"] += ev["text"]
        elif kind == "tool_status":
            events["tool"].append((ev["name"], ev["status"]))
        elif kind == "card":
            events["cards"].append(ev["card"])
        elif kind == "done":
            events["done"] = ev
        elif kind == "error":
            print("ERROR:", ev["message"])
            return 1

    assert events["tool"] == [("get_weather", "running"), ("get_weather", "done")], events["tool"]
    assert len(events["cards"]) == 1 and events["cards"][0]["type"] == "weather"
    assert events["cards"][0]["payload"]["current"]["temp_c"] == 16.9
    assert events["delta"] == "今天多云 16.9℃。早晚偏凉，建议加件外套。"
    assert events["done"]["meta"]["cards"] == 1
    print("PASS: tool_status ->", events["tool"])
    print("PASS: card =", events["cards"][0]["type"],
          "| temp =", events["cards"][0]["payload"]["current"]["temp_c"])
    print("PASS: delta =", events["delta"])
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
