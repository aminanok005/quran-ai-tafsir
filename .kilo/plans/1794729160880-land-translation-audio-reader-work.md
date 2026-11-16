# Land Quota-Aware Translation Audio + Reader Control Bar — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Land the uncommitted quota-aware translation-audio work in `apps/web` as a coherent, tested change set with no dead code, no fake loading states, and no untested new API surface.

**Architecture:** The Reader keeps one `ReaderAudioPlayback` controller (`apps/web/src/lib/quran/reader-audio-playback.ts`) as the single source of playback truth. `page.tsx` owns generation lifecycle state (progress, quota, abort handle) and passes it down to a single `AyahControlBar1Row` instance shape that is rendered at both responsive breakpoints. `ApiClient` (`apps/web/src/lib/api/client.ts`) is the only network boundary and owns the SSE parsing for `generate-missing`.

**Tech Stack:** Next.js 14.2.5 (app router), React 18, TypeScript 5 (`strict: false`, `strictNullChecks: true`), Jest 29 + @testing-library/react 14, Tailwind CSS 3, lucide-react.

**Spec:** `frontend-ui-refactor-prompt.md` (1-row control bar, hover tooltips, per-trigger loading states) and `.agent-work/FINAL_SESSION_HANDOVER.md` (quota/Single-Flight invariants).

## Global Constraints

- This agent owns `apps/web/**` and `.agent-work/KILO_REPORT.md` only. Backend (`services/api/**`), `docs/**`, root `.gitignore`, and root-level scripts are **not executable here** — see "Handoff".
- Thai-first UI copy; preserve Arabic text and RTL. Do not change existing Thai strings unless a task says so.
- Never fabricate Quran text, translations, or citations.
- No dependency installation, no commit, no push without explicit approval.
- `apps/web/tsconfig.json` has `strict: false` but `strictNullChecks: true`; do not rely on `any` to silence errors — add real prop types.
- Cache hits must consume zero quota; the client must not call a generation endpoint when audio is already ready.

## Current State (verified during planning)

- `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx` (652 lines) is **untracked**.
- `ReaderAudioControls` is imported at `apps/web/app/page.tsx:19` and used only inside the `playbackControls` helper at `page.tsx:1187-1215`, which now has **zero call sites** (both render sites were replaced by `AyahControlBar1Row` at `page.tsx:1606` and `page.tsx:1771`).
- Test baseline is **reported** as 173 passing (`FINAL_SESSION_HANDOVER.md`) but was not re-run during planning; the executor must establish the baseline first.

---

## Task 1: Establish baseline and remove committed junk from `apps/web`

**Files:**
- Delete: `apps/web/app/page.tsx.current`, `apps/web/app/page.tsx.orig`, `apps/web/app/page.tsx.orig2`, `apps/web/app/page.tsx.working`
- Delete: `apps/web/src/components/workspace/ReaderAudioControls.tsx.backup`

**Interfaces:**
- Consumes: nothing.
- Produces: a clean tree so later diffs are reviewable.

- [ ] **Step 1: Record the baseline**

Run: `cd apps/web && npm test`
Expected: record the exact pass/fail counts. If any test fails, stop and report — do not build on a red baseline.

- [ ] **Step 2: Confirm the five files are unreferenced**

Run: `rg -n "page\.tsx\.(current|orig|orig2|working)|ReaderAudioControls\.tsx\.backup" apps/web`
Expected: no matches outside the files themselves.

- [ ] **Step 3: Delete them**

`page.tsx.*` and `ReaderAudioControls.tsx.backup` are editor leftovers, not source. Delete.

- [ ] **Step 4: Verify nothing broke**

Run: `cd apps/web && npm test`
Expected: same counts as Step 1.

---

## Task 2: Make translation generation actually cancellable

**Files:**
- Modify: `apps/web/app/page.tsx` (`handleDownloadTranslationAudio` at :1017, `handleCancelTranslationGeneration` at :1144)
- Test: `apps/web/app/page.test.tsx`

**Interfaces:**
- Consumes: `apiClient.checkSurahReadiness(surah, signal)`, `apiClient.generateMissingAyahs(surah, signal)`.
- Produces: `translationAbortRef: React.MutableRefObject<AbortController | null>` — later tasks and the unmount cleanup rely on this exact name.

