"""Persistent TTS translation audio usage ledger for quota accounting.

Tracks application-level TTS quota usage so that quota reservations survive
application restarts and are safe across concurrent workers/processes.

Usage kind:
  - confirmed: provider accepted the request and audio was persisted
  - estimated: reservation made but outcome not yet confirmed (timeout/in-flight)
  - unknown: provider outcome cannot be determined (timeout after request sent)

The ledger is an application-level safety budget; it does NOT reflect the
provider's real-time quota and is never exposed to the frontend.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_tts_quota_usage"
down_revision = "0004_chat_message_retrievals"
branch_labels = None
depends_on = None

QUOTA_PERIODS = ("daily", "monthly")
USAGE_KINDS = ("confirmed", "estimated", "unknown")
JOB_STATUSES = ("pending", "completed", "failed", "cancelled")


def upgrade() -> None:
    op.create_table(
        "tts_quota_usage",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("period", sa.String(16), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("surah_number", sa.SmallInteger, nullable=True),
        sa.Column("ayah_number", sa.SmallInteger, nullable=True),
        sa.Column("estimated_chars", sa.Integer, nullable=False, server_default="0"),
        sa.Column("actual_chars", sa.Integer, nullable=True),
        sa.Column("request_count", sa.Integer, nullable=False, server_default="1"),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("failure_category", sa.String(64), nullable=True),
        sa.Column(
            "usage_kind",
            sa.String(16),
            nullable=False,
            server_default="estimated",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "period IN ('daily', 'monthly')",
            name="ck_tts_quota_usage_period",
        ),
        sa.CheckConstraint(
            "usage_kind IN ('confirmed', 'estimated', 'unknown')",
            name="ck_tts_quota_usage_kind",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'failed', 'cancelled')",
            name="ck_tts_quota_usage_status",
        ),
        sa.CheckConstraint(
            "estimated_chars >= 0", name="ck_tts_quota_usage_estimated_chars"
        ),
        sa.CheckConstraint(
            "actual_chars IS NULL OR actual_chars >= 0",
            name="ck_tts_quota_usage_actual_chars",
        ),
        sa.CheckConstraint(
            "request_count >= 0", name="ck_tts_quota_usage_request_count"
        ),
        sa.CheckConstraint(
            "surah_number IS NULL OR surah_number BETWEEN 1 AND 114",
            name="ck_tts_quota_usage_surah",
        ),
        sa.CheckConstraint(
            "ayah_number IS NULL OR ayah_number BETWEEN 1 AND 286",
            name="ck_tts_quota_usage_ayah",
        ),
        sa.UniqueConstraint(
            "job_id",
            "ayah_number",
            name="uq_tts_quota_usage_job_ayah",
        ),
    )
    op.create_index(
        "idx_tts_quota_usage_provider_model_period",
        "tts_quota_usage",
        ["provider", "model", "period"],
    )
    op.create_index(
        "idx_tts_quota_usage_job_id",
        "tts_quota_usage",
        ["job_id"],
    )
    op.create_index(
        "idx_tts_quota_usage_created_at",
        "tts_quota_usage",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_tts_quota_usage_created_at", table_name="tts_quota_usage"
    )
    op.drop_index(
        "idx_tts_quota_usage_job_id", table_name="tts_quota_usage"
    )
    op.drop_index(
        "idx_tts_quota_usage_provider_model_period",
        table_name="tts_quota_usage",
    )
    op.drop_table("tts_quota_usage")
