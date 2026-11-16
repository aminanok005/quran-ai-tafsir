# Audio Crossfade & Offline Cache Architecture

## Overview

This document describes the audio playback architecture for the Quran Reader, featuring seamless crossfade between ayahs and persistent offline audio caching via IndexedDB.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              React UI Layer                                 │
│  ┌─────────────────┐    ┌──────────────────────┐    ┌───────────────────┐  │
│  │ ReaderAudio     │    │ ReaderAudioPlayback  │    │ WebAudioEngine    │  │
│  │ Controls        │◄───│ Coordinator          │◄───│ (Crossfade)       │  │
│  │ (UI + Status)   │    │ (Sequencing, Modes)  │    │ GainNode + Scheduling│ │
│  └────────┬────────┘    └──────────┬───────────┘    └────────┬──────────┘  │
│           │                        │                         │             │
│           ▼                        ▼                         ▼             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    ParallelAudioLoader                              │   │
│  │  ┌─────────────────┐    ┌─────────────────┐    ┌───────────────┐  │   │
│  │  │ In-flight Map   │    │ AbortController │    │ AudioIdbCache │  │   │
│  │  │ (Deduplication) │    │ (Cancellation)  │    │ (IndexedDB)   │  │   │
│  │  └─────────────────┘    └─────────────────┘    └───────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│           │                                                            │
│           ▼                                                            ▼
│  ┌─────────────────────────────────────────────────────────────────────┐
│  │                     Network / Cache Layer                           │
│  │  ┌─────────────────┐    ┌─────────────────┐    ┌───────────────┐  │
│  │  │ fetchUrlAudioBlob│    │ IndexedDB       │    │ TTS API       │  │
│  │  │ (Remote Fetch)  │◄───│ (Persistent)    │    │ (Translation) │  │
│  │  └─────────────────┘    └─────────────────┘    └───────────────┘  │
│  └─────────────────────────────────────────────────────────────────────┘
└─────────────────────────────────────────────────────────────────────────────┘
```

## Core Components

### 1. WebAudioEngine (`src/lib/quran/web-audio-engine.ts`)

**Purpose**: Seamless crossfade between consecutive ayahs using Web Audio API.

**Key Features**:
- **AudioContext Management**: Single shared AudioContext, handles suspended state
- **Crossfade Scheduling**: Linear gain ramps using `AudioParam.linearRampToValueAtTime`
- **Armed Next Buffer**: Pre-decode next ayah audio for gapless transition
- **Generation-based Cancellation**: Prevents stale playback on rapid navigation
- **Fallback Support**: Falls back to HTMLAudioElement when Web Audio unavailable

**Crossfade Algorithm**:
```typescript
// Fade duration = min(configuredMs, audioDuration/4), minimum 20ms
const fadeSec = Math.min(crossfadeMs/1000, bufferDuration/4);
if (fadeSec >= 0.02) {
  currentGain.linearRampToValueAtTime(0, now + fadeSec);
  nextGain.linearRampToValueAtTime(1, now + fadeSec);
}
```

**Configuration**:
- `DEFAULT_CROSSFADE_MS = 180` (configurable via `WebAudioEngineOptions.crossfadeMs`)

### 2. AudioIdbCache (`src/lib/quran/audio-idb-cache.ts`)

**Purpose**: Persistent offline audio storage using IndexedDB.

**Schema**:
```typescript
interface CachedAudioClip {
  key: string;           // Cache key (versioned)
  blob: Blob;            // Audio data
  contentType: string;   // MIME type
  byteLength: number;    // Size validation
  createdAt: number;     // Timestamp for TTL
  version: number;       // Schema version
}
```

**Key Features**:
- **TTL-based Expiration**: 7 days default (`DEFAULT_AUDIO_CACHE_TTL_MS`)
- **Quota Handling**: Automatic cleanup + LRU eviction on `QuotaExceededError`
- **Corruption Detection**: Validates blob size, content type, version on read
- **Atomic Operations**: Transaction-based writes
- **Versioning**: Cache key includes version for schema migrations

**Cache Key Format** (from `audio-cache-key.ts`):
```
v{version}:{source}:{reciterOrVoice}:{language}:{surah}:{ayah}:{speed}:{format}
Example: v1:recitation:ar.alafasy:ar:1:1:native:mp3
```

### 3. ParallelAudioLoader (`src/lib/quran/parallel-audio-loader.ts`)

**Purpose**: Deduplicated, cancellable parallel audio loading with cache-first strategy.

**Key Features**:
- **In-flight Deduplication**: Multiple requests for same key share one fetch
- **AbortSignal Propagation**: Cancellation flows to fetch and cache operations
- **Cache-First**: Checks IndexedDB before network
- **Cache Population**: Successful fetches stored in IndexedDB (fire-and-forget)
- **Incomplete Download Protection**: Validates blob size > 0

**Flow**:
```
load(key, fetchRemote, signal)
    │
    ├─► Check in-flight map → return existing promise if found
    │
    ├─► Create AbortController (linked to parent signal)
    │
    ├─► cache.get(key) → return if hit (status: "idb")
    │
    ├─► fetchRemote(signal) → network request
    │
    ├─► assertCompleteBlob(blob) → validate size > 0
    │
    ├─► cache.put(key, blob) → store in IndexedDB (non-blocking)
    │
    └─► Return LoadedAudioClip { key, blob, contentType, cacheStatus }
