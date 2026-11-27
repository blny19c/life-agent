"""Model Gateway 抽象：统一 chat / stream / tool-calling 接口。

厂商适配器只需实现 stream_chat() 与 test_connectivity()，
事件协议（GatewayEvent dict）：
  {"type": "text_delta", "text": str}
  {"type": "tool_call_delta", "index": int, "id": str|None, "name": str|None, "args_delta": str}
  {"type": "finish", "finish_reason": str}
  {"type": "error", "message": str}          # message 面向用户可读
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator


@dataclass
class ModelCfg:
    """一处模型配置（解密后的运行时视图，不含明文流转到日志）。"""
    id: int
    provider: str
    base_url: str
    api_key: str
    model: str
    capabilities: dict = field(default_factory=dict)  # {tool_calling: bool, ...}
    role: str = "primary"


class BaseModelGateway(ABC):
    @abstractmethod
    def stream_chat(self, cfg: ModelCfg, messages: list[dict],
                    tools: list[dict] | None = None) -> AsyncIterator[dict]:
        """流式对话；tools 为 OpenAI function 格式（不适配的厂商在适配器内转换）。"""

    @abstractmethod
    async def complete(self, cfg: ModelCfg, messages: list[dict],
                       json_mode: bool = False, max_tokens: int = 1024) -> str:
        """非流式补全；json_mode=True 时请求 JSON 输出（厂商不支持则靠提示词约束）。"""

    @abstractmethod
    async def test_connectivity(self, cfg: ModelCfg) -> dict:
        """连通性测试：返回 {ok, latency_ms, reply | error}。"""

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """粗估（中文≈1.6字符/token，英文≈4字符/token 的折中：按 3 字符/token）。"""
        return max(1, len(text) // 3)


class NoModelConfigured(Exception):
    """未配置主模型：调用方可给出可读降级文案。"""
