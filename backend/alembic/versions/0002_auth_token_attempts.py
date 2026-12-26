"""count wrong guesses on emailed codes

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26 11:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The server default keeps the previous release working while a new one is being deployed.
    op.add_column('auth_tokens', sa.Column('attempts', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('auth_tokens', 'attempts')
