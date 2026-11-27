"""第 5 批回归测试：Anthropic/Gemini 适配器（httpx MockTransport 桩）+ 网关注册 + 功能开关。"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os
# 回归测试固定走 mock：不随全局 real 模式波动（真实源验证走 test_real_providers.py）
_os.environ["LIFE_AGENT_PROVIDERS__WEATHER__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__PLACES__MODE"] = "mock"
_os.environ["LIFE_AGENT_PROVIDERS__DISTANCE__MODE"] = "mock"

from app.main import create_app  # noqa: E402,F401
from app.models.db import init_db  # noqa: E402

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL"), name, detail if not cond else "")


init_db()
import httpx  # noqa: E402
from app.core.gateway.base import ModelCfg, NoModelConfigured  # noqa: E402
from app.core.gateway.registry import get_gateway, _GATEWAYS  # noqa: E402

CFG = ModelCfg(id=0, provider="x", base_url="http://stub", api_key="sk-stub",
               model="stub-model")

# ---------------------------------------------------------------- 注册表
check("三家网关注册", set(_GATEWAYS) == {"openai_compatible", "anthropic", "gemini"})
check("get_gateway 类型", type(get_gateway("anthropic")).__name__ == "AnthropicGateway"
      and type(get_gateway("gemini")).__name__ == "GeminiGateway")
try:
    get_gateway("nope")
    check("未知厂商报可读错误", False)
except NoModelConfigured as e:
    check("未知厂商报可读错误", "暂不支持" in str(e))

# ---------------------------------------------------------------- Anthropic
from app.core.gateway.anthropic import AnthropicGateway, _convert_messages  # noqa: E402

captured: dict = {}


def anthropic_handler(request: httpx.Request) -> httpx.Response:
    captured["url"] = str(request.url)
    captured["headers"] = dict(request.headers)
    body = json.loads(request.content)
    captured["body"] = body
    sse = (
        'event: message_start\ndata: {"type":"message_start"}\n\n'
        'data: {"type":"content_block_start","index":0,'
        '"content_block":{"type":"tool_use","id":"toolu_1","name":"get_weather"}}\n\n'
        'data: {"type":"content_block_delta","index":0,'
        '"delta":{"type":"input_json_delta","partial_json":"{\\"city\\":\\"杭州\\"}"}}\n\n'
        'data: {"type":"content_block_stop","index":0}\n\n'
        'data: {"type":"message_delta","delta":{"stop_reason":"tool_use"}}\n\n'
    )
    return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})


gw = AnthropicGateway(transport=httpx.MockTransport(anthropic_handler))
msgs = [
    {"role": "system", "content": "你是生活助理"},
    {"role": "user", "content": "今天穿什么"},
    {"role": "assistant", "content": "",
     "tool_calls": [{"id": "call_1", "type": "function",
                     "function": {"name": "get_weather", "arguments": "{\"city\":\"杭州\"}"}}]},
    {"role": "tool", "tool_call_id": "call_1", "content": "晴 22 度"},
]
tools = [{"type": "function", "function": {"name": "get_weather", "description": "查天气",
                                           "parameters": {"type": "object", "properties": {}}}}]


async def _collect():
    return [ev async for ev in gw.stream_chat(CFG, msgs, tools)]


events = asyncio.run(_collect())
kinds = [e["type"] for e in events]
check("anthropic 工具调用流", "tool_call_delta" in kinds and "finish" in kinds, str(kinds))
tc = next(e for e in events if e["type"] == "tool_call_delta")
check("anthropic tool name/id", tc["name"] == "get_weather" and tc["id"] == "toolu_1")
check("anthropic finish→tool_calls",
      events[-1]["finish_reason"] == "tool_calls")
body = captured["body"]
check("anthropic system 独立", body.get("system") == "你是生活助理")
check("anthropic tools 转换", body["tools"][0]["input_schema"]["type"] == "object"
      and body["tools"][0]["name"] == "get_weather")
tool_result_block = body["messages"][-1]["content"][0]
check("anthropic tool_result 回填", tool_result_block["type"] == "tool_result"
      and tool_result_block["tool_use_id"] == "call_1"
      and tool_result_block["content"] == "晴 22 度")
check("anthropic x-api-key 头", captured["headers"].get("x-api-key") == "sk-stub")
check("anthropic endpoint", captured["url"].endswith("/v1/messages"))

# ---------------------------------------------------------------- Gemini
from app.core.gateway.gemini import GeminiGateway  # noqa: E402

gcap: dict = {}


def gemini_handler(request: httpx.Request) -> httpx.Response:
    gcap["url"] = str(request.url)
    body = json.loads(request.content)
    gcap["body"] = body
    sse = (
        'data: {"candidates":[{"content":{"parts":[{"text":"今天"},{"text":"晴 22 度"}]}}]}\n\n'
        'data: {"candidates":[{"content":{"parts":[{"functionCall":{"name":"get_weather","args":{"city":"杭州"}}}]},"finishReason":"STOP"}]}\n\n'
    )
    return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})


ggw = GeminiGateway(transport=httpx.MockTransport(gemini_handler))


async def _collect2():
    return [ev async for ev in ggw.stream_chat(CFG, msgs, tools)]


gevents = asyncio.run(_collect2())
texts = [e["text"] for e in gevents if e["type"] == "text_delta"]
check("gemini 文本流", "".join(texts) == "今天晴 22 度", str(texts))
gtc = next(e for e in gevents if e["type"] == "tool_call_delta")
check("gemini functionCall→tool_call", gtc["name"] == "get_weather"
      and json.loads(gtc["args_delta"]) == {"city": "杭州"})
check("gemini finish", any(e["type"] == "finish" for e in gevents))
gbody = gcap["body"]
check("gemini systemInstruction", gbody["systemInstruction"]["parts"][0]["text"] == "你是生活助理")
check("gemini functionDeclarations", gbody["tools"][0]["functionDeclarations"][0]["name"] == "get_weather")
check("gemini model 路径与 key",
      "models/stub-model:streamGenerateContent" in gcap["url"]
      and gcap["url"].startswith("http://stub/v1beta"))

# complete（json_mode → responseMimeType）
def gemini_json_handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    gcap["json_body"] = body
    return httpx.Response(200, json={"candidates": [
        {"content": {"parts": [{"text": "{\"ok\": true}"}]}}]})


ggw2 = GeminiGateway(transport=httpx.MockTransport(gemini_json_handler))
out = asyncio.run(ggw2.complete(CFG, [{"role": "user", "content": "返回 json"}], json_mode=True))
check("gemini complete json_mode", out == "{\"ok\": true}"
      and gcap["json_body"]["generationConfig"].get("responseMimeType") == "application/json")

# ---------------------------------------------------------------- 模块开关过滤
from app.config import get_config  # noqa: E402
from app.core.tools.registry import registry  # noqa: E402
import app.core.tools.recipe_tool  # noqa: E402,F401
import app.core.tools.weather_tool  # noqa: E402,F401

cfg = get_config()
names_on = {t["function"]["name"] for t in registry.openai_tools({"m2_environment", "m4_food"})}
names_off = {t["function"]["name"] for t in registry.openai_tools({"m2_environment"})}
check("开关开：含饮食工具", "recommend_recipes" in names_on and "get_weather" in names_on)
check("开关关：饮食工具消失", "recommend_recipes" not in names_off and "get_weather" in names_off)

# ---------------------------------------------------------------- 降级路径（real 无 Key → 可读错误，不 500）
from app.core.providers.base import ProviderNotConfigured  # noqa: E402
from app.core.providers.distance.base import RealDistanceProvider  # noqa: E402
from app.core.providers.weather.base import RealWeatherProvider  # noqa: E402

rcfg = get_config()
# 临时摘掉真实 Key，模拟未配置状态（测完恢复）
_popped = {k: _os.environ.pop(k, None)
           for k in ("LIFE_AGENT_QWEATHER_KEY", "LIFE_AGENT_AMAP_KEY")}
try:
    try:
        asyncio.run(RealWeatherProvider(rcfg).get_weather("杭州市", "today"))
        check("weather real 无Key报可读错误", False)
    except ProviderNotConfigured as e:
        check("weather real 无Key报可读错误", "Key 未配置" in str(e))
    try:
        asyncio.run(RealDistanceProvider(rcfg).estimate("家", "公司"))
        check("distance real 无Key报可读错误", False)
    except ProviderNotConfigured as e:
        check("distance real 无Key报可读错误", "Key 未配置" in str(e))
finally:
    _os.environ.update({k: v for k, v in _popped.items() if v})

print(f"\n==== {len(PASS)} passed, {len(FAIL)} failed ====")
sys.exit(1 if FAIL else 0)
