"""网关注册表：按配置实例化厂商适配器；从数据库取主/备/轻模型。

新增厂商 = 加一个适配器文件 + 在 _GATEWAYS 注册一行，业务零改动。
"""
from __future__ import annotations

import logging
from functools import lru_cache

from ...models.db import ModelConfig, get_session
from ...observability import mask
from .base import BaseModelGateway, ModelCfg, NoModelConfigured
from .openai_compatible import OpenAICompatibleGateway
from .anthropic import AnthropicGateway
from .gemini import GeminiGateway

log = logging.getLogger("life_agent.gateway")

_GATEWAYS = {
    "openai_compatible": OpenAICompatibleGateway,
    "anthropic": AnthropicGateway,
    "gemini": GeminiGateway,
}

_PRESETS = {
    "anthropic": {"base_url": "https://api.anthropic.com",
                  "models": ["claude-sonnet-4-5", "claude-opus-4-1", "claude-haiku-4-5"]},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com",
               "models": ["gemini-2.5-flash", "gemini-2.5-pro"]},
}


def get_gateway(provider: str) -> BaseModelGateway:
    """按 provider 名实例化网关（厂商差异全部封装在适配器内）。"""
    cls = _GATEWAYS.get(provider)
    if cls is None:
        raise NoModelConfigured(
            f"暂不支持的模型厂商：{provider}。当前支持：{'、'.join(_GATEWAYS)}，"
            "其余厂商可走 OpenAI 兼容端点。")
    return cls()


def presets() -> dict:
    return _PRESETS


@lru_cache(maxsize=1)
def default_gateway() -> BaseModelGateway:
    return OpenAICompatibleGateway()


def load_model_cfg(db_row: ModelConfig) -> ModelCfg:
    from ...services.crypto import decrypt
    return ModelCfg(
        id=db_row.id,
        provider=db_row.provider,
        base_url=db_row.base_url,
        api_key=decrypt(db_row.api_key_encrypted),
        model=db_row.model,
        capabilities=db_row.capabilities_json or {},
        role=db_row.role,
    )


def get_model_by_role(user_id: str, role: str = "primary") -> ModelCfg | None:
    """按角色取启用中的模型；某行密文损坏时跳过该行（记日志），不让设置/状态接口 500。"""
    from ...services.crypto import decrypt
    with get_session() as s:
        rows = (s.query(ModelConfig)
                .filter(ModelConfig.user_id == user_id,
                        ModelConfig.role == role,
                        ModelConfig.is_active.is_(True))
                .all())
        for row in rows:
            try:
                return load_model_cfg(row)
            except ValueError as e:  # 密文格式损坏：跳过，不拖垮整体
                log.warning("模型配置 %s(%s) 解密失败，已跳过：%s",
                            row.id, row.model, e)
        return None


def require_primary(user_id: str) -> ModelCfg:
    cfg = get_model_by_role(user_id, "primary")
    if cfg is None:
        raise NoModelConfigured(
            "尚未配置模型。请到「设置 → 模型与密钥」添加一个 OpenAI 兼容配置"
            "（base_url + api_key + 模型名），保存后即可开始对话。")
    return cfg


def mask_cfg(cfg: ModelCfg) -> dict:
    return {"id": cfg.id, "provider": cfg.provider, "base_url": cfg.base_url,
            "model": cfg.model, "role": cfg.role, "api_key_masked": mask(cfg.api_key),
            "capabilities": cfg.capabilities}
