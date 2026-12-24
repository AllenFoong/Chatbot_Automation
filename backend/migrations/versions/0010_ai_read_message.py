"""AI 读到病人的哪一条消息（D85）

- conversations.ai_read_message_id：AI 回复（或员工交回 AI）时，病人最后一条已经看过的消息。之后的才是「还没回」。
  已经有的对话：后面已经有人回过的，算看过了

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-24 16:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('conversations', sa.Column('ai_read_message_id', sa.Integer(), nullable=True))
    op.execute("""
        UPDATE conversations c SET ai_read_message_id = (
            SELECT max(m.id) FROM messages m
            WHERE m.conversation_id = c.id AND m.sender = 'CUSTOMER'
              AND m.id < (SELECT max(a.id) FROM messages a
                          WHERE a.conversation_id = c.id AND a.sender <> 'CUSTOMER'))
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('conversations', 'ai_read_message_id')
