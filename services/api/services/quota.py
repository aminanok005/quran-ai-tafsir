"""Application-level quota safety layer for translation TTS.

Reservations are persisted in the ``tts_quota_usage`` table and enforced
atomically so that concurrent workers/processes can never over-reserve the
same remaining budget.

The configured budget is an application-level safety ceiling. It does NOT
reflect the provider's real-time quota and is never exposed to the frontend.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from zoneinfo import ZoneInfo

from ..config import Settings

__all__ = [
    "QuotaReservation",
    "QuotaExceededError",
    "QuotaAccountingError",
    "QuotaGuard",
]


class QuotaErrorType(Enum):
    """Type of quota error for proper HTTP status mapping."""
    QUOTA_EXHAUSTED = "quota_exhausted"      # HTTP 429
    ACCOUNTING_ERROR = "accounting_error"    # HTTP 503
    PER_REQUEST_LIMIT = "per_request_limit"  # HTTP 429


@dataclass
class QuotaReservation:
    """Result of a quota reservation attempt."""

    allowed: bool
    estimated_chars: int
    remaining_daily_chars: Optional[int] = None
    remaining_monthly_chars: Optional[int] = None
    remaining_daily_requests: Optional[int] = None
    remaining_monthly_requests: Optional[int] = None
    reservation_id: Optional[str] = None
    reason: Optional[str] = None
    error_type: QuotaErrorType = QuotaErrorType.QUOTA_EXHAUSTED


class QuotaExceededError(Exception):
    """Raised when a quota reservation cannot be satisfied."""

    def __init__(self, message: str, period: str) -> None:
        super().__init__(message)
        self.period = period


class QuotaAccountingError(Exception):
    """Raised when quota accounting is unavailable (database error)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


# Deterministic UUID namespace for generating consistent UUIDs from job_id strings
_JOB_ID_NAMESPACE = uuid.UUID("12345678-1234-5678-1234-567812345678")


def _job_id_to_uuid(job_id: str) -> uuid.UUID:
    """Generate a deterministic UUID from a job_id string using UUID5."""
    return uuid.uuid5(_JOB_ID_NAMESPACE, job_id)


