"""为按所有者和会话读取聊天历史补齐组合索引。"""

from alembic import op

revision = "0043_chat_history_indexes"
down_revision = "0042_memory_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """添加会话归属和消息历史排序索引。"""
    op.create_index("ix_chat_sessions_tenant_owner", "chat_sessions", ["tenant_id", "owner_id"])
    op.create_index(
        "ix_chat_messages_tenant_session_created_id",
        "chat_messages",
        ["tenant_id", "session_id", "created_at", "id"],
    )


def downgrade() -> None:
    """移除本次新增的两个索引。"""
    op.drop_index("ix_chat_messages_tenant_session_created_id", table_name="chat_messages")
    op.drop_index("ix_chat_sessions_tenant_owner", table_name="chat_sessions")
