import re
import sys

with open("services/api/services/translation_audio.py", "r") as f:
    content = f.read()

# 1. Update __init__
init_old = "        self.session_factory = session_factory"
init_new = """        self.session_factory = session_factory
        
        # Architecture: Redis Pub/Sub & Worker Queue for Rate Shaping & Prefetching
        self._worker_task = None
        self._listener_task = None"""
content = content.replace(init_old, init_new)

# 2. Add tasks lifecycle and worker methods
methods_new = """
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
"""
content = content.replace("    def _current_period(self) -> str:", methods_new + "\n    def _current_period(self) -> str:")

# 3. Update aclose
aclose_old = '    async def aclose(self) -> None:\n        close_redis = getattr(self.redis_client, "aclose", None)'
aclose_new = """    async def aclose(self) -> None:
        if self._worker_task:
            self._worker_task.cancel()
        if self._listener_task:
            self._listener_task.cancel()
        close_redis = getattr(self.redis_client, "aclose", None)"""
content = content.replace(aclose_old, aclose_new)

# 4. Synthesize refactor
synthesize_parts = content.split("        if new_future is not None:\n")
if len(synthesize_parts) == 2:
    synthesize_part1 = synthesize_parts[0]
    synthesize_part2 = synthesize_parts[1]
    
    else_split = synthesize_part2.split("\n        else:\n")
    
    body_old = else_split[0]
    remainder = "\n        else:\n" + "\n        else:\n".join(else_split[1:])
    
    body_new = """        if new_future is not None:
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
"""
    fallback_body = "\n".join(["    " + line for line in body_old.split("\n")])
    
    final_content = synthesize_part1 + body_new + "\n" + fallback_body + remainder
    
    with open("services/api/services/translation_audio.py", "w") as f:
        f.write(final_content)
    print("TTS Architecture successfully upgraded to Queue + PubSub + Prefetch!")
else:
    print("Could not find insertion point.")