**Why:** `handleCancelTranslationGeneration` currently only flips local state; the `AbortController` is a local `const` inside `handleDownloadTranslationAudio`, so the HTTP stream keeps running and its `setState` calls keep landing after cancel. The existing code comment admits this.

- [ ] **Step 1: Write the failing test**

In `page.test.tsx`, add a test named `cancelling translation generation aborts the in-flight readiness and stream requests`. Mock `apiClient.checkSurahReadiness` to capture the `AbortSignal` and never resolve; click the download/prepare control, then click `ยกเลิก`; assert the captured signal is aborted (`expect(signal.aborted).toBe(true)`) and that the progress region shows the cancelled phase.

- [ ] **Step 2: Run it and confirm it fails**

Run: `cd apps/web && npx jest app/page.test.tsx -t "cancelling translation generation"`
Expected: FAIL — signal never aborted.

- [ ] **Step 3: Hoist the controller into a ref**

In `page.tsx` `Reader`, add `const translationAbortRef = useRef<AbortController | null>(null);`. In `handleDownloadTranslationAudio`, replace the local `const controller = new AbortController();` with an assignment to `translationAbortRef.current` and `null` it in the `finally`. In `handleCancelTranslationGeneration`, call `translationAbortRef.current?.abort()` before setting the `cancelled` phase.

- [ ] **Step 4: Abort on unmount**

Add a `useEffect(() => () => translationAbortRef.current?.abort(), [])` in `Reader` so a route change cannot leave a stream running.

- [ ] **Step 5: Run the test**

Run: `cd apps/web && npx jest app/page.test.tsx -t "cancelling translation generation"`
Expected: PASS

- [ ] **Step 6: Guard against post-abort state writes**

In the `for await` loop, after `if (controller.signal.aborted) break;` also return without setting `translationAudioState` to `ready`. Assert this with a second test: `does not mark translation audio ready when the stream is aborted mid-generation`.

---

## Task 3: Reset translation generation state when the ayah changes

**Files:**
- Modify: `apps/web/app/page.tsx` (`updateAyahSelection` at :896)
- Test: `apps/web/app/page.test.tsx`

**Interfaces:**
- Consumes: `setTranslationGenerationProgress`, `setTranslationAudioState` from Task 2's scope.

**Why:** `selectSurah` (:886-887) resets progress/state, but `updateAyahSelection` — used by `selectAyah` and by playback auto-advance — does not. After generating audio for ayah 1, advancing to ayah 2 leaves `translationAudioState === 'ready'`, so the control bar claims ayah 2 has translation audio when it may not.

- [ ] **Step 1: Write the failing test**

Add `resets translation generation state when the reader moves to another ayah`: drive generation to the ready/complete state, then select a different ayah, then assert the translation status region no longer shows `พร้อมเล่นเสียงแปล`.

- [ ] **Step 2: Run it and confirm it fails**

Run: `cd apps/web && npx jest app/page.test.tsx -t "resets translation generation state"`
Expected: FAIL

- [ ] **Step 3: Reset in `updateAyahSelection`**

Add `setTranslationGenerationProgress(null); setTranslationAudioState('idle');` to `updateAyahSelection`, matching `selectSurah`.

- [ ] **Step 4: Run the test**

Expected: PASS

---

## Task 4: Single source of truth for control-bar props

**Files:**
- Modify: `apps/web/app/page.tsx` (render sites at :1606 and :1771)

**Interfaces:**
- Consumes: `AyahControlBar1Row` props from `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx:29-64`.
- Produces: `const readerControlBarProps: React.ComponentProps<typeof AyahControlBar1Row>`.

**Why:** the two JSX blocks are ~35 identical lines each and have already diverged — the second site omits `playbackStatus`, so the two responsive Readers announce different screen-reader status. Any future prop will diverge again.

- [ ] **Step 1: Write the failing test**

Add `gives both responsive readers the same playback status`. `AyahControlBar1Row` only renders its `role="status"` live region when `shouldAnnounceStatus` is true (`AyahControlBar1Row.tsx:395`), which requires the `playbackStatus` prop. So: render the page, set the controller status to `อ่านต่อเนื่องครบซูเราะฮ์แล้ว` (dispatch the `ended` event on the `reader-playback-audio` element as the existing auto-advance test does), then assert `screen.getAllByRole('status')` filtered to that exact text has length 2. Today the second instance renders none, so the length is 1.

