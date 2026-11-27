"""全部表定义。多租户预埋：所有业务表带 user_id。

Postgres 切换：只改连接串；JSON 列可改 JSONB，无业务改动。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _now() -> datetime:
    return datetime.now()


class User(Base):
    __tablename__ = "users"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="新对话")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))              # user / assistant / tool
    content: Mapped[str] = mapped_column(Text, default="")
    tool_calls_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cards_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class SettingKV(Base):
    """键值型用户设置：城市 / 主题 / provider.mode 覆盖 / 功能开关覆盖。"""
    __tablename__ = "settings"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[dict] = mapped_column(JSON)


class ModelConfig(Base):
    """BYOK 模型配置，可多套并存，按 role 指定主/备/轻模型。"""
    __tablename__ = "model_configs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    provider: Mapped[str] = mapped_column(String(40))          # openai_compatible / anthropic / gemini
    base_url: Mapped[str] = mapped_column(String(300))
    api_key_encrypted: Mapped[str] = mapped_column(Text)       # DPAPI/AES-GCM 密文，不落明文
    model: Mapped[str] = mapped_column(String(100))
    capabilities_json: Mapped[dict] = mapped_column(JSON, default=dict)  # {tool_calling, vision, long_context}
    role: Mapped[str] = mapped_column(String(16), default="primary")     # primary / fallback / light
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Profile(Base):
    """M1 用户档案（第 2 批启用，建表先到位）。"""
    __tablename__ = "profiles"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    structured_json: Mapped[dict] = mapped_column(JSON, default=dict)
    free_text: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class ScheduleEvent(Base):
    """M5 日程（第 4 批启用，建表先到位）。"""
    __tablename__ = "schedule_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    needs_travel: Mapped[bool] = mapped_column(Boolean, default=False)
    importance: Mapped[int] = mapped_column(Integer, default=2)          # 1-3
    source: Mapped[str] = mapped_column(String(16), default="manual")    # ics|csv|text|manual
    repeat: Mapped[str] = mapped_column(String(16), default="none")      # none | weekly
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class RecommendationLog(Base):
    """情景记忆：最近推荐（防重复）。"""
    __tablename__ = "recommendation_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))              # outfit|recipe|restaurant
    payload_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class LLMLog(Base):
    __tablename__ = "llm_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    conversation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model: Mapped[str] = mapped_column(String(100))
    purpose: Mapped[str] = mapped_column(String(40))           # chat / tool / light
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ToolLog(Base):
    __tablename__ = "tool_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    conversation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tool_name: Mapped[str] = mapped_column(String(60))
    args_json: Mapped[dict] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error_kind: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MemoryNote(Base):
    """A3 长期记忆：对话沉淀的偏好/经历/约定（轻任务模型自动摘要）。"""
    __tablename__ = "memory_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="preference")  # preference|experience|commitment
    content: Mapped[str] = mapped_column(Text)
    source_msg_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

class CardFeedback(Base):
    """B4 卡片反馈：👍/👎 闭环（餐厅过滤/推荐参考）。"""
    __tablename__ = "card_feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    card_type: Mapped[str] = mapped_column(String(20))          # restaurant|recipe|outfit
    ref_name: Mapped[str] = mapped_column(String(120))           # 商店名/菜名/风格
    verdict: Mapped[str] = mapped_column(String(8))              # up | down
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

class UserAuth(Base):
    """0.9.0 多用户登录凭证（username 唯一；user_id 即业务隔离键）。"""
    __tablename__ = "user_auth"
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
