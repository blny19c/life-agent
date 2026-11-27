"""Life Agent 后端入口。python -m app 一键启动（后端 + 静态托管前端 build）。"""
from __future__ import annotations

import mimetypes
from pathlib import Path

# Windows 注册表常把 .js 记成 text/plain，导致 ES module 被浏览器拒绝（控制台
# 报 "Expected a JavaScript module ... MIME type text/plain"）。这里显式覆盖。
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import auth_api, chat, context, conversations, profile, schedule, settings as settings_api
from .config import get_config
from .models.db import Base, get_engine, init_db
from .observability import setup_logging

logger = setup_logging()


def create_app() -> FastAPI:
    cfg = get_config()
    init_db()
    app = FastAPI(title=cfg.get("app.name", "Life Agent"),
                  version="0.1.0", docs_url="/api/docs")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],        # 局域网自用；上公网前必须收敛
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (chat.router, conversations.router, settings_api.router,
              context.router, profile.router, schedule.router, auth_api.router):
        app.include_router(r)

    # 0.9.0 多用户认证：multi_user 模式下校验令牌并注入请求级用户上下文
    # 认证只管 /api/* 数据接口；页面与静态资源公开（应用自身不含用户数据，
    # 登录由前端 AuthModal 完成——否则 index.html 被 401 拦下就是黑屏）
    from .auth import resolve_request_user, set_current_user
    from fastapi.responses import JSONResponse

    @app.middleware("http")
    async def _auth_middleware(request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)
        if path.startswith(("/api/auth", "/api/health", "/api/docs", "/openapi.json")):
            return await call_next(request)
        auth_header = request.headers.get("authorization")
        user_id, err = resolve_request_user(cfg, auth_header)
        if err:
            return JSONResponse({"detail": err}, status_code=401)
        set_current_user(user_id)
        return await call_next(request)

    @app.get("/api/health")
    async def health():
        return {"ok": True, "app": "life-agent", "city": cfg.city}

    # 静态托管前端构建产物（web/dist），单端口局域网访问
    dist = cfg.root / "web" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa(full_path: str):
            candidate = dist / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            # index.html 不缓存：构建换 hash 后旧入口会导致白屏
            return FileResponse(dist / "index.html",
                                headers={"Cache-Control": "no-store"})
    else:
        logger.warning("web/dist 不存在——前端未构建，仅 API 可用（/api/docs）")

    @app.on_event("startup")
    async def _startup():
        logger.info("Life Agent 启动：city=%s weather.mode=%s",
                    cfg.city, cfg.get("providers.weather.mode"))
        _backup_db()

    return app


def _backup_db(keep: int = 10) -> None:
    """启动时自动备份 SQLite（WAL 安全：用 sqlite backup API），保留最近 keep 份。"""
    import sqlite3
    from datetime import datetime as _dt
    _cfg = get_config()
    src = Path(_cfg.root) / _cfg.get("app.data_dir", "data") / "life_agent.db"
    if not src.exists():
        return
    bak_dir = src.parent / "backups"
    bak_dir.mkdir(parents=True, exist_ok=True)
    dst = bak_dir / f"life_agent_{_dt.now():%Y%m%d_%H%M%S}.db"
    try:
        with sqlite3.connect(src) as con, sqlite3.connect(dst) as out:
            con.backup(out)
        olds = sorted(bak_dir.glob("life_agent_*.db"))
        for old in olds[:-keep]:
            old.unlink(missing_ok=True)
        logger.info("数据库已备份：%s", dst.name)
    except sqlite3.Error as e:
        logger.warning("数据库备份失败（不阻断启动）：%s", e)


app = create_app()


def main():
    import uvicorn
    cfg = get_config()
    # http="h11"：本机 httptools 包损坏（空壳），h11 纯 Python 实现且行为一致
    uvicorn.run("app.main:app", host=cfg.get("app.host", "0.0.0.0"),
                port=int(cfg.get("app.port", 8000)), log_level="info", http="h11")


if __name__ == "__main__":
    main()
