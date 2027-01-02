"""switch_users_to_firebase_uid

Revision ID: 0002
Revises: 0001
Create Date: 2027-01-02 17:20:37.189275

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
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column('firebase_uid', sa.Text(), nullable=False),
        schema='public',
    )
    op.create_unique_constraint(
        'uq_users_firebase_uid',
        'users',
        ['firebase_uid'],
        schema='public',
    )
    op.drop_constraint(
        'ck_users_auth_required',
        'users',
        schema='public',
        type_='check',
    )
    op.drop_column('users', 'password_hash', schema='public')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        'users',
        sa.Column('password_hash', sa.Text(), autoincrement=False, nullable=True),
        schema='public',
    )
    op.create_check_constraint(
        'ck_users_auth_required',
        'users',
        'is_guest = TRUE OR (email IS NOT NULL AND password_hash IS NOT NULL)',
        schema='public',
    )
    op.drop_constraint(
        'uq_users_firebase_uid',
        'users',
        schema='public',
        type_='unique',
    )
    op.drop_column('users', 'firebase_uid', schema='public')