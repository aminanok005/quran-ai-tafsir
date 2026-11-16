import re

with open('apps/web/app/page.tsx', 'r') as f:
    content = f.read()

# 1. Imports
content = content.replace("import { ReaderAudioControls } from '../src/components/workspace/ReaderAudioControls';\n", "")
content = content.replace("import { SuggestedFollowUps }", "import AyahControlBar1Row, { type AudioSettings } from '../src/components/ayah-control-bar/AyahControlBar1Row';\nimport { SuggestedFollowUps }")

# 2. Add ReaderTranslationAudioState type
content = content.replace("  ReaderSpeechUtterance,\n} from '../src/lib/quran/reader-audio-playback';", "  ReaderSpeechUtterance,\n  ReaderTranslationAudioState,\n} from '../src/lib/quran/reader-audio-playback';")

# 3. Add states
state_anchor = "const [translationError, setTranslationError] = useState('');\n"
state_injection = r"""  const [translationAudioState, setTranslationAudioState] = useState<ReaderTranslationAudioState>('idle');
  const [translationGenerationProgress, setTranslationGenerationProgress] = useState<any>(null);
  const [quotaSummary, setQuotaSummary] = useState<any>(null);
  const [quotaLoading, setQuotaLoading] = useState(false);
"""
content = content.replace(state_anchor, state_anchor + state_injection)

# 4. Remove playbackSettingsOpen
content = content.replace("  const [playbackSettingsOpen, setPlaybackSettingsOpen] = useState(false);\n", "")

# 5. Controller onTranslationAudioState
content = content.replace("onStateChange: setPlaybackState,\n    });", "onStateChange: setPlaybackState,\n      onTranslationAudioState: setTranslationAudioState,\n    });")

# 6. Reset states
content = content.replace("setSearch('');\n    activeTafsirKey.current", "setSearch('');\n    setTranslationGenerationProgress(null);\n    setTranslationAudioState('idle');\n    activeTafsirKey.current")
content = content.replace("setAyah(value);\n    void activateTafsir", "setAyah(value);\n    setTranslationGenerationProgress(null);\n    setTranslationAudioState('idle');\n    void activateTafsir")

# 7. Listen / Stop / etc replacements
listen_block_start = content.find("  const listenToAyah = () => {")
listen_block_end = content.find("  const changePlaybackMode =", listen_block_start)

new_handlers = r"""  const startAutoPlayback = () => {
    const controller = playbackControllerRef.current;
    if (!controller) {
      setPlaybackStatus('ระบบเล่นเสียงยังไม่พร้อม กรุณาลองอีกครั้ง');
      return;
    }
    setSearch('');
    void controller.startAuto(playbackOptions());
  };
  const stopPlayback = () => {
    if (playbackState !== 'idle') playbackControllerRef.current?.stop();
  };

  const playbackStateRef = useRef(playbackState);
  useEffect(() => {
    playbackStateRef.current = playbackState;
  }, [playbackState]);

  const handlePlayAudio = useCallback(async () => {
    const controller = playbackControllerRef.current;
    if (!controller) {
      setPlaybackStatus('ระบบเล่นเสียงยังไม่พร้อม กรุณาลองอีกครั้ง');
      return;
    }
    await controller.startSingle(playbackOptions());
  }, [playbackOptions]);

  const handleStopAudio = useCallback(async () => {
    if (playbackStateRef.current !== 'idle') {
      playbackControllerRef.current?.stop();
    }
  }, []);

  const fetchQuotaSummary = useCallback(async () => {
    if (quotaLoading || quotaSummary) return;
    setQuotaLoading(true);
    try {
      const summary = await apiClient.getQuotaSummary();
      setQuotaSummary(summary);
    } catch (error) {
      console.error('Failed to fetch quota summary:', error);
    } finally {
      setQuotaLoading(false);
    }
  }, [quotaLoading, quotaSummary]);

  const handleDownloadTranslationAudio = useCallback(async () => {
    if (!surah) return;
    setTranslationGenerationProgress({
      progress: 0,
      message: 'กำลังเริ่มต้นเตรียมเสียง...',
      generated: 0,
      total: 0,
      phase: 'checking_cache'
    });
    setTranslationAudioState('loading');
    try {
      const response = await fetch(`/api/v1/quran/translation-audio/${surah}/generate-missing?edition=${playbackLanguage === 'th' ? 'th.thai' : 'en.asad'}`, {
        method: 'POST',
        headers: { 'Accept': 'text/event-stream' }
      });
      if (!response.ok) throw new Error(await response.text() || 'Failed to start generation');
      if (!response.body) throw new Error('ReadableStream not supported in this browser');
      
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let isDone = false;
      while (!isDone) {
        const { value, done } = await reader.read();
        if (done) { isDone = true; break; }
        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split('\n');
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6));
              setTranslationGenerationProgress(prev => ({
                ...prev, ...data,
                phase: data.status === 'completed' ? 'complete' : data.status === 'error' ? 'error' : (data.phase || 'generating')
              }));
              if (data.status === 'completed') {
                setTranslationAudioState('ready');
                fetchQuotaSummary();
              } else if (data.status === 'error') {
                setTranslationAudioState('error');
              }
            } catch (e) { console.error("Failed to parse SSE", e); }
          }
        }
      }
    } catch (e) {
      console.error("Translation generation failed:", e);
      setTranslationGenerationProgress(prev => ({
        ...prev!,
        error: e instanceof Error ? e.message : 'เกิดข้อผิดพลาด',
        phase: 'error'
      }));
      setTranslationAudioState('error');
    }
  }, [surah, playbackLanguage, fetchQuotaSummary]);

  const handleCancelTranslationGeneration = useCallback(() => {
    setTranslationGenerationProgress(prev => ({
      ...prev!, phase: 'cancelled', message: 'ยกเลิกแล้ว'
    }));
    setTranslationAudioState('error');
  }, []);

"""

