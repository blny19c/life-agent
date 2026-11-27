"""数据库引擎与会话。SQLite WAL，预留 Postgres 切换（只改连接串）。"""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from ..config import get_config


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        cfg = get_config()
        db_path = cfg.db_path
        _engine = create_engine(
            f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

        @event.listens_for(_engine, "connect")
        def _set_wal(dbapi_conn, _):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_session():
    get_engine()
    return _SessionLocal()


def init_db():
    from . import tables  # noqa: F401 确保模型注册
    get_engine()
    Base.metadata.create_all(_engine)
    # 单用户直通：保证 local 用户存在（多租户预埋的外键要求）
    from ..config import get_config
    from .tables import User
    with _SessionLocal() as s:
        uid = get_config().user_id
        if s.get(User, uid) is None:
            s.add(User(user_id=uid))
            s.commit()


# 便捷再导出：模型表可从 db 直接 import（tables → db 单向依赖，无循环）
from .tables import (Base as _Base,  # noqa: F401
                     Conversation, LLMLog, Message, ModelConfig, Profile,
                     RecommendationLog, ScheduleEvent, SettingKV, ToolLog, User)