- [ ] **Step 2: Run it and confirm it fails**

Run: `cd apps/web && npx jest app/page.test.tsx -t "same playback status"`
Expected: FAIL — received length 1, expected 2.

- [ ] **Step 3: Extract the props object**

Build `readerControlBarProps` once (a `useMemo` is not required; a plain object literal in the render body is fine) containing every prop currently passed at :1606, including `playbackStatus={playbackStatus}`. Replace both JSX blocks with `<AyahControlBar1Row {...readerControlBarProps} />`. Keep the per-instance `key`/wrapper `<article>` untouched.

- [ ] **Step 4: Run the test**

Run: `cd apps/web && npx jest app/page.test.tsx -t "same playback status"`
Expected: PASS

- [ ] **Step 5: Confirm no per-instance divergence remains**

Run: `rg -n "playbackStatus=|translationGenerationProgress=|quotaSummary=" apps/web/app/page.tsx`
Expected: each prop appears exactly once (inside the shared object).

---

## Task 5: Fix duplicate DOM ids and remove the fake buffering timer

**Files:**
- Modify: `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx`
- Test: `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.test.tsx` (create)

**Interfaces:**
- Consumes: `ReaderTranslationAudioState` from `apps/web/src/lib/quran/reader-audio-playback.ts`.
- Produces: typed `ModeOptionProps` and `DownloadButtonProps` exported from the same file.

**Why:**
1. Both responsive instances render simultaneously (asserted by `page.test.tsx:558`), so the hardcoded `id="autoPlayToggle"` (:464) and `name="playbackMode"` (:81) are duplicated in one document — the labels bind to the wrong input and the radio groups cross-clear each other.
2. `handleAutoPlayToggle` (:345-350) fakes a 1000 ms buffering window with `setTimeout`, which `frontend-ui-refactor-prompt.md` explicitly forbids.
3. `ModeOption` (:72) and `DownloadButton` (:101) take destructured props with no type annotation — implicit `any`, hidden only because `strict: false`.

- [ ] **Step 1: Write the failing tests**

Create `AyahControlBar1Row.test.tsx` with:
- `generates unique auto-play and radio-group ids per instance` — render two instances, assert `document.querySelectorAll('#autoPlayToggle').length === 1` fails today; assert the two auto-play inputs have different `id`s and the two radio groups have different `name`s.
- `does not show an auto-play buffering spinner without a real translation request` — render with `playbackMode="recitation"`, click the switch, advance fake timers by 5000 ms, assert no `กำลังโหลด`/spinner appears (today the 1000 ms timer flips `isAutoPlayBuffering`).

- [ ] **Step 2: Run them and confirm they fail**

Run: `cd apps/web && npx jest src/components/ayah-control-bar`
Expected: FAIL on both.

- [ ] **Step 3: Use `useId()`**

Import `useId` from React. Derive `const autoPlayId = useId();` and `const radioGroupName = useId();`. Use `autoPlayId` for the checkbox `id` and both `htmlFor` attributes (:461, :474); use `radioGroupName` for `ModeOption`'s `name` (pass it as a prop).

- [ ] **Step 4: Delete the fake timer**

Remove the `setTimeout` in `handleAutoPlayToggle` and the `isAutoPlayBuffering` state. Drive the spinner from `translationAudioState === 'checking_cache' || translationAudioState === 'loading'`, which is already the real signal.

- [ ] **Step 5: Type the sub-components**

Add `interface ModeOptionProps { mode: ReaderAudioMode; label: string; description: string; selected: boolean; disabled: boolean; onSelect: () => void; radioGroupName: string }` and `interface DownloadButtonProps { isGenerating: boolean; onClick: () => void; disabled: boolean; progress: ReaderControlBarProps['translationGenerationProgress']; quotaExhausted: boolean; onCancel?: () => void }`. Export both.

- [ ] **Step 6: Run the tests**

Run: `cd apps/web && npx jest src/components/ayah-control-bar`
Expected: PASS

---

## Task 6: Delete the dead settings plumbing

**Files:**
- Modify: `apps/web/app/page.tsx` (:19 import, :455 state, :1012 `handleOpenSettings`, :1187-1215 `playbackControls`, :1594 and :1759 class expression)
- Modify: `apps/web/app/globals.css:34`
- Modify: `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx` (`onOpenSettings` in props type :44 and destructuring :248)

