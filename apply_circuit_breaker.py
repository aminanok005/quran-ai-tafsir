import re

with open("services/api/services/translation_audio.py", "r") as f:
    content = f.read()

circuit_breaker_methods = """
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
"""

start_idx = content.find("    async def _request_audio(self, text: str, voice: str, speed: float) -> bytes:")
end_idx = content.find("    async def _request_audio_stream(", start_idx)

new_func = """    async def _request_audio(self, text: str, voice: str, speed: float) -> bytes:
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

"""

content = content[:start_idx] + circuit_breaker_methods + new_func + content[end_idx:]

with open("services/api/services/translation_audio.py", "w") as f:
    f.write(content)

print("✅ Circuit Breaker and Multi-Provider Fallback Applied Successfully!")
