"""0.9.0 多用户认证：邀请码注册 + 密码登录 + HMAC 会话令牌。

设计：
- auth.mode = single_user（默认）：一切照旧，全部请求用 local，无登录。
- auth.mode = multi_user：中间件校验 Authorization: Bearer <token>，
  校验通过后把 user_id 写入 contextvar —— Config.user_id 优先读它，
  全部业务代码（services/tools/api）零改动获得多用户隔离。
- 密码：pbkdf2_hmac（stdlib，无新依赖）；令牌：HMAC 签名 username+过期时间。
- 邀请码：config/default.yaml 的 auth.invite_codes，一次性（用后即删）。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

# ---------------------------------------------------------------- 密码

def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


# ---------------------------------------------------------------- 令牌

def _secret(cfg) -> str:
    """会话签名密钥：首次生成写入 data/.secret（重启不变）。"""
    env = os.environ.get("LIFE_AGENT_SESSION_SECRET", "").strip()
    if env:
        return env
    path = Path(cfg.root) / cfg.get("app.data_dir", "data") / ".secret"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    secret = secrets.token_hex(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(secret, encoding="utf-8")
    return secret


def make_token(cfg, user_id: str, days: int = 30) -> str:
    """令牌整体 base64（HTTP header 仅允许 ASCII；中文用户名必须编码）。"""
    import base64
    exp = int(time.time()) + days * 86400
    payload = f"{user_id}|{exp}"
    sig = hmac.new(_secret(cfg).encode(), payload.encode(), hashlib.sha256).hexdigest()
    raw = f"{payload}|{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def parse_token(cfg, token: str) -> str | None:
    """校验令牌，返回 user_id；无效/过期返回 None。"""
    import base64
    try:
        token = base64.urlsafe_b64decode(token.encode()).decode()
    except Exception:  # noqa: BLE001 非 base64 令牌视为无效
        return None
    try:
        user_id, exp, sig = token.split("|")
        if int(exp) < time.time():
            return None
        payload = f"{user_id}|{exp}"
        ok = hmac.compare_digest(
            hmac.new(_secret(cfg).encode(), payload.encode(), hashlib.sha256).hexdigest(),
            sig)
        return user_id if ok else None
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------- 请求级用户上下文

import contextvars

_current_user: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "current_user", default=None)


def set_current_user(user_id: str | None):
    return _current_user.set(user_id)


def current_user() -> str | None:
    return _current_user.get()


# ---------------------------------------------------------------- 中间件辅助

EXEMPT_PREFIXES = ("/api/auth", "/api/health", "/privacy.html",
                   "/assets", "/favicon", "/api/docs", "/openapi.json")


def resolve_request_user(cfg, authorization: str | None) -> tuple[str | None, str | None]:
    """返回 (user_id, error)。multi 模式下校验令牌；single 模式恒 local。"""
    if cfg.get("auth.mode", "single_user") != "multi_user":
        return (cfg.get("auth.local_user_id", "local"), None)
    if not authorization or not authorization.startswith("Bearer "):
        return None, "未登录"
    user_id = parse_token(cfg, authorization[7:].strip())
    if user_id is None:
        return None, "登录已过期，请重新登录"
    return user_id, None
