# Plan: Complete AyahControlBar1Row Integration into Quran Reader

## Current State Analysis

### Two Competing Control Systems
1. **Desktop** (lg:flex): Uses `playbackControls()` → `ReaderAudioControls` — receives real `playbackState`, works correctly
2. **Mobile** (lg:hidden): Uses `renderReaderCanvas()` → `AyahControlBar1Row` — has local state NOT connected to real playback

### Issues in `AyahControlBar1Row`
| Issue | Current Behavior | Required Behavior |
|-------|------------------|-------------------|
| Play | Calls `onPlayAudio()` which returns immediately (fire-and-forget) | Must wait for actual audio start; show Loading until playing |
| Pause | Just sets `isPlaying=false`, no controller call | Must call controller's stop method |
| State sync | Uses local `useState` | Must derive from real `playbackState` prop |
| Loading | Shows until Promise resolves (instant) | Shows until audio actually starts playing |
| Resume | Sets `isPlaying=true` without controller call | Must call controller to resume |

### Missing Integration Points
- `onSaveNote` — works but uses template literal incorrectly (`{surahName} {surah}:{ayah}`)
- `onAskAI` — works (sets view to dialogue)
- `onToggleAutoPlay` — calls `changePlaybackMode` but doesn't pass proper state
- `onUpdateSettings` — only handles speed, ignores reciter/translation

---

## Implementation Plan

### Phase 1: Unify Control Bar Rendering
**Files**: `apps/web/app/page.tsx`

1. **Modify `renderReaderCanvas`** to use a unified control bar component that works for both desktop and mobile
2. **Replace `playbackControls`** in desktop panel with the same component
3. **Pass real `playbackState`** and `onStateChange` callback to the unified component

### Phase 2: Enhance `AyahControlBar1Row` Component
**Files**: `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx`

