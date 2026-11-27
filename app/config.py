"""配置加载：config/default.yaml + 可选环境变量覆盖（LIFE_AGENT_* 前缀点号路径）。

缺任何配置都不应让应用崩溃——缺密钥时能力未启用，而不是启动失败。
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _deep_get(d: dict, dotted: str, default=None):
    cur = d
    for key in dotted.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _load_dotenv() -> None:
    """加载项目根目录 .env（不覆盖已存在的环境变量）。"""
    path = PROJECT_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


@lru_cache(maxsize=1)
def load_config() -> dict:
    _load_dotenv()
    cfg_path = PROJECT_ROOT / "config" / "default.yaml"
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    # 环境变量覆盖：LIFE_AGENT_PROVIDERS__WEATHER__MODE=real（双下划线 = 点）
    for key, val in os.environ.items():
        if key.startswith("LIFE_AGENT_") and "__" in key:
            dotted = key[len("LIFE_AGENT_"):].lower().replace("__", ".")
            node = cfg
            parts = dotted.split(".")
            for p in parts[:-1]:
                node = node.setdefault(p, {})
            node[parts[-1]] = val
    return cfg


class Config:
    """轻量访问封装。用法: cfg.get("providers.weather.mode")"""

    def __init__(self, raw: dict):
        self.raw = raw
        self.root = PROJECT_ROOT

    def get(self, dotted: str, default=None):
        return _deep_get(self.raw, dotted, default)

    @property
    def user_id(self) -> str:
        """生效用户：multi_user 模式下由认证中间件写入 contextvar；
        single_user 模式恒为配置的 local_user_id。"""
        from .auth import current_user
        cur = current_user()
        if cur:
            return cur
        return self.get("auth.local_user_id", "local")

    @property
    def db_path(self) -> Path:
        p = self.root / self.get("app.data_dir", "data")
        p.mkdir(parents=True, exist_ok=True)
        return p / "life_agent.db"

    @property
    def city(self) -> str:
        """生效城市：用户设置（SettingKV.city）优先，回落 default.yaml。

        历史存量可能是 {"value": "xx"} 包装结构，解包兼容。
        """
        try:
            from .models.db import get_session
            from .models.tables import SettingKV
            with get_session() as s:
                row = (s.query(SettingKV)
                       .filter_by(user_id=self.user_id, key="city").first())
            v = row.value_json if row else None
            if isinstance(v, dict) and "value" in v:
                v = v["value"]
            if isinstance(v, str) and v.strip():
                return v.strip()
        except Exception:  # noqa: BLE001 城市读取失败回落默认，不拖垮请求
            pass
        return self.get("location.default_city", "杭州市")

    def module_enabled(self, module: str) -> bool:
        return bool(self.get(f"modules.{module}", False))


@lru_cache(maxsize=1)
def get_config() -> Config:
    return Config(load_config())


def reload_config() -> None:
    """清掉双层缓存强制重读 yaml（邀请码消耗等运行时改配置的场景）。"""
    get_config.cache_clear()
    load_config.cache_clear()