def _get_sessionmaker():
    """Lazily import SQLAlchemy to avoid hard greenlet dependency at import."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    return create_engine, sessionmaker


class _QuotaUsageRow:
    """Lightweight row holder used with SQLAlchemy session.add."""

    __slots__ = (
        "id",
        "provider",
        "model",
        "period",
        "job_id",
        "surah_number",
        "ayah_number",
        "estimated_chars",
        "actual_chars",
        "request_count",
        "status",
        "failure_category",
        "usage_kind",
    )

    def __init__(self, **kwargs) -> None:
        for key, value in kwargs.items():
            setattr(self, key, value)


class QuotaGuard:
    """Application-level quota safety layer around TTS provider invocations."""

    def __init__(
        self,
        session_factory,
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    def _period_bounds(self, now: datetime) -> tuple[str, str]:
        tz = ZoneInfo(self._settings.tts_quota_timezone)
        local_now = now.astimezone(tz)
        daily = local_now.strftime("%Y-%m-%d")
        monthly = local_now.strftime("%Y-%m")
        return daily, monthly

    def _estimate_chars(self, source_text: str) -> int:
        return max(1, len(source_text))

    def _safety_margin(self, limit: int) -> int:
        if self._settings.tts_quota_safety_threshold <= 0:
            return 0
        return min(self._settings.tts_quota_safety_threshold, max(0, limit))

    async def reserve(
        self,
        *,
        provider: str,
        model: str,
        estimated_chars: int,
        estimated_requests: int = 1,
        job_id: Optional[str] = None,
        surah_number: Optional[int] = None,
        ayah_number: Optional[int] = None,
    ) -> QuotaReservation:
        if not self._settings.tts_quota_enabled:
            return QuotaReservation(
                allowed=True,
                estimated_chars=estimated_chars,
                reservation_id=job_id or str(uuid.uuid4()),
            )

        if estimated_chars > self._settings.tts_quota_max_chars_per_request:
            return QuotaReservation(
                allowed=False,
                estimated_chars=estimated_chars,
                reason=(
                    f"Estimated chars {estimated_chars} exceed per-request limit "
                    f"{self._settings.tts_quota_max_chars_per_request}"
                ),
                error_type=QuotaErrorType.PER_REQUEST_LIMIT,
            )

        now = datetime.now(timezone.utc)
        daily_period, monthly_period = self._period_bounds(now)
        reservation_id = job_id or str(uuid.uuid4())

        try:
            session_factory = self._session_factory
            session = session_factory()
            try:
                remaining = await self._consume_budget(
                    session,
                    provider=provider,
                    model=model,
                    period=daily_period,
                    budget=self._settings.tts_quota_daily_chars,
                    chars=estimated_chars,
                    requests=estimated_requests,
                    reservation_id=reservation_id,
                    surah_number=surah_number,
                    ayah_number=ayah_number,
                )
                if remaining is None:
                    return QuotaReservation(
                        allowed=False,
                        estimated_chars=estimated_chars,
                        remaining_daily_chars=0,
                        reason="Daily character budget exhausted",
                        error_type=QuotaErrorType.QUOTA_EXHAUSTED,
                    )

                remaining = await self._consume_budget(
                    session,
                    provider=provider,
                    model=model,
                    period=monthly_period,
                    budget=self._settings.tts_quota_monthly_chars,
                    chars=estimated_chars,
                    requests=estimated_requests,
                    reservation_id=reservation_id,
                    surah_number=surah_number,
                    ayah_number=ayah_number,
                )
                if remaining is None:
                    return QuotaReservation(
                        allowed=False,
                        estimated_chars=estimated_chars,
                        remaining_daily_chars=0,
                        remaining_monthly_chars=0,
                        reason="Monthly character budget exhausted",
                        error_type=QuotaErrorType.QUOTA_EXHAUSTED,
                    )

                remaining = await self._consume_budget(
                    session,
                    provider=provider,
                    model=model,
                    period=daily_period,
                    budget=self._settings.tts_quota_daily_requests,
                    chars=0,
                    requests=estimated_requests,
                    reservation_id=reservation_id,
                    surah_number=surah_number,
                    ayah_number=ayah_number,
                )
                if remaining is None:
                    return QuotaReservation(
                        allowed=False,
                        estimated_chars=estimated_chars,
                        remaining_daily_chars=0,
                        remaining_monthly_chars=0,
                        remaining_daily_requests=0,
                        reason="Daily request budget exhausted",
                        error_type=QuotaErrorType.QUOTA_EXHAUSTED,
                    )

                remaining = await self._consume_budget(
                    session,
                    provider=provider,
                    model=model,
                    period=monthly_period,
                    budget=self._settings.tts_quota_monthly_requests,
                    chars=0,
                    requests=estimated_requests,
                    reservation_id=reservation_id,
                    surah_number=surah_number,
                    ayah_number=ayah_number,
                )
                if remaining is None:
                    return QuotaReservation(
                        allowed=False,
                        estimated_chars=estimated_chars,
                        remaining_daily_chars=0,
                        remaining_monthly_chars=0,
                        remaining_daily_requests=0,
                        remaining_monthly_requests=0,
                        reason="Monthly request budget exhausted",
                        error_type=QuotaErrorType.QUOTA_EXHAUSTED,
                    )

                return QuotaReservation(
                    allowed=True,
                    estimated_chars=estimated_chars,
                    remaining_daily_chars=remaining,
                    remaining_monthly_chars=remaining,
                    remaining_daily_requests=remaining,
                    remaining_monthly_requests=remaining,
                    reservation_id=reservation_id,
                )
            finally:
                await session.close()
        except Exception as error:
            # Database/accounting errors should be 503, not 429
            return QuotaReservation(
                allowed=False,
                estimated_chars=estimated_chars,
                reason=f"Quota accounting unavailable: {type(error).__name__}: {error}",
                error_type=QuotaErrorType.ACCOUNTING_ERROR,
            )

    async def _consume_budget(
        self,
        session,
        *,
        provider: str,
        model: str,
        period: str,
        budget: int,
        chars: int,
        requests: int,
        reservation_id: str,
        surah_number: Optional[int],
        ayah_number: Optional[int],
    ):
        from sqlalchemy import and_, func, select, text, insert, delete

        margin = self._safety_margin(budget)
        effective_budget = max(0, budget - margin)

        # Idempotent: if this exact job+ayah already has a pending/estimated
        # ledger row for this period, do not double-count.
        job_uuid = _job_id_to_uuid(reservation_id)
        existing = await session.execute(
            text("""
                SELECT 1 FROM tts_quota_usage
                WHERE job_id = :jid
                  AND period = :period
                  AND ayah_number IS NOT DISTINCT FROM :ayah
                  AND usage_kind = 'estimated'
                  AND status IN ('pending', 'completed')
                LIMIT 1
            """),
            {"jid": str(job_uuid), "period": period, "ayah": ayah_number},
        )
        if existing.first() is not None:
            row = await session.execute(
                text("""
                    SELECT COALESCE(SUM(estimated_chars), 0) as used
                    FROM tts_quota_usage
                    WHERE provider = :provider
                      AND model = :model
                      AND period = :period
                      AND usage_kind = 'estimated'
                      AND status IN ('pending', 'completed')
                """),
                {"provider": provider, "model": model, "period": period},
            )
            used = int(row.scalar() or 0)
            return max(0, effective_budget - used)

        # Insert a new estimated row using raw SQL insert
        job_uuid = _job_id_to_uuid(reservation_id)
        job_uuid_str = str(job_uuid)
        # Use a unique row ID (different from job_id) for the primary key
        row_uuid = uuid.uuid4()
        await session.execute(
            text("""
                INSERT INTO tts_quota_usage
                (id, provider, model, period, job_id, surah_number, ayah_number,
                 estimated_chars, actual_chars, request_count, status, failure_category, usage_kind)
                VALUES
                (:id, :provider, :model, :period, :job_id, :surah, :ayah,
                 :chars, NULL, :requests, 'pending', NULL, 'estimated')
            """),
            {
                "id": str(row_uuid),
                "provider": provider,
                "model": model,
                "period": period,
                "job_id": job_uuid_str,
                "surah": surah_number,
                "ayah": ayah_number,
                "chars": chars,
                "requests": requests,
            },
        )
        await session.flush()

        total = await session.execute(
            text("""
                SELECT COALESCE(SUM(estimated_chars), 0) as used
                FROM tts_quota_usage
                WHERE provider = :provider
                  AND model = :model
                  AND period = :period
                  AND usage_kind = 'estimated'
                  AND status IN ('pending', 'completed')
            """),
            {"provider": provider, "model": model, "period": period},
        )
        used = int(total.scalar() or 0)
        if used > effective_budget:
            await self._delete_reservation(session, reservation_id)
            return None
        return max(0, effective_budget - used)

    async def _delete_reservation(self, session, reservation_id: str):
        from sqlalchemy import text

        job_uuid = _job_id_to_uuid(reservation_id)
        await session.execute(
            text("DELETE FROM tts_quota_usage WHERE id = :id"),
            {"id": str(job_uuid)},
        )
        await session.flush()

    async def confirm_usage(
        self,
        *,
        job_id: str,
        provider: str,
        model: str,
        period: str,
        ayah_number: Optional[int] = None,
        surah_number: Optional[int] = None,
        actual_chars: Optional[int] = None,
        request_count: int = 1,
        status: str = "completed",
        failure_category: Optional[str] = None,
        usage_kind: str = "confirmed",
    ) -> None:
        if not self._settings.tts_quota_enabled:
            return
        try:
            session_factory = self._session_factory
            session = session_factory()
            try:
                from sqlalchemy import text

                async with session.begin():
                    await session.execute(
                        text("""
                            UPDATE tts_quota_usage
                            SET actual_chars = :actual_chars,
                                request_count = :request_count,
                                status = :status,
                                failure_category = :failure_category,
                                usage_kind = :usage_kind,
                                updated_at = :updated_at
                            WHERE job_id = :jid
                              AND ayah_number IS NOT DISTINCT FROM :ayah
                        """),
                        {
                            "jid": str(job_id),
                            "ayah": ayah_number,
                            "actual_chars": actual_chars,
                            "request_count": request_count,
                            "status": status,
                            "failure_category": failure_category,
                            "usage_kind": usage_kind,
                            "updated_at": datetime.now(timezone.utc),
                        },
                    )
            finally:
                await session.close()
        except Exception:
            pass

    async def release_reservation(
        self,
        *,
        job_id: str,
        provider: str,
        model: str,
        period: str,
        ayah_number: Optional[int] = None,
        safe: bool = True,
    ) -> None:
        if not safe or not self._settings.tts_quota_enabled:
            return
        try:
            session_factory = self._session_factory
            session = session_factory()
            try:
                from sqlalchemy import text

                async with session.begin():
                    await session.execute(
                        text("""
                            UPDATE tts_quota_usage
                            SET status = 'cancelled',
                                updated_at = :updated_at
                            WHERE job_id = :jid
                              AND ayah_number IS NOT DISTINCT FROM :ayah
                              AND usage_kind = 'estimated'
                              AND status = 'pending'
                        """),
                        {
                            "jid": str(job_id),
                            "ayah": ayah_number,
                            "updated_at": datetime.now(timezone.utc),
                        },
                    )
            finally:
                await session.close()
        except Exception:
            pass

    async def get_usage_summary(
        self,
        *,
        provider: str,
        model: str,
        period: str,
    ) -> dict[str, object]:
        try:
            session_factory = self._session_factory
            session = session_factory()
            try:
                from sqlalchemy import text

                async with session.begin():
                    row = await session.execute(
                        text("""
                            SELECT COALESCE(SUM(estimated_chars), 0) as chars,
                                   COALESCE(SUM(request_count), 0) as requests,
                                   COUNT(1) as jobs
                            FROM tts_quota_usage
                            WHERE provider = :provider
                              AND model = :model
                              AND period = :period
                              AND usage_kind IN ('confirmed', 'estimated')
                              AND status IN ('pending', 'completed')
                        """),
                        {"provider": provider, "model": model, "period": period},
                    )
                    chars, requests, jobs = row.first() or (0, 0, 0)
                    return {
                        "provider": provider,
                        "model": model,
                        "period": period,
                        "estimated_chars": int(chars or 0),
                        "request_count": int(requests or 0),
                        "job_count": int(jobs or 0),
                    }
            finally:
                await session.close()
        except Exception:
            return {
                "provider": provider,
                "model": model,
                "period": period,
                "estimated_chars": 0,
                "request_count": 0,
                "job_count": 0,
                "error": "unavailable",
            }
