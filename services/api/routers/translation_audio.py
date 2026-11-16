"""HTTP endpoints for Quran translation audio."""

import asyncio
import httpx
import json
import redis.asyncio as redis
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.engine import Connection
from sqlalchemy.orm import sessionmaker
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from ..config import settings
from ..services.quota import QuotaGuard
from ..services.translation_audio import TranslationAudioService, SURAH_AYAH_COUNTS

router = APIRouter(prefix="/quran/translation-audio", tags=["Quran translation audio"])


def _sync_engine():
    return create_engine(settings.database_url, pool_pre_ping=True)


def _sync_session_factory() -> sessionmaker:
    engine = _sync_engine()
    return sessionmaker(engine, expire_on_commit=False)


def _async_engine():
    # Convert postgresql:// to postgresql+asyncpg:// or sqlite:// to sqlite+aiosqlite://
    db_url = settings.database_url
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif db_url.startswith("sqlite://"):
        db_url = db_url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return create_async_engine(db_url, pool_pre_ping=True)


def _async_session_factory() -> async_sessionmaker:
    engine = _async_engine()
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def _get_session() -> Connection:
    session_factory = _sync_session_factory()
    conn = session_factory()
    try:
        yield conn
    finally:
        conn.close()


def create_translation_audio_service() -> TranslationAudioService:
    return TranslationAudioService(
        settings=settings,
        redis_client=redis.Redis.from_url(settings.redis_url, decode_responses=True),
        http_client=httpx.AsyncClient(),
        quota_guard=QuotaGuard(_async_session_factory(), settings),
        session_factory=_async_session_factory(),
    )


def get_translation_audio_service(request: Request) -> TranslationAudioService:
    service = getattr(request.app.state, "translation_audio_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Translation audio service is unavailable")
    return service


@router.get("/capabilities")
async def get_translation_audio_capabilities(
    service: TranslationAudioService = Depends(get_translation_audio_service),
) -> dict[str, object]:
    return service.capabilities()


@router.get("/quota/summary")
async def get_quota_summary(
    service: TranslationAudioService = Depends(get_translation_audio_service),
) -> dict[str, object]:
    """Get quota usage summary for the current provider/model."""
    if not service.quota_guard or not service.quota_guard._settings.tts_quota_enabled:
        return {
            "enabled": False,
            "daily": {"used_chars": 0, "limit_chars": 0, "remaining_chars": 0, "used_requests": 0, "limit_requests": 0, "remaining_requests": 0},
            "monthly": {"used_chars": 0, "limit_chars": 0, "remaining_chars": 0, "used_requests": 0, "limit_requests": 0, "remaining_requests": 0},
        }
    
    provider = service.settings.tts_model or "gemini"
    model = service.settings.tts_model or "gemini"
    
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(service.settings.tts_quota_timezone)
    now = datetime.now(timezone.utc).astimezone(tz)
    daily_period = now.strftime("%Y-%m-%d")
    monthly_period = now.strftime("%Y-%m")
    
    daily_summary = await service.quota_guard.get_usage_summary(provider=provider, model=model, period=daily_period)
    monthly_summary = await service.quota_guard.get_usage_summary(provider=provider, model=model, period=monthly_period)
    
    daily_limit_chars = service.settings.tts_quota_daily_chars
    daily_limit_requests = service.settings.tts_quota_daily_requests
    monthly_limit_chars = service.settings.tts_quota_monthly_chars
    monthly_limit_requests = service.settings.tts_quota_monthly_requests
    
    daily_used_chars = daily_summary.get("estimated_chars", 0)
    daily_used_requests = daily_summary.get("request_count", 0)
    monthly_used_chars = monthly_summary.get("estimated_chars", 0)
    monthly_used_requests = monthly_summary.get("request_count", 0)
    
    return {
        "enabled": True,
        "daily": {
            "used_chars": daily_used_chars,
            "limit_chars": daily_limit_chars,
            "remaining_chars": max(0, daily_limit_chars - daily_used_chars),
            "used_requests": daily_used_requests,
            "limit_requests": daily_limit_requests,
            "remaining_requests": max(0, daily_limit_requests - daily_used_requests),
        },
        "monthly": {
            "used_chars": monthly_used_chars,
            "limit_chars": monthly_limit_chars,
            "remaining_chars": max(0, monthly_limit_chars - monthly_used_chars),
            "used_requests": monthly_used_requests,
            "limit_requests": monthly_limit_requests,
            "remaining_requests": max(0, monthly_limit_requests - monthly_used_requests),
        },
    }


