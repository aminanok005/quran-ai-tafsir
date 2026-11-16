# KILO REPORT — Land quota-aware translation audio + reader control bar

Plan executed: `.kilo/plans/1794729160880-land-translation-audio-reader-work.md`
Scope owned and touched: `apps/web/**` and this report. No backend, docs, root
`.gitignore`, or root-level scripts were modified.

## Baseline and result

Exit codes captured in the closure audit:

| Gate | Baseline (Task 1) | Final | Exit |
|------|-------------------|-------|------|
| `npm test` | 14 suites / 173 tests passed | **15 suites / 190 tests passed** | 0 |
| `npx tsc --noEmit` | pass | **pass** (0 bytes of output) | 0 |
| `npm run build` | pass | **pass** (`✓ Compiled successfully`, 11/11 static pages) | 0 |
| `git diff --check -- apps/web` | 42 trailing-whitespace warnings in `apps/web` | **clean** | 0 |
| `npm run lint` | not runnable | **not runnable (unchanged)** | 1 |

Build note: the first closure-audit build exited 1 in `collecting build traces`
with `ENOENT … /app/_not-found/page.js.nft.json`. Compilation, type checking,
and static generation had already succeeded; the failure came from a stale
`.next` cache left by earlier builds. Moving the gitignored `.next` directory
aside and rebuilding from clean gave exit 0 with no source change. The stale
directory was preserved at `/tmp/kilo/next-stale-*`, not deleted.

`npm run lint` runs `next lint`, which has no ESLint config in this repository
(no `.eslintrc*` at root or in `apps/web`), so it opens an interactive setup
prompt and exits 1. Approved as a pre-existing repository tooling gap and left
for a separate task; no lint config was added in this session.

## Decisions applied (approved by the user)

1. **Translation voice engine** — automatic selection from capability
   availability (`resolveTranslationVoiceEngine`) is the release behaviour. No
   manual selector is reintroduced into the 1-row control bar, no second settings
   UI and no duplicated playback controls were created. Manual engine selection
   is recorded as a Future Enhancement. Fallback behaviour and the existing
   quota, cache, and provider safeguards are unchanged.
2. **ESLint** — accepted as an existing tooling gap, documented, not configured.

## Files changed (all under `apps/web`)

| File | Change |
|------|--------|
| `app/page.tsx` | abort ref + cancel/unmount wiring, per-ayah state reset, shared `readerControlBarProps`, `readerStatus`, dead settings plumbing removed, trailing whitespace stripped |
| `app/page.test.tsx` | 3 new integration tests, restored request-shape assertions, 4 debug `console.log` removed |
| `app/globals.css` | removed the now-unused `.reader-ayah-card-settings-open` rule |
| `src/lib/api/client.ts` | SSE parser hardened (trailing-buffer flush, `data:` prefix, CRLF-safe) |
| `src/lib/api/client.test.ts` | +9 tests: readiness, quota summary, throttling, SSE framing; `TextDecoder` polyfill for jsdom |
| `src/components/ayah-control-bar/AyahControlBar1Row.tsx` | new file (was untracked); `useId` ids, real buffering state, derived generation phase, single quota fetch per panel open, typed sub-components, quota types imported from the client |
| `src/components/ayah-control-bar/AyahControlBar1Row.test.tsx` | new file, 4 tests |
| `src/components/workspace/ReaderAudioControls.tsx` | untouched by this task (only the pre-existing uncommitted `isOffline` addition) |
| `src/lib/quran/reader-audio-playback.ts` | untouched by this task (pre-existing uncommitted change) |

Deleted: `apps/web/app/page.tsx.{current,orig,orig2,working}`,
`apps/web/src/components/workspace/ReaderAudioControls.tsx.backup`.

## Task results

1. **Baseline + junk removal** — 173 tests recorded, 5 editor leftovers deleted, counts unchanged.
2. **Cancellation** — `translationAbortRef` added; `handleCancelTranslationGeneration` aborts; generation aborts on unmount; concurrent generation is refused (`if (translationAbortRef.current) return`); `ready` is not set when aborted. Tests: `cancelling translation generation aborts the in-flight readiness request`, `does not mark translation audio ready when the stream is aborted mid-generation`.
3. **Per-ayah state reset** — `updateAyahSelection` now clears progress and readiness, matching `selectSurah`. Test: `resets translation generation state when the reader moves to another ayah` (verified failing before the fix with `Received length: 2`).
4. **Single prop source** — `readerControlBarProps` shared by both responsive Readers. Test: `gives both responsive readers the same playback status` (verified failing before the fix with `Received length: 1`).
5. **Ids and buffering** — `useId()` for the auto-play input and the radio group; fake 1000 ms buffering timer and its state deleted; auto-play switch is no longer disabled by `!isTranslationMode && isAutoPlaying` (it could not be switched off in recitation mode); `ModeOptionProps` / `DownloadButtonProps` exported and typed.
6. **Dead settings plumbing** — `playbackControls`, the `ReaderAudioControls` import, `playbackSettingsOpen`, `handleOpenSettings`, `onOpenSettings`, the settings-open card class, and the dead `listenToAyah` / `changePlaybackSpeed` / `translationVoiceUnavailable` / `aiVoiceUnavailableReason` helpers removed.
7. **Quota types** — single definition in `src/lib/api/client.ts`, imported by the control bar.
8. **SSE parser** — final event is flushed when a stream ends without a newline; `data:` prefix handled without requiring a space; invalid JSON is skipped without aborting. Test: `yields the final event when the stream ends without a trailing newline` (verified failing before the fix).
9. **ApiClient coverage** — readiness parse + signal forwarding, malformed readiness, quota parse, missing monthly period, 429 propagation, three SSE framing cases, missing stream body.
10. **Page assertions** — debug logs removed; `getTranslationAudio(1, 1, edition, 1.15, expect.any(AbortSignal))` and `URL.createObjectURL(audioBlob)` assertions restored and passing across `th`/`en`/`id`; the deleted device-speech-rate test stays deleted, with a comment naming its covering unit test.

