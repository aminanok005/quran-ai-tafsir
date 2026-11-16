"""fix quota unique constraint

Revision ID: 870cf42c57c2
Revises: 980bcf71e49c
Create Date: 2026-11-15 03:16:35.100254+00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '870cf42c57c2'
down_revision: Union[str, None] = '980bcf71e49c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The unique constraint uq_tts_quota_usage_job_ayah should include period
    # to allow the same job_id and ayah for different periods (daily vs monthly).
    op.drop_constraint(
        "uq_tts_quota_usage_job_ayah",
        "tts_quota_usage",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_tts_quota_usage_job_ayah_period",
        "tts_quota_usage",
        ["job_id", "ayah_number", "period"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_tts_quota_usage_job_ayah_period",
        "tts_quota_usage",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_tts_quota_usage_job_ayah",
        "tts_quota_usage",
        ["job_id", "ayah_number"],
    )