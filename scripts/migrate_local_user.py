"""把 local 账号的全部数据迁移到指定用户（公网部署前，绑定你自己的云端账号）。

用法：python scripts/migrate_local_user.py 目标用户名
前提：目标用户已通过邀请码注册（user_auth 表存在该 user_id）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.models.db import init_db, get_session  # noqa: E402
from app.models.tables import (CardFeedback, Conversation, MemoryNote,  # noqa: E402
                               Message, ProfileTable if False else None)

init_db()
if len(sys.argv) < 2:
    print("用法: python scripts/migrate_local_user.py 目标用户名")
    sys.exit(1)
target = sys.argv[1]

from sqlalchemy import text  # noqa: E402

TABLES = ["profiles", "schedule_events", "conversations", "messages",
          "settings", "model_configs", "memory_notes", "card_feedback",
          "recommendation_log", "tool_logs", "llm_logs"]

with get_session() as s:
    exists = s.execute(text("select 1 from user_auth where username=:u"),
                       {"u": target}).scalar()
    if not exists:
        print(f"账号 {target} 不存在，请先在登录页注册（用邀请码）。")
        sys.exit(1)
    moved = 0
    for tb in TABLES:
        try:
            r = s.execute(text(f"update {tb} set user_id=:t where user_id='local'"),
                          {"t": target})
            moved += r.rowcount or 0
        except Exception:  # noqa: BLE001 个别表无 user_id 列则跳过
            pass
    s.commit()
print(f"迁移完成：local → {target}，共 {moved} 行")
