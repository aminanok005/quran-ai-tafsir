feat(translation-audio): implement quota-aware TTS system with reservation and usage tracking

Backend / Database:
- feat(services): add quota reservation system with QuotaReservation and QuotaUsageRecord dataclasses
- feat(services): implement QuotaGuard and QuotaExceededError for daily/monthly character and request limits
- feat(services): add TTS quota management settings (TT_QUOTA_DAILY_CHARS, TT_QUOTA_MONTHLY_CHARS, TT_QUOTA_DAILY_REQUESTS, TT_QUOTA_MONTHLY_REQUESTS)
- feat(services): create database migrations for TTS quota usage tracking (0005, 870cf42, 980bcf7)
- feat(routers): add /quota/summary endpoint for quota usage summary
- feat(services): integrate QuotaGuard with TranslationAudioService
- fix(services): resolve ArgumentError and IntegrityError by rewriting SQLAlchemy queries with proper select/update

Frontend / UI:
- feat(ui): add SurahReadiness, GenerationProgress, QuotaPeriodUsage, and QuotaSummary types to API client
- feat(ui): implement checkSurahReadiness method in ApiClient
- feat(ui): add translation audio readiness states to reader-audio-playback types
- feat(ui): implement phase-based progress tracking and quota summary display in ReaderAudioControls
- feat(ui): add elapsed time display and cancellation support for TTS generation

Docs:
- docs: add Audio Playback Pipeline (Feature D) section to OVERVIEW.md
- docs: update workspace studio router plan documentation

Other:
- fix(.gitignore): update gitignore patterns
- chore: resolve merge conflicts and update page.tsx, page.test.tsx