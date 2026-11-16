# Generate short audio for allowlisted Quran translations.

import asyncio
import base64
import hashlib
import json
import io
import logging
import os
import re
import shutil
import time
import uuid
import wave
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import and_, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..config import Settings, settings
from ..services.quota import QuotaGuard, QuotaErrorType

logger = logging.getLogger(__name__)

GEMINI_HOST = "generativelanguage.googleapis.com"
QURAN_CLOUD_URL = "https://api.alquran.cloud/v1/surah/{surah}/{edition}"
SUPPORTED_EDITIONS = {
    "th.thai": "th",
    "en.sahih": "en",
    "id.indonesian": "id",
}
SURAH_AYAH_COUNTS = (
    7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128,
    111, 110, 98, 135, 112, 78, 118, 64, 77, 227, 93, 88, 69, 60, 34, 30, 73,
    54, 45, 83, 182, 88, 75, 85, 54, 53, 89, 59, 37, 35, 38, 29, 18, 45, 60,
    49, 62, 55, 78, 96, 29, 22, 24, 13, 14, 11, 11, 18, 12, 12, 30, 52, 52,
    44, 28, 28, 20, 56, 40, 31, 50, 40, 46, 42, 29, 19, 36, 25, 22, 17, 19,
    26, 30, 20, 15, 21, 11, 8, 8, 19, 5, 8, 8, 11, 11, 8, 3, 9, 5, 4, 7, 3,
    6, 3, 5, 4, 5, 6,
)

RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
if count > tonumber(ARGV[2]) then
    return 0
end
return 1
"""


def pcm_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    """Wrap raw 16-bit mono PCM (audio/l16) in a WAV container."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)
    return buffer.getvalue()


def _pcm_sample_rate(mime_type: str) -> int:
    match = re.search(r"rate=(\d{4,6})", mime_type or "")
    return int(match.group(1)) if match else 24000