```

### 4. ReaderAudioPlayback (`src/lib/quran/reader-audio-playback.ts`)

**Purpose**: High-level playback coordinator managing recitation, translation, and AI audio modes.

**Modes**:
- `recitation`: Arabic recitation only (Alafasy)
- `translation`: Spoken translation only (device TTS or AI)
- `recitation-then-translation`: Both in sequence

**Key Features**:
- **Generation-based Cancellation**: Each start increments generation; stale callbacks ignored
- **Auto Playback**: Advances through ayahs with `onAyahChange` callback for UI sync
- **Prefetching**: Preloads next ayah translation during current playback
- **Speed Control**: Applies to recitation (Web Audio) and device TTS
- **Resource Cleanup**: Revokes blob URLs, cancels speech, stops audio on stop/dispose

**Integration with WebAudioEngine**:
```typescript
// In playRecitation():
if (webAudioEngine && loadRecitationAudio && supportsBlobAudio(url)) {
  // Preload next ayah
  if (nextUrl) loadRecitationAudio(nextSurah, nextAyah, nextUrl)
    .then(blob => webAudioEngine.decode(blob))
    .then(buffer => webAudioEngine.armNext(buffer, playbackRate));
  
  // Play current with crossfade
  return loadRecitationAudio(surah, ayah, url)
    .then(blob => webAudioEngine.decode(blob))
    .then(buffer => webAudioEngine.playBuffer(buffer, playbackRate, signal))
    .catch(() => playRecitationFallback(url, signal, generation));
}
```

### 5. Cache Key Builder (`src/lib/quran/audio-cache-key.ts`)

**Purpose**: Consistent, versioned cache keys distinguishing all audio variants.

**Key Parts**:
```typescript
interface AudioCacheKeyParts {
  source: 'recitation' | 'translation-ai';
  reciterOrVoice: string;    // e.g., 'ar.alafasy', 'th-TH-Standard'
  language: 'ar' | 'th' | 'en' | 'id';
  surah: number;
  ayah: number;
  format: string;            // 'mp3', 'wav', 'ogg', 'm4a', 'bin'
  speed?: number;            // Only for translation-ai
}
```

**Versioning**: `AUDIO_CACHE_VERSION = 1` prefixed to all keys.

## Offline-First Playback Flow

```
User selects ayah
       │
       ▼
ReaderAudioPlayback.startSingle/Auto()
       │
       ▼