1. **Add `playbackState` prop** — derive `isPlaying`/`isAutoPlaying` from it
2. **Add `onStateChange` prop** — for internal sync if needed
3. **Fix `handlePlayClick`**:
   - When not playing: call `onPlayAudio()`, set loading, wait for actual playback start
   - When playing: call `onStop()` (controller's stop), set loading until stopped
4. **Fix `handleAutoPlayToggle`**: Remove fake 500ms timeout; use real state
5. **Fix `handleReciterChange`**: Remove fake 400ms timeout; call `onUpdateSettings` properly
6. **Add proper TypeScript types** for all callbacks

### Phase 3: Fix Callback Wiring in page.tsx
**Files**: `apps/web/app/page.tsx`

1. **`onPlayAudio`**: Return a Promise that resolves when audio ACTUALLY starts playing (use `onStateChange` or wait for playbackState to change)
2. **`onStop`**: Expose a stop function that calls controller and waits for state to become idle
3. **`onSaveNote`**: Fix template literal to use actual values
4. **`onToggleAutoPlay`**: Properly sync with `playbackState` ('auto' vs 'single' vs 'idle')
5. **`onUpdateSettings`**: Handle all settings (reciter, translation, speed)

### Phase 4: Handle Translation Audio Preload Gate
**Files**: `apps/web/src/lib/quran/reader-audio-playback.ts`, `apps/web/app/page.tsx`

1. **Add translation audio readiness state** to component props
2. **Show loading indicator** in control bar when translation audio is being generated
3. **Disable translation play** until preload is complete (except recitation-only mode)

### Phase 5: Testing & Validation
1. TypeScript compilation
2. Unit tests for component
3. Integration test in browser:
   - Play → Loading → Playing
   - Pause → stops audio
   - Resume → continues
   - Auto-play toggle
   - Settings changes
   - Save Note / Ask AI
   - Surah/ayah navigation during playback

---

## Detailed Task List

### Task 1: Enhance `AyahControlBar1Row` into Unified Control Bar
**Files**: `apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx`

- [ ] 1.1 Rename component to `ReaderControlBar` (or keep name, enhance props)
- [ ] 1.2 Add required props:
  - `playbackState: ReaderAudioPlaybackState`
  - `translationAudioState: 'idle' | 'checking' | 'loading' | 'ready' | 'error'`
  - `onPlayAudio: () => Promise<void>` — resolves when audio starts
  - `onStop: () => Promise<void>` — resolves when stopped
  - `onToggleAutoPlay: (enabled: boolean) => void`
  - `onSaveNote: () => void`
  - `onAskAI: () => void`
  - `onUpdateSettings: (settings: Partial<AudioSettings>) => void`
  - `onOpenSettings: () => void` — triggers `ReaderAudioControls` dialog
  - `audioUrl: string` (for recitation availability)
  - `playbackMode: ReaderAudioMode`
  - `playbackLanguage: ReaderAudioLanguage`
  - `playbackSpeed: ReaderAudioSpeed`
  - `isOffline?: boolean`

- [ ] 1.3 Component derives ALL UI state from props (remove local `useState` for `isPlaying`, `isAudioLoading`, `isAutoPlay`)
  - `isPlaying = playbackState !== 'idle'`
  - `isAutoPlaying = playbackState === 'auto'`
  - `isAudioLoading` — managed internally while waiting for `onPlayAudio`/`onStop` Promise

- [ ] 1.4 Fix `handlePlayClick`:
  - When not playing: set local `isAudioLoading=true`, call `onPlayAudio()`, wait for Promise, then set `isAudioLoading=false`
  - When playing: set local `isAudioLoading=true`, call `onStop()`, wait for Promise, then set `isAudioLoading=false`
  - Catch errors, reset loading state

- [ ] 1.5 Fix `handleAutoPlayToggle`:
  - Remove fake 500ms timeout
  - Call `onToggleAutoPlay(!isAutoPlaying)` with derived `isAutoPlaying`

- [ ] 1.6 Fix `handleReciterChange`:
  - Remove fake 400ms timeout
  - Call `onUpdateSettings({ reciterName })` with actual values

- [ ] 1.7 Add Settings button that calls `onOpenSettings()` to trigger `ReaderAudioControls` dialog

- [ ] 1.8 Show translation loading indicator when `translationAudioState` is 'checking'/'loading'
- [ ] 1.9 Disable translation play button when `translationAudioState !== 'ready'` AND mode includes translation

### Task 2: Wire Callbacks in page.tsx
**Files**: `apps/web/app/page.tsx`

- [ ] 2.1 Add `translationAudioState` state (init 'idle')
- [ ] 2.2 In `createReaderAudioPlayback` dependencies, add `onTranslationAudioState` callback that updates `translationAudioState`
- [ ] 2.3 Create `handlePlayAudio`:
  - Returns `new Promise(resolve => { const unsub = setPlaybackState(prev => { if (prev === 'idle') { controller.startSingle(playbackOptions()); resolve(); } return prev; }); return () => unsub; })` — OR use a one-time effect listener pattern
  - Actually: create a one-time `onStateChange` wrapper that resolves when state leaves 'idle'

- [ ] 2.4 Create `handleStopAudio`:
  - Returns `new Promise(resolve => { const unsub = setPlaybackState(prev => { if (prev !== 'idle') { controller.stop(); resolve(); } return prev; }); return () => unsub; })`

- [ ] 2.5 Fix `onSaveNote` template literal: `` `${surahName} ${surah}:${ayah}` ``
- [ ] 2.6 Fix `onToggleAutoPlay`: map `enabled` → `'auto'` : `'single'` and call `changePlaybackMode`
- [ ] 2.7 Fix `onUpdateSettings`: handle `reciterName`, `translationLang`, `playbackSpeed`
- [ ] 2.8 Create `handleOpenSettings`: `setPlaybackSettingsOpen(true)`

### Task 3: Replace Both Render Paths
**Files**: `apps/web/app/page.tsx`

- [ ] 3.1 In `renderReaderCanvas` (mobile): Replace `AyahControlBar1Row` with enhanced component, pass all props
- [ ] 3.2 In desktop panel (around line 1517): Replace `playbackControls()` with enhanced component, pass all props
- [ ] 3.3 Remove `playbackControls` function (or keep as fallback if needed)
- [ ] 3.4 Ensure no duplicate control bars rendered at any breakpoint

### Task 4: Validation
**Commands**:

- [ ] 4.1 `cd apps/web && npx tsc --noEmit --project tsconfig.json` — PASS
- [ ] 4.2 `cd apps/web && npm test -- --runInBand` — no new failures
- [ ] 4.3 Browser: Play → Loading → Playing → Pause → Resume (verify actual audio)
- [ ] 4.4 Browser: Auto-play toggle works and reflects real state
- [ ] 4.5 Browser: Settings button opens `ReaderAudioControls` dialog
- [ ] 4.6 Browser: Save Note and Ask AI work
- [ ] 4.7 Browser: Surah/ayah switch during playback cancels properly
- [ ] 4.8 Browser: Translation loading indicator shows during preload

---

## Risk Assessment

| Risk | Mitigation |
|------|------------|
| Breaking existing `ReaderAudioControls` tests | Keep `ReaderAudioControls` as fallback; test both paths |
| Promise resolution timing | Use `playbackState` changes as source of truth, not internal promises |
| Race conditions on rapid clicks | Controller already has generation-based cancellation; respect it |
| Desktop vs mobile divergence | Single component for both; responsive CSS only |

---

## Design Decisions (Resolved)

| Decision | Resolution | Rationale |
|----------|------------|-----------|
| **Settings Dialog** | Keep `ReaderAudioControls` for settings dialog; new control bar triggers it | Preserves existing accessible dialog, status display, and audio settings UI |
| **Translation Preload State** | Add `translationAudioState` to `page.tsx` state, pass to unified control bar | Single source of truth in page state; clean prop drilling |
| **Play Promise Resolution** | `onPlayAudio` returns Promise that resolves when `playbackState` changes from 'idle' to 'single'/'auto' via one-time state listener | Uses existing `onStateChange` callback; no controller API changes needed |

---

## Recommended Approach

**Minimal viable fix**: Enhance `AyahControlBar1Row` to accept `playbackState` and derive UI from it. Wire `onPlayAudio`/`onStop` to wait for state changes. Replace `playbackControls` usage with this component. Keep `ReaderAudioControls` for settings dialog (triggered from new component).

This is safer than rewriting everything and preserves the existing working settings UI.