**Interfaces:**
- Consumes: nothing.
- Produces: `ReaderAudioControls.tsx` and its test file remain in the tree, unused by production, for a future settings dialog.

**Why:** `ReaderAudioControls` renders no `<audio>` element (the element lives at `page.tsx:1662`), so removing `playbackControls` cannot break playback. `onOpenSettings` is destructured but never referenced inside `AyahControlBar1Row`; the settings button uses `setIsSettingsOpen`. `playbackSettingsOpen` now only toggles the `reader-ayah-card-settings-open` class, whose only CSS rule is `globals.css:34`.

- [ ] **Step 1: Confirm the dead code is unreachable**

Run: `rg -n "playbackControls|onOpenSettings|playbackSettingsOpen|reader-ayah-card-settings-open" apps/web`
Expected: matches only in `page.tsx` (the definitions listed above), the component props type, and `globals.css`. `ReaderAudioControls.test.tsx` renders the component directly — that is a component test, not a production call site; leave it.

- [ ] **Step 2: Delete**

Remove `playbackControls` (:1187-1215) and the `ReaderAudioControls` import (:19). Remove `playbackSettingsOpen` state (:455) and `handleOpenSettings` (:1012). Remove `onOpenSettings` from `ReaderControlBarProps` (:44), from the destructuring (:248), and from the shared props object created in Task 4. Replace the two className expressions (:1594, :1759) with the static `'reader-ayah-card space-y-2'`. Remove the `.reader-ayah-card-settings-open` rule from `globals.css:34`.

- [ ] **Step 3: Verify**

Run: `cd apps/web && npx tsc --noEmit`
Expected: PASS with no unused-symbol errors.
Run: `cd apps/web && npm test`
Expected: PASS, no count regression versus Task 1 baseline.

---

## Task 7: Deduplicate the quota types

**Files:**
- Modify: `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx` (:14-27)
- Modify: `apps/web/src/lib/api/client.ts` (:33-58, already `export type`)

**Interfaces:**
- Consumes: `QuotaPeriodUsage`, `QuotaSummary` exported from `apps/web/src/lib/api/client.ts`.
- Produces: single definition; `AyahControlBar1Row` imports both.

**Why:** the shapes are declared twice and must stay in sync with the backend `/quota/summary` contract.

- [ ] **Step 1: Delete the local copies**

Remove `interface QuotaPeriodUsage` and `interface QuotaSummary` (:14-27) and add `import type { QuotaPeriodUsage, QuotaSummary } from '../../lib/api/client';`. Drop the unused `QuotaPeriodUsage` import if the component only needs `QuotaSummary`.

- [ ] **Step 2: Verify**

Run: `cd apps/web && npx tsc --noEmit`
Expected: PASS.

---

## Task 8: Harden the SSE parser

**Files:**
- Modify: `apps/web/src/lib/api/client.ts` (`generateMissingAyahs` :504-565)
- Test: `apps/web/src/lib/api/client.test.ts`

**Interfaces:**
- Consumes: `GenerationProgress` (already exported from `client.ts:44`).
- Produces: unchanged signature `generateMissingAyahs(surah: number, signal?: AbortSignal): AsyncGenerator<GenerationProgress>`.

**Why:** the parser splits only on `\n` (so `\r\n` leaves a trailing `\r` that `JSON.parse` tolerates but `"data: "` prefix checks can miss), and any final line left in `buffer` when the stream ends is silently dropped.

- [ ] **Step 1: Write the failing tests**

In `client.test.ts` add:
- `parses CRLF-delimited SSE progress events` — stream `data: {"type":"progress","progress":50,...}\r\n\r\n`, assert one yielded event.
- `yields the final event when the stream ends without a trailing newline`.
- `skips malformed JSON without aborting the stream`.

- [ ] **Step 2: Run them and confirm they fail**

Run: `cd apps/web && npx jest src/lib/api/client.test.ts -t "SSE"`
Expected: FAIL (no such tests / final event dropped).

- [ ] **Step 3: Fix the parser**

Normalize `\r\n` to `\n` while decoding, and after the read loop, process whatever remains in `buffer` through the same line handler.

- [ ] **Step 4: Run the tests**

Expected: PASS.

---

## Task 9: Cover the new `ApiClient` surface

**Files:**
- Test: `apps/web/src/lib/api/client.test.ts`

