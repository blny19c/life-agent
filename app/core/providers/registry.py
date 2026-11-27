"""Provider 注册表：业务层唯一入口 get_provider("weather")。"""
from __future__ import annotations

from functools import lru_cache

from ...config import get_config
from .base import BaseProvider, ProviderError, ProviderNotConfigured  # noqa: F401
from .weather.base import MockWeatherProvider, RealWeatherProvider
from .places.base import MockPlacesProvider, RealPlacesProvider
from .distance.base import MockDistanceProvider, RealDistanceProvider

_REGISTRY = {
    "weather": {
        "mock": MockWeatherProvider,
        "real": RealWeatherProvider,
    },
    "places": {
        "mock": MockPlacesProvider,
        "real": RealPlacesProvider,
    },
    "distance": {
        "mock": MockDistanceProvider,
        "real": RealDistanceProvider,
    },
}


@lru_cache(maxsize=16)
def get_provider(name: str) -> BaseProvider:
    cfg = get_config()
    mode = cfg.get(f"providers.{name}.mode", "mock")
    entry = _REGISTRY.get(name)
    if not entry:
        raise ProviderError(f"未注册的 Provider：{name}")
    cls = entry.get(mode)
    if cls is None:
        raise ProviderNotConfigured(f"Provider {name} 不支持模式 {mode}")
    return cls(cfg)