@router.get("/{surah}/readiness")
async def check_surah_readiness(
    surah: int,
    service: TranslationAudioService = Depends(get_translation_audio_service),
) -> dict[str, object]:
    """Check which ayahs in a surah have translation audio cached."""
    if surah < 1 or surah > 114:
        raise HTTPException(status_code=422, detail="Invalid surah number")
    
    # Get edition from supported editions (default to Thai)
    edition = "th.thai"
    
    try:
        ready, missing = await service.check_surah_ready(surah)
        # Calculate total ayahs in surah
        from ..services.translation_audio import SURAH_AYAH_COUNTS
        total_ayahs = SURAH_AYAH_COUNTS[surah - 1] if surah <= len(SURAH_AYAH_COUNTS) else 0
        return {
            "surah": surah,
            "ready": ready,
            "total_ayahs": total_ayahs,
            "missing_ayahs": missing,
            "missing_count": len(missing),
            "edition": edition,
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to check surah readiness: {str(e)}")


@router.post("/{surah}/generate-missing")
async def generate_missing_ayahs(
    surah: int,
    request: Request,
    service: TranslationAudioService = Depends(get_translation_audio_service),
) -> StreamingResponse:
    """Generate missing translation audio for a surah with SSE progress."""
    client_ip = request.client.host if request.client else "unknown"
    
    if surah < 1 or surah > 114:
        raise HTTPException(status_code=422, detail="Invalid surah number")
    
    async def generate_progress():
        try:
            # First check readiness
            ready, missing = await service.check_surah_ready(surah)
            
            if ready:
                yield f"data: {json.dumps({'type': 'complete', 'progress': 100, 'message': 'All ayahs already have audio', 'generated': 0, 'total': 0})}\n\n"
                return
            
            total = len(missing)
            generated = 0
            
            yield f"data: {json.dumps({'type': 'start', 'progress': 0, 'message': f'Starting generation for {total} missing ayahs', 'generated': 0, 'total': total})}\n\n"
            
            for ayah in missing:
                try:
                    yield f"data: {json.dumps({'type': 'progress', 'progress': int((generated / total) * 100), 'message': f'Generating ayah {ayah}...', 'generated': generated, 'total': total, 'current_ayah': ayah})}\n\n"
                    
                    # Route through service.synthesize (quota-aware, single-flight, cache-first).
                    result = await service.synthesize(surah, ayah, "th.thai", 1.0, client_ip)
                    generated += 1
                    yield f"data: {json.dumps({'type': 'progress', 'progress': int((generated / total) * 100), 'message': f'Completed ayah {ayah}', 'generated': generated, 'total': total, 'current_ayah': ayah, 'cached': result.cached})}\n\n"
                    
                except HTTPException as e:
                    generated += 1
                    yield f"data: {json.dumps({'type': 'error', 'progress': int((generated / total) * 100), 'message': f'Failed ayah {ayah}: {e.detail}', 'generated': generated, 'total': total, 'current_ayah': ayah, 'error': str(e.detail)})}\n\n"
                except Exception as e:
                    generated += 1
                    yield f"data: {json.dumps({'type': 'error', 'progress': int((generated / total) * 100), 'message': f'Failed ayah {ayah}: {str(e)}', 'generated': generated, 'total': total, 'current_ayah': ayah, 'error': str(e)})}\n\n"
            
            yield f"data: {json.dumps({'type': 'complete', 'progress': 100, 'message': f'Completed: {generated}/{total} ayahs generated', 'generated': generated, 'total': total})}\n\n"
            
        except HTTPException as e:
            yield f"data: {json.dumps({'type': 'error', 'progress': 0, 'message': f'HTTP error: {e.detail}', 'error': e.detail})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'progress': 0, 'message': f'Error: {str(e)}', 'error': str(e)})}\n\n"

    return StreamingResponse(
        generate_progress(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


@router.get("/{surah}/{ayah}")
async def get_translation_audio(
    surah: int,
    ayah: int,
    request: Request,
    edition: str = Query(...),
    speed: float = Query(1.0),
    service: TranslationAudioService = Depends(get_translation_audio_service),
) -> Response:
    client_ip = request.client.host if request.client else "unknown"
    result = await service.synthesize(surah, ayah, edition, speed, client_ip)
    media_type = "audio/wav" if result.audio[:4] == b"RIFF" else "audio/mpeg"
    return Response(
        content=result.audio,
        media_type=media_type,
        headers={"X-Audio-Cache": "hit" if result.cached else "miss"},
    )