## Defects found during execution and fixed beyond the plan

1. **Infinite quota refetch loop.** The quota effect fired whenever `!quotaSummary`,
   so a failed `getQuotaSummary` (the normal case when the endpoint is absent)
   re-requested forever. This is what made the second cancellation test hang
   rather than fail: React's `act` never drained. Now one request per panel open,
   reset on close (`quotaRequestedRef`), with an explicit comment. Test:
   `fetches the quota summary once per settings open`.
2. **Cancel was unreachable during preparation.** The progress/cancel surface
   rendered only when `translationAudioState === 'error'`, and the settings button
   was disabled while generating, so a long generation could not be cancelled.
   The surface now renders while generation is active (derived from the progress
   phase), the error banner stays gated on `isTranslationError`, and the settings
   button remains clickable while generating.
3. **Playback status was lost.** Deleting the settings dialog removed the only
   renderer of `playbackStatus`. Reintroduced as `readerStatus` (offline prefix +
   "ยังโหลดเสียงอ่านไม่ได้: …") passed through `playbackStatus`, and the screen-reader
   live region was broadened from two hard-coded strings to "any non-default
   status". This stays within the spec's "strip verbose static text" rule: the
   bar renders no visible status text, only the live region.
4. **`queryByText` timing in the new ayah-reset test.** Two ayahs are needed for
   the "next ayah" control to exist; the first assertion used an exact string that
   resolved before translations arrived. Switched to a regex matcher and added a
   two-ayah fetch fixture.

## Deliberately not changed (decision recorded, no further scope)

- **Translation voice engine is automatic-only.** `changeTranslationVoiceEngine`
  and `translationVoiceChoice` are unreachable because `ReaderAudioControls` was
  their only consumer and the 1-row bar has no voice-engine control (per
  `frontend-ui-refactor-prompt.md`, which lists only mode, language, quota, speed).
  `resolveTranslationVoiceEngine(null, aiVoiceAvailable)` therefore decides the
  engine from capability availability. **Approved:** keep automatic selection for
  this release, do not reintroduce a manual selector, and record manual engine
  selection as a Future Enhancement. The now-unreachable helper and state were
  left in place rather than deleted, because removing them would silently freeze
  the engine choice and is a product decision.
- **`changePlaybackMode` / `changePlaybackLanguage` still stop playback.** Kept as-is;
  outside this plan's scope.
- **`npm run lint` is not configured.** Approved as a pre-existing gap; separate task.

## Closure audit

- **Out-of-scope files untouched.** Every modified file outside `apps/web/**`
  (`.gitignore`, `docs/architecture/OVERVIEW.md`,
  `docs/superpowers/plans/2026-11-07-workspace-studio-9router.md`,
  `services/api/**`, `services/audio-worker-rs/target/.rustc_info.json`) and every
  untracked root script has an mtime between 2026-11-14 11:57 and 2026-11-15
  01:45. This session's edits are 2026-11-15 15:26–15:39. No out-of-scope file
  has an mtime inside the session window.
- **Secrets.** No credential material was added by this work: the edited and
  created files contain no key, token, or password values (the only "token"
  matches are the literal string `'Unexpected token'` inside `SyntaxError`
  fixtures in `client.test.ts`, and `TTS_API_KEY` appears only as a variable
  name in the handoff text). `.env.local` exists on disk, is gitignored, and was
  not modified (mtime 2026-11-15 12:33, before this session).
- **Pre-existing finding, not introduced here, requires maintainer action:**
  `.cline/data/secrets.json` is **tracked in git** (committed at `HEAD`, last
  touched by `970cf25`) and contains one non-empty key `openAiApiKey` (35
  characters; value not reproduced here). It should be rotated and untracked.
- **No git mutations.** Nothing was staged, committed, reset, cleaned, or pushed;
  `git diff --cached` is empty and the branch is still
  `agents/update-readme-next-steps`.

## Handoff (unchanged from the plan; not executed here)

- `.gitignore` uses root-anchored `/target/`, so `services/audio-worker-rs/target/**`
  build artifacts appear as modified/untracked. Change to `target/` and drop the
  cached copies.
- Root-level one-off scripts remain untracked: `add_import.py`, `integrate.py`,
  `integrate2.py`, `integrate_reader.py`, `replace_children.py`,
  `replace_exact.py`, `replace_lines.py`.
- Backend changes and migrations in `services/api/**` are uncommitted and
  unvalidated here; the backend owner should run
  `python3 -m pytest tests/test_translation_audio.py tests/test_translation_audio_single_flight.py -v`.
- `.env.local` still needs `TTS_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta`
  and a real `TTS_API_KEY`; model names need confirmation via `models.list`.
  End-to-end TTS generation remains unverified, so all frontend validation above
  is against mocked transports.

No commit, push, or dependency install was performed.
### Whitespace note (closure correction)

`git diff --check` scoped to `apps/web` is clean (exit 0). A repository-wide
`git diff --check` still exits 2, but every remaining warning is in
`services/api/routers/translation_audio.py` and
`services/api/services/translation_audio.py` — pre-existing backend changes with
mtimes before this session, outside the owned scope and not touched here.