**Interfaces:**
- Consumes: `checkSurahReadiness`, `getQuotaSummary`, `generateMissingAyahs` from `client.ts`; types `SurahReadiness`, `QuotaSummary`, `GenerationProgress`.

**Why:** all three are new, unauthenticated-`credentials: 'include'` calls with hand-rolled payload validation and zero tests. The validation branches (`throw new Error('Invalid surah readiness response')`, `'Invalid quota summary response'`, `'No response body for SSE stream'`) are the parts most likely to be wrong.

- [ ] **Step 1: Write the tests**

Add, at minimum:
- `parses a surah readiness payload and forwards the abort signal` — assert URL `/api/v1/quran/translation-audio/1/readiness`, `credentials: 'include'`, and the returned `missing_ayahs`.
- `rejects a readiness payload missing missing_count` — expect `'Invalid surah readiness response'`.
- `parses a quota summary with daily and monthly periods` — assert every numeric field of both periods.
- `rejects a quota payload without a monthly period`.
- `propagates a 429 from the quota summary as a throttling error` — assert the message matches the existing `getTranslationAudio` throttling behaviour rather than a generic `API Error`.

- [ ] **Step 2: Run them**

Run: `cd apps/web && npx jest src/lib/api/client.test.ts`
Expected: PASS (these should pass against the current implementation; if one fails, the implementation is wrong — fix `client.ts`, not the test).

---

## Task 10: Restore the page-level assertions that were deleted

**Files:**
- Modify: `apps/web/app/page.test.tsx` (:551, :561, :690-691 debug logs; the `shares audio controls...` and `requests the chosen spoken translation...` tests)

**Interfaces:**
- Consumes: `apiClient.getTranslationAudio`, `apiClient.getTranslationAudioCapabilities`.

**Why:** the working-tree diff did not merely adapt these tests, it deleted coverage: the `getTranslationAudio` call-argument assertion, the `URL.createObjectURL` assertion, the `localQuranPaths` edition assertion, and the whole `applies the selected speed to the native device speech utterance` test. `reader-audio-playback.test.ts:467-485` does cover device-speech rate at the unit level, so the deleted test is genuinely redundant — but the request-shape assertions are not.

- [ ] **Step 1: Remove the debug logging**

Delete the four `console.log` calls (:551, :561, :690, :691). `console.log` in a test is a smell and pollutes CI output.

- [ ] **Step 2: Restore the request-shape assertions**

In `requests the chosen spoken translation with the selected edition and speed`, assert `getTranslationAudio` was called with `(1, 1, edition, 1.15, expect.any(AbortSignal))` and that `URL.createObjectURL` received the audio blob — the two assertions the diff removed.

- [ ] **Step 3: Keep the deletion of the device-speech test, but leave a pointer**

Replace the removed test with a one-line comment naming `reader-audio-playback.test.ts` ("uses the selected rate for %s device speech") as the covering test, so the next reader does not re-add it.

- [ ] **Step 4: Run**

Run: `cd apps/web && npx jest app/page.test.tsx`
Expected: PASS, with strictly more assertions than the current working tree.

---

## Task 11: Full validation gate

**Files:** none.

- [ ] **Step 1: Typecheck**

Run: `cd apps/web && npx tsc --noEmit`
Expected: PASS.

- [ ] **Step 2: Lint**

Run: `cd apps/web && npm run lint`
Expected: no new warnings versus baseline. Fix unused destructured `reciterName` in both `onUpdateSettings` callbacks (`page.tsx:1628`, `:1793`) if the linter flags it — it is destructured and never used.

- [ ] **Step 3: Tests**

Run: `cd apps/web && npm test`
Expected: all suites pass; count ≥ Task 1 baseline.

- [ ] **Step 4: Build**

Run: `cd apps/web && npm run build`
Expected: PASS.

- [ ] **Step 5: Write the report**

Write `.agent-work/KILO_REPORT.md` listing: baseline counts, final counts, every file changed, every file deliberately left untouched, and any defect found but not fixed (with a recommendation).

---

## Review Focus

Failure modes this plan must not leave uncovered. Each is pinned to a task above.