content = content[:listen_block_start] + new_handlers + content[listen_block_end:]

# 8. Remove playbackControls and insert readerControlBarProps
playback_controls_start = content.find("  const changePlaybackSpeed = (speed: ReaderAudioSpeed) => {")
playback_controls_end = content.find("  const selectAgent = (agentId: string) => {")

new_props = r"""  const readerStatus = playbackStatus === 'พร้อมเล่นเสียง' && audioError
    ? `ยังโหลดเสียงอ่านไม่ได้: ${audioError}`
    : `${isOffline ? 'ออฟไลน์: ' : ''}${playbackStatus}`;

  const readerControlBarProps = {
    playbackState,
    translationAudioState,
    playbackMode,
    playbackLanguage,
    playbackSpeed,
    isOffline,
    onPlayAudio: handlePlayAudio,
    onStop: handleStopAudio,
    onToggleAutoPlay: (enabled: boolean) => {
      if (enabled) {
        startAutoPlayback();
      } else {
        stopPlayback();
      }
    },
    onSaveNote: async () => {
      await saveNote(`${surahName} ${surah}:${ayah}`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ'));
    },
    onAskAI: openAiExplanation,
    onUpdateSettings: ({ translationLang, playbackSpeed: nextSpeed }: Partial<AudioSettings>) => {
      if (translationLang !== undefined) {
        const mode = translationLang as ReaderAudioMode;
        if (['recitation', 'translation', 'recitation-then-translation'].includes(mode)) {
          changePlaybackMode(mode);
        } else {
          changePlaybackLanguage(translationLang as ReaderAudioLanguage);
        }
      }
      if (nextSpeed !== undefined) setPlaybackSpeed(nextSpeed);
    },
    surahNumber: surah,
    onDownloadTranslationAudio: handleDownloadTranslationAudio,
    onCancelTranslationGeneration: handleCancelTranslationGeneration,
    onFetchQuotaSummary: fetchQuotaSummary,
    translationGenerationProgress,
    quotaSummary,
    quotaLoading,
    playbackStatus: readerStatus,
  };

"""
content = content[:playback_controls_start] + new_props + content[playback_controls_end:]

# 9. Replace JSX rendering for Desktop & Mobile
content = content.replace("className={`reader-ayah-card space-y-2 ${selected && playbackSettingsOpen ? 'reader-ayah-card-settings-open' : ''}`}", 'className="reader-ayah-card space-y-2"')

old_jsx_desktop = r"""{selected && playbackControls(
                  <>
                    <button type="button" data-reader-action="save" onClick={() => { void saveNote(`${surahName} ${surah}:${ayah}`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\n\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ')); }} className="reader-action-button reader-action-secondary">
                      <Bookmark aria-hidden="true" size={18} />
                      <span>บันทึกลงโน้ต</span>
                    </button>
                    <button type="button" data-reader-action="ask" onClick={() => { setCenterView('dialogue'); setMobileView('dialogue'); }} className="reader-action-button reader-action-secondary">
                      <Sparkles aria-hidden="true" size={18} />
                      <span>ถาม AI</span>
                    </button>
                  </>,
                )}"""

jsx_replace = r"""{selected && (
                  <AyahControlBar1Row
                    {...readerControlBarProps}
                    ayahNumber={id}
                    audioUrl={audioByAyah[id] ?? ''}
                  />
                )}"""
content = content.replace(old_jsx_desktop, jsx_replace)

old_jsx_mobile = r"""{selected && playbackControls(
                      <>
                        <button type="button" data-reader-action="save" onClick={() => { void saveNote(`${surahName} ${surah}:${ayah}`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\n\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ')); }} className="reader-action-button reader-action-secondary">
                          <Bookmark aria-hidden="true" size={18} />
                          <span>บันทึกลงโน้ต</span>
                        </button>
                        <button type="button" data-reader-action="ask" onClick={openAiExplanation} className="reader-action-button reader-action-secondary">
                          <Sparkles aria-hidden="true" size={18} />
                          <span>ถาม AI</span>
                        </button>
                      </>,
                    )}"""

jsx_replace_mobile = r"""{selected && (
                      <AyahControlBar1Row
                        {...readerControlBarProps}
                        ayahNumber={id}
                        audioUrl={audioByAyah[id] ?? ''}
                        onAskAI={openAiExplanation}
                      />
                    )}"""
content = content.replace(old_jsx_mobile, jsx_replace_mobile)

with open('apps/web/app/page.tsx', 'w') as f:
    f.write(content)
