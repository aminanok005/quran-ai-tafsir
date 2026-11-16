"""fix quota period check constraint

Revision ID: 980bcf71e49c
Revises: 0005_tts_quota_usage
Create Date: 2026-11-15 03:15:27.382899+00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '980bcf71e49c'
down_revision: Union[str, None] = '0005_tts_quota_usage'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The check constraint ck_tts_quota_usage_period incorrectly expects
    # period to be 'daily' or 'monthly' as literal strings, but the code
    # uses actual date strings like '2026-11-15' and '2026-11'.
    # Drop this constraint since period stores the actual period date string.
    op.drop_constraint(
        "ck_tts_quota_usage_period",
        "tts_quota_usage",
        type_="check",
    )


def downgrade() -> None:
    op.create_check_constraint(
        "ck_tts_quota_usage_period",
        "tts_quota_usage",
        "period IN ('daily', 'monthly')",
    )