1. **Cancel mid-generation** — must abort the HTTP stream, not just hide the UI; no state write after abort. → Task 2 Steps 1-6.
2. **Ayah switch during or after generation** — progress and readiness must not bleed onto the next ayah. → Task 3.
3. **Two responsive Readers mounted at once** — duplicate `id`/`name` attributes break label association and radio grouping. → Task 5.
4. **Quota exhausted** — the prepare control must be disabled and no request issued; the UI must name which period (daily/monthly) is exhausted. → covered by existing `isQuotaExhausted` logic; add an assertion in Task 9's component test if absent.
5. **Offline** — recitation playback is unaffected and translation shows an explicit status rather than a silent failure. → existing `isOffline` prop; verify in the Task 5 component test.
6. **Malformed/hostile SSE stream** — invalid JSON, CRLF framing, and a missing trailing newline must not hang or crash the generator. → Task 8.

---

## Handoff — requires maintainer approval (NOT executable by this agent)

These are part of "finish the worktree" but fall outside `apps/web/**`. Do not edit them under the current rules.

### H1. Repository hygiene (root)

- `.gitignore` uses root-anchored `/target/` (:49), so `services/audio-worker-rs/target/**` is tracked noise — 12 modified/untracked build artifacts appear in `git status`. Change to `target/` (unanchored) and `git rm -r --cached services/audio-worker-rs/target`.
- Untracked throwaway scripts at repo root: `add_import.py`, `integrate.py`, `integrate2.py`, `integrate_reader.py`, `replace_children.py`, `replace_exact.py`, `replace_lines.py`. These are one-off text-surgery scripts, not project tooling. Delete, or move under `scripts/` if any has lasting value (none appear to).

### H2. Backend changes (uncommitted, `services/api/**`)

Present in the working tree, reviewed as consistent with the client contract (`services/api/routers/translation_audio.py:18` prefix `/quran/translation-audio`, routes `/capabilities`, `/quota/summary`, `/{surah}/readiness`, `/{surah}/generate-missing`, `/{surah}/{ayah}`):

- `services/api/config.py` (+62)
- `services/api/routers/translation_audio.py` (+189)
- `services/api/routers/workspace.py` (+137/-…)
- `services/api/services/translation_audio.py` (+404)
- `services/api/services/quota.py` (untracked, new)
- `services/api/tests/test_translation_audio.py` (+25)
- `services/api/tests/test_translation_audio_single_flight.py` (untracked, new)
- Migrations: `0005_tts_quota_usage.py`, `980bcf71e49c_fix_quota_period_check_constraint.py`, `870cf42c57c2_fix_quota_unique_constraint.py` (all untracked)

Required validation (backend owner): `cd services/api && python3 -m pytest tests/test_translation_audio.py tests/test_translation_audio_single_flight.py -v` (reported 265 passed, 1 skipped — the skip is a pytest-anyio incompatibility on the cancellation test, which is the same behaviour Task 2 fixes on the client side).

### H3. Documentation

- `docs/architecture/OVERVIEW.md` (+42) — describe the quota accounting and Single-Flight invariants.
- `.agent-work/CLINE_REPORT.md` — superseded by `.agent-work/KILO_REPORT.md` (Task 11 Step 5).

### H4. Operator actions (blocked on credentials, not code)

From `FINAL_SESSION_HANDOVER.md`: `.env.local` needs `TTS_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta` and a real `TTS_API_KEY`; the Generative Language API must be enabled; model names `gemini-2.5-flash-preview-tts` / `gemini-2.5-pro-preview-tts` need confirmation via `models.list`. Until then, end-to-end TTS generation stays unverified and the plan's frontend work is validated against mocked transports only.

---

## Risks

| Risk | Mitigation |
|------|------------|
| Deleting `playbackControls` breaks a render path not found by grep | Step 1 of Task 6 greps every symbol; `ReaderAudioControls` renders no `<audio>` (element is at `page.tsx:1662`), so playback cannot break. `npm run build` in Task 11 catches a missed reference. |
| Baseline is red, so "no regression" is meaningless | Task 1 Step 1 records exact counts before any edit and stops if red. |
| Task 4's shared props object hides a per-instance difference that was intentional | None found — the only difference was the missing `playbackStatus`, which is a bug. |
| `useId()` output contains `:` characters, which are awkward in CSS selectors | Nothing in `apps/web` selects `#autoPlayToggle`; verified by grep in Task 5 Step 1. |
| Backend changes are validated only by report, not by this agent | Handoff section H2 names the exact command and expected counts. |