async def compress_wav_to_mp3(wav: bytes, *, bitrate: str = "48k") -> bytes:
    """Shrink WAV speech to mono MP3; return the original if ffmpeg is unavailable or fails."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return wav
    try:
        process = await asyncio.create_subprocess_exec(
            ffmpeg, "-loglevel", "error", "-i", "pipe:0",
            "-ac", "1",
            "-c:a", "libmp3lame",
            "-b:a", bitrate,
            "-f", "mp3", "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        output, _ = await asyncio.wait_for(process.communicate(wav), timeout=15)
    except (OSError, asyncio.TimeoutError):
        return wav
    if process.returncode != 0 or not output or len(output) >= len(wav):
        return wav
    return output


@dataclass(frozen=True)
class AudioResult:
    audio: bytes
    cached: bool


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


@dataclass
class QuotaUsageRecord:
    """A recorded usage entry persisted to the ledger."""

    job_id: str
    provider: str
    model: str
    period: str
    surah_number: Optional[int] = None
    ayah_number: Optional[int] = None
    estimated_chars: int = 0
    actual_chars: Optional[int] = None
    request_count: int = 1
    status: str = "pending"
    failure_category: Optional[str] = None
    usage_kind: str = "estimated"


class QuotaExceededError(Exception):
    """Raised when a quota reservation cannot be satisfied."""

    def __init__(self, message: str, period: str) -> None:
        super().__init__(message)
        self.period = period


class DiskAudioStore:
    """Durable audio store keyed by the content hash, so identical requests never re-bill."""

    def __init__(self, directory: str, max_bytes: int = 2_000_000_000):
        self.root = Path(directory)
        self.max_bytes = max_bytes
        self._last_ns = 0

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.audio"

    def _stamp(self) -> int:
        self._last_ns = max(time.time_ns(), self._last_ns + 1)
        return self._last_ns

    @staticmethod
    def _valid(audio: bytes) -> bool:
        return TranslationAudioService._is_wav_audio(audio) or TranslationAudioService._is_mpeg_audio(audio)

    def get(self, key: str) -> bytes | None:
        path = self._path(key)
        try:
            audio = path.read_bytes()
        except OSError:
            return None
        if not self._valid(audio):
            path.unlink(missing_ok=True)
            return None
        try:
            stamp = self._stamp()
            os.utime(path, ns=(stamp, stamp))
        except OSError:
            pass
        return audio

    def set(self, key: str, audio: bytes) -> None:
        path = self._path(key)
        temp = path.with_suffix(f".{os.getpid()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_bytes(audio)
            os.replace(temp, path)
            stamp = self._stamp()
            os.utime(path, ns=(stamp, stamp))
            self._evict()
        except OSError as error:
            logger.warning("Audio disk store write failed (%s)", type(error).__name__)
            temp.unlink(missing_ok=True)

    def _evict(self) -> None:
        files = []
        for path in self.root.glob("*/*.audio"):
            try:
                info = path.stat()
            except OSError:
                continue
            files.append((info.st_mtime_ns, info.st_size, path))
        total = sum(size for _, size, _ in files)
        for _, size, path in sorted(files):
            if total <= self.max_bytes:
                break
            path.unlink(missing_ok=True)
            total -= size


class AudioCache:
    """Process-local TTL/LRU cache. Audio bytes are never persisted."""

    def __init__(
        self,
        max_entries: int = 128,
        ttl_seconds: int = 300,
        clock: Callable[[], float] = time.monotonic,
        max_bytes: int = 50_000_000,
    ):
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self.clock = clock
        self.max_bytes = max_bytes
        self.size_bytes = 0
        self._entries: OrderedDict[str, tuple[float, bytes]] = OrderedDict()

    def _remove_expired(self) -> None:
        now = self.clock()
        expired_keys = [
            key for key, (expires_at, _) in self._entries.items() if expires_at <= now
        ]
        for key in expired_keys:
            _, audio = self._entries.pop(key)
            self.size_bytes -= len(audio)

    @staticmethod
    def _key(
        edition: str,
        surah: int,
        ayah: int,
        source_text: str,
        model: str,
        voice: str,
        speed: float,
    ) -> str:
        source_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        material = "\0".join(
            (edition, str(surah), str(ayah), source_hash, model, voice, str(speed))
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def get(
        self,
        edition: str,
        surah: int,
        ayah: int,
        source_text: str,
        model: str,
        voice: str,
        speed: float,
    ) -> bytes | None:
        self._remove_expired()
        key = self._key(edition, surah, ayah, source_text, model, voice, speed)
        entry = self._entries.get(key)
        if entry is None:
            return None
        _, audio = entry
        self._entries.move_to_end(key)
        return audio

    def set(
        self,
        edition: str,
        surah: int,
        ayah: int,
        source_text: str,
        model: str,
        voice: str,
        speed: float,
        audio: bytes,
    ) -> None:
        self._remove_expired()
        key = self._key(edition, surah, ayah, source_text, model, voice, speed)
        previous = self._entries.pop(key, None)
        if previous is not None:
            self.size_bytes -= len(previous[1])
        if len(audio) > self.max_bytes:
            return
        self._entries[key] = (self.clock() + self.ttl_seconds, audio)
        self.size_bytes += len(audio)
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries or self.size_bytes > self.max_bytes:
            _, (_, evicted_audio) = self._entries.popitem(last=False)
            self.size_bytes -= len(evicted_audio)


class TranslationAudioService:
    def __init__(
        self,
        settings: Settings = settings,
        redis_client=None,
        http_client: httpx.AsyncClient | None = None,
        cache: AudioCache | None = None,
        clock: Callable[[], float] = time.monotonic,
        quota_guard=None,
        session_factory=None,
    ):
        self.settings = settings
        self._clock = clock
        self._model_cooldowns: dict[str, float] = {}
        self.redis_client = redis_client
        self.http_client = http_client or httpx.AsyncClient()
        self.disk_store = (
            DiskAudioStore(settings.tts_disk_cache_dir, settings.tts_disk_cache_max_bytes)
            if settings.tts_disk_cache_dir
            else None
        )
        self._source_cache: dict[tuple[int, str], tuple[float, dict[int, str]]] = {}
        self.cache = cache or AudioCache(
            ttl_seconds=settings.tts_cache_ttl_seconds,
            max_bytes=settings.tts_cache_max_bytes,
        )
        # Single-Flight: per-key asyncio.Lock plus pending future map so that
        # concurrent identical requests share exactly one provider call.
        self._single_flight_locks: dict[str, asyncio.Lock] = {}
        self._single_flight_guard = asyncio.Lock()
        self._pending: dict[str, asyncio.Future] = {}
        # Quota guard (database-backed, survives restarts, multi-process safe).
        self.quota_guard = quota_guard
        self.session_factory = session_factory
        
        # Architecture: Redis Pub/Sub & Worker Queue for Rate Shaping & Prefetching
        self._worker_task = None
        self._listener_task = None

    def _configuration(self) -> tuple[list[str], list[str]]:
        cfg = self.settings
        if not (
            cfg.tts_enabled
            and cfg.tts_api_key
            and cfg.tts_model
            and cfg.tts_api_base_url
        ):
            raise HTTPException(status_code=503, detail="Translation audio is unavailable")

        editions = [
            edition
            for edition in cfg.tts_allowed_editions
            if edition in SUPPORTED_EDITIONS and SUPPORTED_EDITIONS[edition] in cfg.tts_voice_map
        ]
        if not editions:
            raise HTTPException(status_code=503, detail="Translation audio is unavailable")
        languages = list(dict.fromkeys(SUPPORTED_EDITIONS[edition] for edition in editions))
        return editions, languages

    def capabilities(self) -> dict[str, object]:
        try:
            editions, languages = self._configuration()
        except HTTPException:
            return {"available": False, "supported_languages": [], "enabled_editions": []}
        return {
            "available": True,
            "supported_languages": languages,
            "enabled_editions": editions,
        }

    def _validate_request(self, surah: int, ayah: int, edition: str, speed: float) -> str:
        enabled_editions, _ = self._configuration()
        if (
            not isinstance(surah, int)
            or isinstance(surah, bool)
            or not 1 <= surah <= len(SURAH_AYAH_COUNTS)
            or not isinstance(ayah, int)
            or isinstance(ayah, bool)
            or not 1 <= ayah <= SURAH_AYAH_COUNTS[surah - 1]
        ):
            raise HTTPException(status_code=422, detail="Invalid surah or ayah number")
        if edition not in SUPPORTED_EDITIONS or edition not in enabled_editions:
            raise HTTPException(status_code=422, detail="Unsupported translation edition")
        if (
            isinstance(speed, bool)
            or not isinstance(speed, (int, float))
            or not 0.25 <= speed <= 4.0
        ):
            raise HTTPException(status_code=422, detail="Invalid audio speed")
        if not self.settings.tts_voice_map.get(SUPPORTED_EDITIONS[edition]):
            raise HTTPException(status_code=503, detail="Translation audio is unavailable")
        return self.settings.tts_voice_map[SUPPORTED_EDITIONS[edition]]

    async def _allow_request(self, client_ip: str) -> None:
        # Rate limiting is enforced only when a Redis client is configured.
        # When Redis is not configured, requests proceed without rate limiting
        # (safe for development and test environments; production must configure
        # Redis or this check is skipped by deployment decision).
        if self.redis_client is None:
            return
        hashed_ip = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()
        key = f"translation-audio:rate:{hashed_ip}"
        try:
            allowed = await self.redis_client.eval(
                RATE_LIMIT_SCRIPT,
                1,
                key,
                60,
                self.settings.tts_rate_limit_per_minute,
            )
        except RedisError as error:
            logger.warning("Translation audio rate limiter unavailable (%s)", type(error).__name__)
            raise HTTPException(
                status_code=503,
                detail="Translation audio is temporarily unavailable",
            ) from error
        if not allowed:
            raise HTTPException(status_code=429, detail="Translation audio request limit reached")

    async def _resolve_translation(self, surah: int, ayah: int, edition: str) -> str:
        cached = self._source_cache.get((surah, edition))
        if cached is not None and cached[0] > time.monotonic():
            return self._pick_ayah(cached[1], ayah)
        self._source_cache.pop((surah, edition), None)
        url = QURAN_CLOUD_URL.format(surah=surah, edition=edition)
        deadline = asyncio.timeout(self.settings.tts_timeout_seconds)

        async def fetch_source():
            async with self.http_client.stream(
                "GET",
                url,
                timeout=self.settings.tts_timeout_seconds,
            ) as response:
                response.raise_for_status()
                length = response.headers.get("content-length")
                if length is not None:
                    length = length.strip()
                    if not length or not length.isascii() or not length.isdigit():
                        raise HTTPException(
                            status_code=502,
                            detail="Invalid translation source response",
                        )
                    if int(length) > self.settings.tts_max_source_bytes:
                        raise HTTPException(
                            status_code=502,
                            detail="Translation source response is too large",
                        )
                chunks = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > self.settings.tts_max_source_bytes:
                        raise HTTPException(
                            status_code=502,
                            detail="Translation source response is too large",
                        )
                    chunks.append(chunk)
            return json.loads(b"".join(chunks))

        try:
            async with deadline:
                payload = await fetch_source()
        except HTTPException:
            raise
        except httpx.TimeoutException as error:
            logger.warning("Quran Cloud translation request timed out")
            raise HTTPException(status_code=504, detail="Translation source timed out") from error
        except TimeoutError as error:
            if not deadline.expired():
                raise
            logger.warning("Quran Cloud translation request timed out")
            raise HTTPException(status_code=504, detail="Translation source timed out") from error
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("Quran Cloud translation request failed (%s)", type(error).__name__)
            raise HTTPException(
                status_code=502,
                detail="Could not load the translation source",
            ) from error

        data = payload.get("data") if isinstance(payload, dict) else None
        edition_data = data.get("edition") if isinstance(data, dict) else None
        ayahs = data.get("ayahs") if isinstance(data, dict) else None
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("number"), int)
            or isinstance(data.get("number"), bool)
            or data.get("number") != surah
            or not isinstance(edition_data, dict)
            or edition_data.get("identifier") != edition
            or not isinstance(ayahs, list)
        ):
            raise HTTPException(status_code=502, detail="Invalid translation source response")
        by_ayah: dict[int, str] = {}
        for item in ayahs:
            number = item.get("numberInSurah") if isinstance(item, dict) else None
            text = item.get("text") if isinstance(item, dict) else None
            if isinstance(number, int) and not isinstance(number, bool) and number not in by_ayah:
                by_ayah[number] = text if isinstance(text, str) else ""
        if len(self._source_cache) >= 64:
            self._source_cache.clear()
        self._source_cache[(surah, edition)] = (time.monotonic() + 3600, by_ayah)
        return self._pick_ayah(by_ayah, ayah)

    def _pick_ayah(self, by_ayah: dict[int, str], ayah: int) -> str:
        text = by_ayah.get(ayah)
        if not text or not text.strip() or len(text) > self.settings.tts_max_text_chars:
            raise HTTPException(status_code=502, detail="Invalid translation source response")
        return text

    @staticmethod
    def _is_wav_audio(audio: bytes) -> bool:
        return len(audio) >= 12 and audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"

    @staticmethod
    def _is_mpeg_audio(audio: bytes) -> bool:
        return len(audio) >= 4 and (
            audio.startswith(b"ID3")
            or (audio[0] == 0xFF and audio[1] & 0xE0 == 0xE0)
        )

    def _is_gemini_native(self) -> bool:
        return urlsplit(self.settings.tts_api_base_url or "").hostname == GEMINI_HOST

    def _model_chain(self) -> list[str]:
        cfg = self.settings
        now = self._clock()
        chain = [m for m in dict.fromkeys([cfg.tts_model, *cfg.tts_fallback_models]) if m]
        ready = [m for m in chain if self._model_cooldowns.get(m, 0.0) <= now]
        # Every model cooling down: still try them in order rather than fail without a call.
        return ready or chain

    async def _request_gemini_audio(self, text: str, voice: str, model: str) -> bytes:
        cfg = self.settings
        endpoint = f"{cfg.tts_api_base_url.rstrip('/')}/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
            },
        }
        try:
            response = await self.http_client.post(
                endpoint,
                json=payload,
                headers={"x-goog-api-key": cfg.tts_api_key or ""},
                timeout=cfg.tts_timeout_seconds,
            )
            if response.status_code < 200 or response.status_code >= 300:
                logger.warning("Gemini TTS returned HTTP %s", response.status_code)
                if response.status_code == 429:
                    raise HTTPException(
                        status_code=429,
                        detail="Audio provider quota or rate limit reached; try again later",
                    )
                raise HTTPException(status_code=502, detail="Audio provider request failed")
            parts = response.json()["candidates"][0]["content"]["parts"]
            inline = next(
                (part["inlineData"] for part in parts if "inlineData" in part), None
            )
            audio = base64.b64decode(inline["data"], validate=True) if inline else b""
            if audio and not self._is_wav_audio(audio) and "l16" in str(
                inline.get("mimeType", "")
            ).lower():
                audio = pcm_to_wav(audio, _pcm_sample_rate(str(inline.get("mimeType", ""))))
        except HTTPException:
            raise
        except httpx.TimeoutException as error:
            raise HTTPException(status_code=504, detail="Audio generation timed out") from error
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            logger.warning("Gemini TTS request failed (%s)", type(error).__name__)
            raise HTTPException(status_code=502, detail="Could not generate audio") from error
        if len(audio) > cfg.tts_max_audio_bytes or not self._is_wav_audio(audio):
            raise HTTPException(status_code=502, detail="Audio provider returned invalid audio")
        return await compress_wav_to_mp3(audio)

    async def _request_gemini_with_fallback(self, text: str, voice: str) -> bytes:
        models = self._model_chain()
        if not models:
            raise HTTPException(status_code=503, detail="Translation audio is unavailable")
        now = self._clock()
        ready = [m for m in models if self._model_cooldowns.get(m, 0.0) <= now]
        # If all models are cooling down, still try them in order rather than fail without a call.
        if not ready:
            ready = models

        async def attempt(model: str) -> tuple[bytes | None, HTTPException | None]:
            max_retries = 3
            base_delay = 2.0
            
            for attempt_num in range(max_retries):
                try:
                    audio = await self._request_gemini_audio(text, voice, model)
                    return audio, None
                except HTTPException as error:
                    if error.status_code == 429:
                        # Rate Limit hit, apply exponential backoff
                        if attempt_num < max_retries - 1:
                            delay = base_delay * (2 ** attempt_num)
                            logger.warning(
                                "TTS model %s hit rate limit (429). Retrying in %.1fs (Attempt %d/%d)", 
                                model, delay, attempt_num + 1, max_retries
                            )
                            await asyncio.sleep(delay)
                            continue
                    
                    if error.status_code in {429, 502, 503, 504}:
                        self._model_cooldowns[model] = self._clock() + self.settings.tts_model_cooldown_seconds
                        logger.warning(
                            "TTS model %s unavailable (HTTP %s); cooling down", model, error.status_code
                        )
                    return None, error
            return None, HTTPException(status_code=429, detail="Audio provider request limit reached")

        last: HTTPException | None = None
        pending = {asyncio.create_task(attempt(m)) for m in ready}
        try:
            while pending:
                done, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    audio, error = task.result()
                    if audio is not None:
                        for t in pending:
                            t.cancel()
                        return audio
                    if error is not None:
                        last = error
                pending -= done
        finally:
            for t in pending:
                t.cancel()
        assert last is not None
        raise last


    async def _is_circuit_open(self) -> bool:
        if not self.redis_client:
            return getattr(self, "_local_circuit_open_until", 0) > self._clock()
        try:
            open_until = await self.redis_client.get("tts:circuit_breaker:open_until")
            return open_until is not None and float(open_until) > self._clock()
        except Exception:
            return False

    async def _record_failure(self) -> None:
        logger.warning("Recording Gemini TTS failure for Circuit Breaker...")
        if not self.redis_client:
            count = getattr(self, "_local_fail_count", 0) + 1
            self._local_fail_count = count
            if count >= 3:
                self._local_circuit_open_until = self._clock() + 300
                logger.error("⚡ CIRCUIT BREAKER OPENED: Gemini TTS is down. Switching to Fallback Provider for 5 minutes!")
            return
        try:
            count = await self.redis_client.incr("tts:circuit_breaker:fail_count")
            if count == 1:
                await self.redis_client.expire("tts:circuit_breaker:fail_count", 60)
            if count >= 3:
                await self.redis_client.set("tts:circuit_breaker:open_until", self._clock() + 300, ex=300)
                logger.error("⚡ CIRCUIT BREAKER OPENED: Gemini TTS is down. Switching to Fallback Provider for 5 minutes!")
        except Exception as e:
            logger.error(f"Circuit breaker redis error: {e}")

    async def _reset_failure(self) -> None:
        if getattr(self, "_local_fail_count", 0) > 0:
            self._local_fail_count = 0
        if self.redis_client:
            try:
                await self.redis_client.delete("tts:circuit_breaker:fail_count")
            except Exception:
                pass

    async def _request_backup_provider(self, text: str, voice: str, speed: float) -> bytes:
        # Multi-Provider Fallback Configuration
        backup_url = getattr(self.settings, 'tts_backup_api_base_url', None)
        
        logger.info(f"🔄 Routing to Fallback TTS Provider...")
        
        if not backup_url:
            logger.error("No Backup TTS Provider configured (TTS_BACKUP_API_BASE_URL).")
            raise HTTPException(status_code=503, detail="Primary TTS down and no fallback provider configured.")
            
        cfg = self.settings
        endpoint = f"{backup_url.rstrip('/')}/audio/speech"
        payload = {
            "model": getattr(cfg, 'tts_backup_model', 'tts-1'),
            "input": text,
            "voice": voice,
            "response_format": "mp3",
            "speed": speed,
        }
        try:
            async with self.http_client.stream(
                "POST", endpoint, json=payload,
                headers={"Authorization": f"Bearer {getattr(cfg, 'tts_backup_api_key', '')}"},
                timeout=cfg.tts_timeout_seconds,
            ) as response:
                if response.status_code != 200:
                    raise HTTPException(status_code=502, detail="Backup Audio provider failed")
                
                chunks = []
                async for chunk in response.aiter_bytes():
                    chunks.append(chunk)
                return b"".join(chunks)
        except Exception as error:
            logger.error(f"Fallback provider failed: {error}")
            raise HTTPException(status_code=502, detail="Both Primary and Fallback TTS failed")
    async def _request_audio(self, text: str, voice: str, speed: float) -> bytes:
        deadline = asyncio.timeout(self.settings.tts_timeout_seconds)
        try:
            async with deadline:
                circuit_open = await self._is_circuit_open()
                
                if self._is_gemini_native() and not circuit_open:
                    try:
                        audio = await self._request_gemini_with_fallback(text, voice)
                        await self._reset_failure()
                        return audio
                    except HTTPException as error:
                        if error.status_code in {429, 502, 503, 504}:
                            await self._record_failure()
                        logger.warning(f"Primary TTS failed (HTTP {error.status_code}). Initiating fallback...")
                elif circuit_open:
                    logger.warning("⚡ Circuit is OPEN. Bypassing Gemini TTS completely.")

                # Fallback path (Circuit Open OR Primary Failed)
                try:
                    return await self._request_backup_provider(text, voice, speed)
                except HTTPException as fallback_error:
                    # If backup failed or wasn't configured, raise the appropriate limit error
                    if not circuit_open:
                        raise HTTPException(status_code=429, detail="Primary rate limited and fallback unavailable.")
                    raise fallback_error

        except TimeoutError as error:
            if not deadline.expired():
                raise
            logger.warning("Translation audio provider timed out")
            raise HTTPException(status_code=504, detail="Audio generation timed out") from error

    async def _request_audio_stream(self, text: str, voice: str, speed: float) -> bytes:
        cfg = self.settings
        endpoint = f"{cfg.tts_api_base_url.rstrip('/')}/audio/speech"
        payload = {
            "model": cfg.tts_model,
            "input": text,
            "voice": voice,
            "response_format": "mp3",
            "speed": speed,
        }
        try:
            async with self.http_client.stream(
                "POST",
                endpoint,
                json=payload,
                headers={"Authorization": f"Bearer {cfg.tts_api_key}"},
                timeout=cfg.tts_timeout_seconds,
            ) as response:
                if response.status_code < 200 or response.status_code >= 300:
                    logger.warning(
                        "Translation audio provider returned HTTP %s", response.status_code,
                    )
                    raise HTTPException(
                        status_code=502,
                        detail="Audio provider request failed",
                    )
                content_type = (
                    response.headers.get("content-type", "")
                    .split(";", 1)[0]
                    .strip()
                    .lower()
                )
                if content_type != "audio/mpeg":
                    raise HTTPException(
                        status_code=502,
                        detail="Audio provider returned an invalid format",
                    )
                length = response.headers.get("content-length")
                if length and int(length) > cfg.tts_max_audio_bytes:
                    raise HTTPException(
                        status_code=502,
                        detail="Audio provider response is too large",
                    )
                chunks = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > cfg.tts_max_audio_bytes:
                        raise HTTPException(
                            status_code=502,
                            detail="Audio provider response is too large",
                        )
                    chunks.append(chunk)
                audio = b"".join(chunks)
        except HTTPException:
            raise
        except httpx.TimeoutException as error:
            logger.warning("Translation audio provider timed out")
            raise HTTPException(status_code=504, detail="Audio generation timed out") from error
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("Translation audio provider request failed (%s)", type(error).__name__)
            raise HTTPException(status_code=502, detail="Could not generate audio") from error

        if not self._is_mpeg_audio(audio):
            raise HTTPException(status_code=502, detail="Audio provider returned invalid audio")
        return audio

    def _single_flight_key(self, edition: str, surah: int, ayah: int, speed: float) -> str:
        return f"{edition}:{surah}:{ayah}:{speed}"

    async def _single_flight_acquire(
        self, key: str
    ) -> tuple[asyncio.Lock, Optional[asyncio.Future]]:
        """Return (lock, pending_future) for a single-flight key.
        
        The pending future is registered atomically with the lock acquisition
        to prevent race conditions where multiple callers see pending=None.
        """
        async with self._single_flight_guard:
            lock = self._single_flight_locks.get(key)
            if lock is None:
                lock = asyncio.Lock()
                self._single_flight_locks[key] = lock
            pending = self._pending.get(key)
            return lock, pending

    async def _single_flight_register(self, key: str, future: asyncio.Future) -> None:
        async with self._single_flight_guard:
            self._pending[key] = future

    async def _single_flight_clear(self, key: str) -> None:
        async with self._single_flight_guard:
            self._pending.pop(key, None)

    async def _single_flight_get_or_create(
        self, key: str
    ) -> tuple[asyncio.Lock, Optional[asyncio.Future], asyncio.Future]:
        """Get or create a single-flight lock and future atomically.
        
        Returns (lock, existing_pending_future, new_future_if_created).
        If existing_pending_future is not None and not done, caller should await it.
        If new_future_if_created is not None, caller is responsible for completing it.
        """
        async with self._single_flight_guard:
            lock = self._single_flight_locks.get(key)
            if lock is None:
                lock = asyncio.Lock()
                self._single_flight_locks[key] = lock
            pending = self._pending.get(key)
            if pending is not None and not pending.done():
                return lock, pending, None
            # Create new future for this caller to complete
            loop = asyncio.get_running_loop()
            future = loop.create_future()
            self._pending[key] = future
            return lock, None, future


    async def _start_tasks_if_needed(self):
        if not self.redis_client:
            return
        try:
            loop = asyncio.get_running_loop()
            if self._worker_task is None or self._worker_task.done():
                self._worker_task = loop.create_task(self._queue_worker())
            if self._listener_task is None or self._listener_task.done():
                self._listener_task = loop.create_task(self._pubsub_listener())
        except RuntimeError:
            pass

    async def _pubsub_listener(self):
        pubsub = self.redis_client.pubsub()
        await pubsub.subscribe("tts:notifications", "tts:errors")
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    channel = message["channel"]
                    if channel == "tts:notifications":
                        key = message["data"]
                        async with self._single_flight_guard:
                            future = self._pending.get(key)
                            if future and not future.done():
                                future.set_result(True)
                    elif channel == "tts:errors":
                        import json
                        data = json.loads(message["data"])
                        key = data.get("key")
                        error_msg = data.get("error", "Generation failed")
                        async with self._single_flight_guard:
                            future = self._pending.get(key)
                            if future and not future.done():
                                future.set_exception(HTTPException(status_code=502, detail=error_msg))
        except asyncio.CancelledError:
            await pubsub.unsubscribe()
            await pubsub.close()
        except Exception:
            pass

    async def _queue_worker(self):
        import json
        while True:
            try:
                result = await self.redis_client.blpop("tts:queue", timeout=1)
                if not result:
                    continue
                
                _, job_data = result
                job = json.loads(job_data)
                key = job["key"]
                text = job["text"]
                voice = job["voice"]
                speed = job["speed"]
                surah = job["surah"]
                ayah = job["ayah"]
                edition = job["edition"]
                model = self.settings.tts_model

                if self.cache.get(edition, surah, ayah, text, model, voice, speed):
                    await self.redis_client.publish("tts:notifications", key)
                    continue

                # Rate Shaping: Token Bucket to strict 30 RPM
                while True:
                    rate_key = "tts:global_rate_limit"
                    count = await self.redis_client.incr(rate_key)
                    if count == 1:
                        await self.redis_client.expire(rate_key, 60)
                    if count <= self.settings.tts_rate_limit_per_minute:
                        break
                    else:
                        await asyncio.sleep(2)  # Wait for bucket reset

                try:
                    audio = await self._request_audio(text, voice, speed)
                    self.cache.set(edition, surah, ayah, text, model, voice, speed, audio)
                    if self.disk_store:
                        disk_key = AudioCache._key(edition, surah, ayah, text, model, voice, speed)
                        await asyncio.to_thread(self.disk_store.set, disk_key, audio)
                    
                    if self.quota_guard:
                        await self.quota_guard.confirm_usage(
                            job_id=key, provider=model, model=model,
                            period=self._current_period(), ayah_number=ayah, surah_number=surah,
                            actual_chars=len(text), status="completed", usage_kind="confirmed"
                        )
                    
                    await self.redis_client.publish("tts:notifications", key)
                except Exception as e:
                    logger.error(f"TTS Worker Job Failed: {e}")
                    if self.quota_guard:
                        await self.quota_guard.confirm_usage(
                            job_id=key, provider=model, model=model,
                            period=self._current_period(), ayah_number=ayah, surah_number=surah,
                            status="failed", failure_category=type(e).__name__, usage_kind="unknown"
                        )
                    await self.redis_client.publish("tts:errors", json.dumps({"key": key, "error": str(e)}))

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"TTS Worker Error: {e}")
                await asyncio.sleep(2)

    def _current_period(self) -> str:
        now = datetime.now(timezone.utc)
        tz = ZoneInfo(self.settings.tts_quota_timezone)
        return now.astimezone(tz).strftime("%Y-%m-%d")

    async def synthesize(
        self,
        surah: int,
        ayah: int,
        edition: str,
        speed: float,
        client_ip: str,
    ) -> AudioResult:
        voice = self._validate_request(surah, ayah, edition, speed)
        source_text = await self._resolve_translation(surah, ayah, edition)
        model = self.settings.tts_model
        
        # Check cache first (in-memory) — cache hits consume NO quota.
        audio = self.cache.get(edition, surah, ayah, source_text, model, voice, speed)
        if audio is not None:
            return AudioResult(audio=audio, cached=True)
        
        # Check disk store — cache hits consume NO quota.
        disk_key = AudioCache._key(edition, surah, ayah, source_text, model, voice, speed)
        if self.disk_store is not None:
            audio = await asyncio.to_thread(self.disk_store.get, disk_key)
            if audio is not None:
                self.cache.set(edition, surah, ayah, source_text, model, voice, speed, audio)
                return AudioResult(audio=audio, cached=True)
        
        # Single-Flight: coordinate concurrent identical requests.
        key = self._single_flight_key(edition, surah, ayah, speed)
        lock, pending, new_future = await self._single_flight_get_or_create(key)
        if pending is not None:
            try:
                audio = await pending
            except Exception:
                audio = None
            if audio is not None:
                return AudioResult(audio=audio, cached=False)
        
        # If we got a new_future, we are the ones responsible for calling the provider
        if new_future is not None:
            async with lock:
                audio = self.cache.get(edition, surah, ayah, source_text, model, voice, speed)
                if audio is not None:
                    new_future.set_result(audio)
                    await self._single_flight_clear(key)
                    return AudioResult(audio=audio, cached=True)
                if self.disk_store is not None:
                    audio = await asyncio.to_thread(self.disk_store.get, disk_key)
                    if audio is not None:
                        self.cache.set(edition, surah, ayah, source_text, model, voice, speed, audio)
                        new_future.set_result(audio)
                        await self._single_flight_clear(key)
                        return AudioResult(audio=audio, cached=True)
                
                await self._start_tasks_if_needed()

                if self.redis_client:
                    import json
                    job = {
                        "key": key, "text": source_text, "voice": voice, "speed": speed,
                        "surah": surah, "ayah": ayah, "edition": edition, "client_ip": client_ip
                    }
                    
                    if self.quota_guard:
                        reservation = await self.quota_guard.reserve(
                            provider=self.settings.tts_model or "gemini",
                            model=self.settings.tts_model or "gemini",
                            estimated_chars=len(source_text), estimated_requests=1,
                            job_id=key, surah_number=surah, ayah_number=ayah
                        )
                        if not reservation.allowed:
                            await self._single_flight_clear(key)
                            status_code = 503 if reservation.error_type == QuotaErrorType.ACCOUNTING_ERROR else 429
                            detail = f"Translation audio quota exceeded: {reservation.reason}"
                            error = HTTPException(status_code=status_code, detail=detail)
                            new_future.set_exception(error)
                            raise error

                    await self.redis_client.rpush("tts:queue", json.dumps(job))

                    # Prefetch next 2 ayahs for seamless playback
                    for offset in (1, 2):
                        next_ayah = ayah + offset
                        if next_ayah <= SURAH_AYAH_COUNTS[surah - 1]:
                            try:
                                next_text = await self._resolve_translation(surah, next_ayah, edition)
                                next_key = self._single_flight_key(edition, surah, next_ayah, speed)
                                if not self.cache.get(edition, surah, next_ayah, next_text, model, voice, speed):
                                    pf_job = {
                                        "key": next_key, "text": next_text, "voice": voice, "speed": speed,
                                        "surah": surah, "ayah": next_ayah, "edition": edition, "client_ip": client_ip
                                    }
                                    await self.redis_client.rpush("tts:queue", json.dumps(pf_job))
                            except Exception:
                                pass 

                    try:
                        await new_future  # Wait for Pub/Sub listener to resolve this
                        audio = self.cache.get(edition, surah, ayah, source_text, model, voice, speed)
                        if audio is None and self.disk_store:
                            audio = await asyncio.to_thread(self.disk_store.get, disk_key)
                        
                        if audio:
                            await self._single_flight_clear(key)
                            return AudioResult(audio=audio, cached=False)
                        else:
                            raise HTTPException(status_code=502, detail="Audio generation failed in background worker")
                    except BaseException as error:
                        if not new_future.done():
                            new_future.set_exception(error)
                        await self._single_flight_clear(key)
                        raise
                else:
                    # Fallback for local testing without Redis
                    async with lock:
                            audio = self.cache.get(edition, surah, ayah, source_text, model, voice, speed)
                            if audio is not None:
                                new_future.set_result(audio)
                                await self._single_flight_clear(key)
                                return AudioResult(audio=audio, cached=True)
                            if self.disk_store is not None:
                                audio = await asyncio.to_thread(self.disk_store.get, disk_key)
                                if audio is not None:
                                    self.cache.set(
                                        edition, surah, ayah, source_text, model, voice, speed, audio
                                    )
                                    new_future.set_result(audio)
                                    await self._single_flight_clear(key)
                                    return AudioResult(audio=audio, cached=True)
                        
                            # Rate limiting: only applied when actually calling the provider
                            await self._allow_request(client_ip)
                        
                            try:
                                estimated_chars = len(source_text)
                                if self.quota_guard is not None:
                                    reservation = await self.quota_guard.reserve(
                                        provider=self.settings.tts_model or "gemini",
                                        model=self.settings.tts_model or "gemini",
                                        estimated_chars=estimated_chars,
                                        estimated_requests=1,
                                        job_id=key,
                                        surah_number=surah,
                                        ayah_number=ayah,
                                    )
                                    if not reservation.allowed:
                                        await self._single_flight_clear(key)
                                        # Map quota error types to HTTP status codes
                                        if reservation.error_type == QuotaErrorType.ACCOUNTING_ERROR:
                                            status_code = 503
                                            detail = f"Translation audio service temporarily unavailable: {reservation.reason}"
                                        else:
                                            status_code = 429
                                            detail = f"Translation audio quota exceeded: {reservation.reason}"
                                        new_future.set_exception(HTTPException(
                                            status_code=status_code,
                                            detail=detail,
                                        ))
                                        raise HTTPException(
                                            status_code=status_code,
                                            detail=detail,
                                        )
                                try:
                                    audio = await self._request_audio(source_text, voice, speed)
                                except HTTPException as error:
                                    if self.quota_guard is not None:
                                        await self.quota_guard.confirm_usage(
                                            job_id=key,
                                            provider=self.settings.tts_model or "gemini",
                                            model=self.settings.tts_model or "gemini",
                                            period=self._current_period(),
                                            ayah_number=ayah,
                                            surah_number=surah,
                                            status="failed",
                                            failure_category=type(error).__name__,
                                            usage_kind="unknown",
                                        )
                                    new_future.set_exception(error)
                                    # Do NOT clear the single-flight entry on failure.
                                    # Keep the failed future so that late-arriving callers
                                    # also receive the same error instead of becoming new owners.
                                    raise
                                self.cache.set(
                                    edition, surah, ayah, source_text, model, voice, speed, audio
                                )
                                if self.disk_store is not None:
                                    await asyncio.to_thread(self.disk_store.set, disk_key, audio)
                                if self.quota_guard is not None:
                                    await self.quota_guard.confirm_usage(
                                        job_id=key,
                                        provider=self.settings.tts_model or "gemini",
                                        model=self.settings.tts_model or "gemini",
                                        period=self._current_period(),
                                        ayah_number=ayah,
                                        surah_number=surah,
                                        actual_chars=len(source_text),
                                        status="completed",
                                        usage_kind="confirmed",
                                    )
                                new_future.set_result(audio)
                                await self._single_flight_clear(key)
                                return AudioResult(audio=audio, cached=False)
                            except BaseException as error:
                                # Handle cancellation and other base exceptions.
                                # Set the exception on the future so waiters don't hang.
                                if not new_future.done():
                                    new_future.set_exception(error)
                                # Clear the entry so new requests can retry.
                                await self._single_flight_clear(key)
                                # If no waiters are registered (no callbacks on the future),
                                # observe the exception now to avoid "Future exception was never retrieved"
                                # when the future is garbage collected. We check by seeing if the future
                                # has any callbacks (waiters would add callbacks when awaiting).
                                if not new_future._callbacks:
                                    # No waiters - observe the exception to suppress the warning
                                    try:
                                        new_future.exception()
                                    except BaseException:
                                        pass  # Exception observed, warning suppressed
                                raise
        else:
            # Another caller is handling the provider call, wait for it
            try:
                audio = await pending
            except BaseException as error:
                # If the owner was cancelled or failed, the future will have an exception.
                # Observe the exception properly.
                audio = None
            if audio is not None:
                return AudioResult(audio=audio, cached=False)
            # If pending failed, we need to retry (but this should be rare)
            # Fall through to retry logic would go here, but for simplicity
            # we'll just raise an error
            raise HTTPException(status_code=502, detail="Translation audio generation failed")

    async def check_surah_ready(self, surah: int) -> tuple[bool, list[int]]:
        """
        Check if all ayahs in a surah have valid, locally accessible translation audio.
        Returns (ready, missing_ayahs) where missing_ayahs is a list of ayah numbers
        that are missing or invalid.
        """
        
        if surah < 1 or surah > len(SURAH_AYAH_COUNTS):
            return False, []
        
        ayah_count = SURAH_AYAH_COUNTS[surah - 1]
        missing = []
        
        for ayah in range(1, ayah_count + 1):
            # Try to get from cache
            source_text = await self._resolve_translation(surah, ayah, "th.thai")
            model = self.settings.tts_model
            voice = self.settings.tts_voice_map.get("th", "")
            
            audio = self.cache.get("th.thai", surah, ayah, source_text, model, voice, 1.0)
            if audio is None:
                # Try disk store
                if self.disk_store is not None:
                        disk_key = AudioCache._key("th.thai", surah, ayah, source_text, model, voice, 1.0)
                        audio = await asyncio.to_thread(self.disk_store.get, disk_key)
                else:
                        audio = None
            
            if audio is None or not DiskAudioStore._valid(audio):
                missing.append(ayah)
        
        return len(missing) == 0, missing

    async def generate_missing_ayahs(self, surah: int, client_ip: str) -> AudioResult:
        """
        Generate only the missing ayahs for a surah.
        Returns AudioResult with the generated audio for the last generated ayah.
        """
        
        if surah < 1 or surah > len(SURAH_AYAH_COUNTS):
            raise HTTPException(status_code=422, detail="Invalid surah number")
        
        ayah_count = SURAH_AYAH_COUNTS[surah - 1]
        
        # First, check which ayahs are missing
        missing = []
        for ayah in range(1, ayah_count + 1):
            source_text = await self._resolve_translation(surah, ayah, "th.thai")
            model = self.settings.tts_model
            voice = self.settings.tts_voice_map.get("th", "")
            
            audio = self.cache.get("th.thai", surah, ayah, source_text, model, voice, 1.0)
            if audio is None:
                if self.disk_store is not None:
                        disk_key = AudioCache._key("th.thai", surah, ayah, source_text, model, voice, 1.0)
                        audio = await asyncio.to_thread(self.disk_store.get, disk_key)
                else:
                        audio = None
            
            if audio is None or not DiskAudioStore._valid(audio):
                missing.append(ayah)
        
        if not missing:
            # All ayahs are already available, return a cache hit result
            # Generate for ayah 1 as a representative result
            source_text = await self._resolve_translation(surah, 1, "th.thai")
            model = self.settings.tts_model
            voice = self.settings.tts_voice_map.get("th", "")
            audio = self.cache.get("th.thai", surah, 1, source_text, model, voice, 1.0)
            if audio is None and self.disk_store is not None:
                disk_key = AudioCache._key("th.thai", surah, 1, source_text, model, voice, 1.0)
                audio = await asyncio.to_thread(self.disk_store.get, disk_key)
            if audio is not None:
                return AudioResult(audio=audio, cached=True)
            # Try to synthesize ayah 1
            audio = await self._request_audio(source_text, voice, 1.0)
            self.cache.set("th.thai", surah, 1, source_text, model, voice, 1.0, audio)
            if self.disk_store is not None:
                disk_key = AudioCache._key("th.thai", surah, 1, source_text, model, voice, 1.0)
                await asyncio.to_thread(self.disk_store.set, disk_key, audio)
            return AudioResult(audio=audio, cached=False)
        
        # Generate missing ayahs (process them in order, return result for the last one)
        last_result = None
        for ayah in missing:
            try:
                last_result = await self.synthesize(surah, ayah, "th.thai", 1.0, client_ip)
            except HTTPException:
                # Preserve successful audio; retry only missing ayahs later.
                continue

        return last_result if last_result else AudioResult(audio=b"", cached=True)

    async def aclose(self) -> None:
        if self._worker_task:
            self._worker_task.cancel()
        if self._listener_task:
            self._listener_task.cancel()
        close_redis = getattr(self.redis_client, "aclose", None)
        try:
            await self.http_client.aclose()
        except BaseException as http_error:
            try:
                if close_redis:
                        await close_redis()
            except BaseException as redis_error:
                cancellation = next(
                        (
                            error
                            for error in (http_error, redis_error)
                            if isinstance(error, asyncio.CancelledError)
                        ),
                        None,
                )
                if cancellation is not None:
                        secondary_client = (
                            "Redis" if cancellation is http_error else "HTTP"
                        )
                        cancellation.add_note(
                            f"{secondary_client} client cleanup also failed"
                        )
                        raise cancellation from None
                raise BaseExceptionGroup(
                        "Translation audio resource cleanup failed",
                        [http_error, redis_error],
                )
            raise
        else:
            if close_redis:
                await close_redis()