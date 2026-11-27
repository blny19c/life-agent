"""Provider 抽象层：接口 + mock 实现 + real 空壳 + 注册表。

业务层只通过 get_provider() 拿接口实例，绝不 import 具体厂商。
mode=mock|real 由配置一键切换，业务代码零改动。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class ProviderError(Exception):
    """Provider 层统一异常：message 面向用户，可读。"""


class ProviderNotConfigured(ProviderError):
    """真实实现未接入 / 缺配置时抛出，由上层降级。"""


class BaseProvider:
    """所有 Provider 的公共能力：fixture 加载 + TTL 内存缓存。"""

    def __init__(self, cfg):
        self.cfg = cfg  # app.config.Config
        self._cache: dict[str, tuple[float, Any]] = {}

    # -- 缓存 -----------------------------------------------------------
    def cache_get(self, key: str) -> Any | None:
        hit = self._cache.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        if hit:
            del self._cache[key]
        return None

    def cache_put(self, key: str, value: Any, ttl_s: int) -> None:
        self._cache[key] = (time.time() + ttl_s, value)

    # -- fixture --------------------------------------------------------
    @staticmethod
    def load_fixture(cfg, name: str) -> dict:
        path = Path(cfg.root) / "fixtures" / name
        return json.loads(path.read_text(encoding="utf-8"))
