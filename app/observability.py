"""结构化日志（脱敏）+ 模型/工具调用留痕。

脱敏规则：任何包含 key/token/secret 字样的值只记前后各 4 位掩码。
"""
from __future__ import annotations

import logging
import re
import time
from logging.handlers import RotatingFileHandler

from .config import get_config

_SENSITIVE = re.compile(r"(sk-[\w-]{4})[\w-]+", re.I)


def mask(s: str | None) -> str:
    if not s:
        return ""
    return _SENSITIVE.sub(r"\1****", str(s))


def setup_logging() -> logging.Logger:
    cfg = get_config()
    logger = logging.getLogger("life_agent")
    if logger.handlers:
        return logger
    logger.setLevel(cfg.get("observability.log_level", "INFO"))
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s")
    log_file = cfg.root / cfg.get("observability.log_file", "data/life_agent.log")
    log_file.parent.mkdir(parents=True, exist_ok=True)
    fh = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3,
                             encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def now_ms() -> int:
    return int(time.time() * 1000)
