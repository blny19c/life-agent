"""0.9.0 认证路由：注册（邀请码）/ 登录 / 当前用户。"""
from __future__ import annotations

import re

import yaml
from fastapi import APIRouter, HTTPException

from ..auth import hash_password, make_token, verify_password
from ..config import get_config
from ..models.db import get_session
from ..models.tables import User, UserAuth

router = APIRouter(prefix="/api/auth", tags=["auth"])

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_\u4e00-\u9fa5]{2,24}$")


def _load_invite_codes() -> list[str]:
    """邀请码实时读 yaml 文件（绕过 lru 缓存）——生成即生效，无需重启。"""
    cfg = get_config()
    path = cfg.root / "config" / "default.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return [str(c) for c in (data.get("auth", {}).get("invite_codes") or [])]
    except (OSError, yaml.YAMLError):
        return []


def _consume_invite(code: str) -> None:
    """邀请码一次性：用后从 yaml 移除（实时读写，不经过 lru 缓存）。"""
    codes = _load_invite_codes()
    if code not in codes:
        raise HTTPException(403, "邀请码无效")
    codes.remove(code)
    cfg = get_config()
    path = cfg.root / "config" / "default.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["auth"]["invite_codes"] = codes
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                    encoding="utf-8")


@router.post("/register")
def register(body: dict):
    cfg = get_config()
    if cfg.get("auth.mode", "single_user") != "multi_user":
        raise HTTPException(400, "当前为单用户模式，无需注册")
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    invite = (body.get("invite") or "").strip()
    if not _USERNAME_RE.match(username):
        raise HTTPException(400, "用户名需 2-24 位（中文/字母/数字/下划线）")
    if len(password) < 6:
        raise HTTPException(400, "密码至少 6 位")
    _consume_invite(invite)

    with get_session() as s:
        if s.query(UserAuth).filter(UserAuth.username == username).first():
            raise HTTPException(400, "用户名已存在")
        # users 表补行（业务外键的锚点）
        if not s.get(User, username):
            s.add(User(user_id=username))
        s.add(UserAuth(user_id=username, username=username,
                       password_hash=hash_password(password)))
        s.commit()

    token = make_token(cfg, username, int(cfg.get("auth.session_days", 30)))
    return {"ok": True, "token": token, "user_id": username}


@router.post("/login")
def login(body: dict):
    cfg = get_config()
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    with get_session() as s:
        row = s.query(UserAuth).filter(UserAuth.username == username).first()
    if row is None or not verify_password(password, row.password_hash):
        raise HTTPException(401, "用户名或密码错误")
    token = make_token(cfg, username, int(cfg.get("auth.session_days", 30)))
    return {"ok": True, "token": token, "user_id": username}


@router.get("/mode")
def auth_mode():
    cfg = get_config()
    return {"mode": cfg.get("auth.mode", "single_user")}