playRecitation(url) called
       │
       ├─► loadRecitationAudio(surah, ayah, url)
       │       │
       │       ├─► ParallelAudioLoader.load(key, fetchRemote)
       │       │       │
       │       │       ├─► AudioIdbCache.get(key) → HIT? Return cached blob
       │       │       │
       │       │       └─► MISS → fetchUrlAudioBlob(url) → Network request
       │       │               │
       │       │               ├─► Success → cache.put(key, blob) → Return blob
       │       │               │
       │       │               └─► Failure → Throw error → Fallback to HTMLAudioElement
       │       │
       │       └─► WebAudioEngine.decode(blob) → AudioBuffer
       │
       └─► WebAudioEngine.playBuffer(buffer) → Crossfade scheduling
               │
               ├─► If armed next buffer exists → Crossfade to it
               │
               └─► Wait for duration - fadeTime
                       │
                       └─► If armed next → Crossfade to next
                       └─► Else → Wait fadeTime → Stop
```

## Online/Offline Detection

```typescript
// In page.tsx
const [isOffline, setIsOffline] = useState(false);

useEffect(() => {
  const updateNetworkStatus = () => setIsOffline(!window.navigator.onLine);
  updateNetworkStatus();
  window.addEventListener('online', updateNetworkStatus);
  window.addEventListener('offline', updateNetworkStatus);
  return () => {
    window.removeEventListener('online', updateNetworkStatus);
    window.removeEventListener('offline', updateNetworkStatus);
  };
}, []);
```

**UI Indicator**: `ReaderAudioControls` shows "⚡ ออฟไลน์" badge when `isOffline={true}`

**Status Message**: Prefixed with "ออฟไลน์: " when offline (e.g., "ออฟไลน์: กำลังเล่นอายะฮ์ 1")

## Error Handling & Graceful Degradation

| Scenario | Behavior |
|----------|----------|
| Web Audio unavailable | Falls back to HTMLAudioElement (no crossfade) |
| IndexedDB unavailable | Skip cache, fetch from network directly |
| Network fetch fails | Show error status, keep UI responsive |
| Cache quota exceeded | Cleanup expired → LRU evict oldest → Retry |
| Corrupted cache entry | Delete entry, re-fetch from network |
| Rapid ayah change | Generation cancels stale operations |
| AudioContext suspended | Resume on first user interaction |

## Testing

### Unit Tests
- `web-audio-engine.test.ts`: Crossfade scheduling, gain ramps, cancellation
- `audio-idb-cache.test.ts`: Write/read, quota, corruption, expiration
- `parallel-audio-loader.test.ts`: Deduplication, abort, cache integration
- `reader-audio-playback.test.ts`: Sequencing, modes, cancellation, prefetch

### Integration Tests
- `page.test.tsx`: Full playback flow with mocked audio/speech

### Running Tests
```bash
cd apps/web
npm test -- --runInBand
npm run typecheck
npm run build
```

## Configuration

| Parameter | Default | Location |
|-----------|---------|----------|
| Crossfade duration | 180ms | `web-audio-engine.ts:DEFAULT_CROSSFADE_MS` |
| Cache TTL | 7 days | `audio-idb-cache.ts:DEFAULT_AUDIO_CACHE_TTL_MS` |
| Cache version | 1 | `audio-cache-key.ts:AUDIO_CACHE_VERSION` |
| Voice discovery timeout | 3s | `reader-audio-playback.ts:voiceDeadline` |

## Known Limitations

1. **Crossfade requires same-origin audio**: `supportsBlobAudio()` checks URL origin; cross-origin audio uses HTMLAudioElement fallback
2. **IndexedDB not available in private browsing**: Cache disabled, network-only mode
3. **No background sync**: Cache populated only during active playback
4. **Single reciter**: Currently only Alafasy recitation supported
5. **No cache size UI**: Quota management is automatic

## Future Enhancements

- [ ] Multiple reciter support with reciter selection in UI
- [ ] Background cache preloading for entire surah
- [ ] Cache size indicator in settings
- [ ] Service Worker for offline page + audio
- [ ] Crossfade curve options (equal-power vs linear)