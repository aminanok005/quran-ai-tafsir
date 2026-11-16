'use client';

import React, { useState, useCallback, useRef, useEffect, useId } from 'react';
import { Play, Pause, Loader2, Bookmark, Sparkles, Settings, Check, Download, X, AlertCircle, TrendingUp } from 'lucide-react';
import type { ReaderAudioPlaybackState, ReaderAudioMode, ReaderAudioLanguage, ReaderAudioSpeed, ReaderTranslationAudioState } from '../../lib/quran/reader-audio-playback';
import type { QuotaSummary } from '../../lib/api/client';

export interface AudioSettings {
  reciterId: string;
  reciterName: string;
  translationLang: string;
  playbackSpeed: ReaderAudioSpeed;
}

interface ReaderControlBarProps {
  ayahNumber: number;
  playbackState: ReaderAudioPlaybackState;
  translationAudioState: ReaderTranslationAudioState;
  playbackMode: ReaderAudioMode;
  playbackLanguage: ReaderAudioLanguage;
  playbackSpeed: ReaderAudioSpeed;
  audioUrl: string;
  isOffline?: boolean;
  onPlayAudio: () => Promise<void>;
  onStop: () => Promise<void>;
  onToggleAutoPlay: (enabled: boolean) => void;
  onSaveNote: () => void;
  onAskAI: () => void;
  onUpdateSettings: (newSettings: Partial<AudioSettings>) => void;
  surahNumber?: number;
  onDownloadTranslationAudio?: () => Promise<void>;
  onCancelTranslationGeneration?: () => void;
  onFetchQuotaSummary?: () => Promise<void>;
  translationGenerationProgress?: {
    progress: number;
    message: string;
    generated: number;
    total: number;
    currentAyah?: number;
    error?: string;
    phase?: 'checking_cache' | 'identifying_missing' | 'generating' | 'persisting' | 'complete' | 'error' | 'cancelled';
    elapsedMs?: number;
    stalled?: boolean;
    startedAt?: number;
  } | null;
  quotaSummary?: QuotaSummary | null;
  quotaLoading?: boolean;
  playbackStatus?: string;
}

const modeLabels = {
  recitation: { label: 'เสียงอ่าน', description: 'อ่านอัลกุรอานโดยไม่มีคำแปล' },
  translation: { label: 'เสียงแปลไทย', description: 'ฟังคำแปลภาษาไทยเท่านั้น' },
  'recitation-then-translation': { label: 'เสียงอ่านและเสียงแปลไทย', description: 'อ่านอัลกุรอานตามด้วยคำแปลภาษาไทย' },
};

export interface ModeOptionProps {
  mode: ReaderAudioMode;
  label: string;
  description: string;
  selected: boolean;
  disabled: boolean;
  onSelect: () => void;
  radioGroupName: string;
}

function ModeOption({ mode, label, description, selected, disabled, onSelect, radioGroupName }: ModeOptionProps) {
  return (
    <label
      className={`flex items-center gap-3 p-2.5 rounded-lg border-2 cursor-pointer transition ${
        selected ? 'border-[#0E5E4F] bg-[#E6F4F1]' : 'border-slate-200 hover:border-[#0E5E4F]/50'
      }`}
    >
      <input
        type="radio"
        name={radioGroupName}
        value={mode}
        checked={selected}
        onChange={onSelect}
        disabled={disabled}
        className="w-4 h-4 text-[#0E5E4F] focus:ring-2 focus:ring-[#0E5E4F] focus:ring-offset-2 appearance-none border-slate-300 checked:border-[#0E5E4F] checked:bg-[#0E5E4F] disabled:opacity-50 disabled:cursor-not-allowed"
        aria-disabled={disabled}
      />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-slate-900 truncate">{label}</span>
          {disabled && <span className="text-[10px] px-1.5 py-0.5 bg-amber-50 text-amber-700 rounded">ขาดเสียงแปล</span>}
        </div>
        <p className="text-[11px] text-slate-500 truncate">{description}</p>
      </div>
      {selected && <Check className="w-4 h-4 text-[#0E5E4F] flex-shrink-0" />}
    </label>
  );
}

export interface DownloadButtonProps {
  isGenerating: boolean;
  onClick: () => void;
  disabled: boolean;
  progress: ReaderControlBarProps['translationGenerationProgress'];
  quotaExhausted: boolean;
  onCancel?: () => void;
}

function DownloadButton({
  isGenerating,
  onClick,
  disabled,
  progress,
  quotaExhausted,
  onCancel
}: DownloadButtonProps) {
  if (isGenerating && progress) {
    const formatElapsed = (ms: number) => {
      const seconds = Math.floor(ms / 1000);
      const minutes = Math.floor(seconds / 60);
      const remainingSeconds = seconds % 60;
      if (minutes > 0) return `${minutes}:${remainingSeconds.toString().padStart(2, '0')}`;
      return `${seconds}s`;
    };

    const getPhaseLabel = (phase?: string) => {
      switch (phase) {
        case 'checking_cache': return 'กำลังตรวจสอบเสียงที่มีอยู่...';
        case 'identifying_missing': return 'กำลังตรวจสอบเสียงที่ยังขาด...';
        case 'generating': return 'กำลังสร้างเสียงแปลไทย...';
        case 'persisting': return 'กำลังบันทึกเสียง...';
        case 'complete': return 'เตรียมเสียงแปลไทยเรียบร้อยแล้ว';
        case 'error': return 'เกิดข้อผิดพลาด';
        case 'cancelled': return 'การสร้างเสียงถูกยกเลิก';
        default: return progress.message || 'กำลังดำเนินการ...';
      }
    };

    return (
      <div className="w-full space-y-2">
        <div className="flex items-center justify-between gap-2">
          <button
            onClick={onCancel}
            disabled={progress.phase === 'complete' || progress.phase === 'error' || progress.phase === 'cancelled'}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-slate-100 text-slate-700 text-sm font-medium rounded-lg transition disabled:opacity-50 disabled:cursor-not-allowed hover:bg-slate-200"
          >
            <X className="w-4 h-4" />
            <span>ยกเลิก</span>
          </button>
          <button
            onClick={onClick}
            disabled={true}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-[#0E5E4F] text-white text-sm font-medium rounded-lg cursor-wait"
          >
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>{getPhaseLabel(progress.phase)}</span>
          </button>
        </div>
        <div className="w-full bg-slate-200 rounded-full h-2">
          <div
            className={`h-2 rounded-full transition-all duration-300 ${
              progress.phase === 'error' ? 'bg-red-500' :
              progress.phase === 'cancelled' ? 'bg-amber-500' :
              progress.phase === 'complete' ? 'bg-[#0E5E4F]' : 'bg-[#0E5E4F]'
            }`}
            style={{ width: `${progress.progress}%` }}
          />
        </div>
        <p className="text-[11px] text-slate-500 text-center">
          {progress.generated > 0 && progress.total > 0
            ? `สร้างแล้ว ${progress.generated} / ${progress.total} อายะฮ์`
            : progress.currentAyah
            ? `กำลังสร้างอายะฮ์ ${progress.currentAyah}...`
            : 'กำลังเตรียม...'}
        </p>
        {progress.elapsedMs && (
          <p className="text-[10px] text-slate-400 text-center font-mono tabular-nums">
            เวลาที่ผ่านไป: {formatElapsed(progress.elapsedMs)}
          </p>
        )}
        {progress.stalled && (
          <p className="text-[11px] text-amber-600 text-center" role="status" aria-live="polite">
            ⚠ การเตรียมเสียงใช้เวลานานกว่าปกติ ระบบอาจกำลังรอการตอบกลับจากบริการเสียง
          </p>
        )}
        {progress.error && (
          <p className="text-[11px] text-red-600 text-center" role="alert">ข้อผิดพลาด: {progress.error}</p>
        )}
        {progress.phase === 'complete' && (
          <p className="text-[11px] text-[#0E5E4F] text-center font-medium" role="status" aria-live="polite">
            ✓ เตรียมเสียงแปลไทยเรียบร้อยแล้ว
          </p>
        )}
        {progress.phase === 'cancelled' && (
          <p className="text-[11px] text-amber-700 text-center" role="status" aria-live="polite">
            การสร้างเสียงถูกยกเลิก
          </p>
        )}
      </div>
    );
  }

  if (isGenerating) {
    return (
      <button
        onClick={onClick}
        disabled={disabled}
        className="w-full mt-2 flex items-center justify-center gap-2 px-4 py-2.5 bg-[#0E5E4F] hover:bg-[#073B32] text-white text-sm font-medium rounded-lg transition disabled:opacity-60 disabled:cursor-not-allowed"
      >
        <Loader2 className="w-4 h-4 animate-spin" />
        <span>กำลังสร้างเสียงแปล...</span>
      </button>
    );
  }

  if (quotaExhausted) {
    return (
      <button
        onClick={onClick}
        disabled={true}
        className="w-full mt-2 flex items-center justify-center gap-2 px-4 py-2.5 bg-red-100 text-red-700 text-sm font-medium rounded-lg cursor-not-allowed"
      >
        <AlertCircle className="w-4 h-4" />
        <span>โควตาหมด - ไม่สามารถดาวน์โหลดได้</span>
      </button>
    );
  }

  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className="w-full mt-2 flex items-center justify-center gap-2 px-4 py-2.5 bg-[#0E5E4F] hover:bg-[#073B32] text-white text-sm font-medium rounded-lg transition disabled:opacity-60 disabled:cursor-not-allowed"
    >
      <Download className="w-4 h-4" />
      <span>ดาวน์โหลดเสียงแปล</span>
    </button>
  );
}

export default function AyahControlBar1Row({
  ayahNumber,
  playbackState,
  translationAudioState,
  playbackMode,
  playbackLanguage,
  playbackSpeed,
  audioUrl,
  isOffline = false,
  onPlayAudio,
  onStop,
  onToggleAutoPlay,
  onSaveNote,
  onAskAI,
  onUpdateSettings,
  surahNumber,
  onDownloadTranslationAudio,
  onCancelTranslationGeneration,
  onFetchQuotaSummary,
  translationGenerationProgress,
  quotaSummary,
  quotaLoading,
  playbackStatus,
}: ReaderControlBarProps) {
  const isPlaying = playbackState !== 'idle';
  const isAutoPlaying = playbackState === 'auto';
  const isTranslationMode = playbackMode !== 'recitation';
  const isTranslationReady = translationAudioState === 'ready';
  const isTranslationLoading = translationAudioState === 'checking_cache' || translationAudioState === 'loading';
  const isTranslationError = translationAudioState === 'error';

  const [isAudioLoading, setIsAudioLoading] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isLocalGeneration, setIsLocalGeneration] = useState(false);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const settingsButtonRef = useRef<HTMLButtonElement>(null);
  const settingsPanelRef = useRef<HTMLDivElement>(null);
  const panelContainerRef = useRef<HTMLDivElement>(null);
  const quotaRequestedRef = useRef(false);
  const autoPlayToggleId = useId();
  const playbackModeRadioName = useId();

  // Fetch quota summary when settings panel opens in translation mode
  useEffect(() => {
    if (!isSettingsOpen) {
      quotaRequestedRef.current = false;
      return;
    }
    if (!isTranslationMode || !onFetchQuotaSummary || quotaRequestedRef.current) return;
    // One request per panel open: a failed summary must not trigger an endless refetch loop.
    quotaRequestedRef.current = true;
    void onFetchQuotaSummary();
  }, [isSettingsOpen, isTranslationMode, onFetchQuotaSummary]);

  useEffect(() => {
    if (!isSettingsOpen) return;
    const handler = (e: MouseEvent) => {
      if (
        settingsPanelRef.current &&
        !settingsPanelRef.current.contains(e.target as Node) &&
        settingsButtonRef.current &&
        !settingsButtonRef.current.contains(e.target as Node)
      ) {
        setIsSettingsOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [isSettingsOpen]);

  useEffect(() => {
    if (!isSettingsOpen) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsSettingsOpen(false);
        settingsButtonRef.current?.focus();
      }
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [isSettingsOpen]);

  const handlePlayClick = useCallback(async () => {
    if (isPlaying) {
      setIsAudioLoading(true);
      try {
        await onStop();
      } catch (e) {
        console.error(e);
      } finally {
        setIsAudioLoading(false);
      }
      return;
    }
    if (isTranslationMode && !isTranslationReady && !isTranslationError) {
      // Auto-trigger translation audio generation for the entire surah
      if (onDownloadTranslationAudio) {
        setIsAudioLoading(true);
        try {
          await onDownloadTranslationAudio();
        } catch (e) {
          console.error(e);
        } finally {
          setIsAudioLoading(false);
        }
      }
      return;
    }
    setIsAudioLoading(true);
    try {
      await onPlayAudio();
    } catch (e) {
      console.error(e);
    } finally {
      setIsAudioLoading(false);
    }
  }, [isPlaying, isTranslationMode, isTranslationReady, isTranslationError, onPlayAudio, onStop, onDownloadTranslationAudio]);

  const handleAutoPlayToggle = useCallback(() => {
    onToggleAutoPlay(!isAutoPlaying);
  }, [isAutoPlaying, onToggleAutoPlay]);

  const handleModeChange = useCallback((mode: ReaderAudioMode) => {
    onUpdateSettings({ translationLang: mode });
    setIsSettingsOpen(false);
  }, [onUpdateSettings]);

  const generationPhase = translationGenerationProgress?.phase;
  const isGenerationActive = generationPhase === 'checking_cache'
    || generationPhase === 'identifying_missing'
    || generationPhase === 'generating'
    || generationPhase === 'persisting';
  const isGeneratingTranslation = isGenerationActive || isLocalGeneration;

  const handleDownloadTranslation = useCallback(async () => {
    if (!onDownloadTranslationAudio || isGeneratingTranslation) return;
    setIsLocalGeneration(true);
    setGenerationError(null);
    try {
      await onDownloadTranslationAudio();
    } catch (e) {
      setGenerationError(e instanceof Error ? e.message : 'ไม่สามารถสร้างเสียงแปลได้');
    } finally {
      setIsLocalGeneration(false);
    }
  }, [onDownloadTranslationAudio, isGeneratingTranslation]);

  const hasRecitationAudio = audioUrl && audioUrl.length > 0;
  const isPlayDisabled = isAudioLoading || (!hasRecitationAudio && playbackMode !== 'translation');

  // Check quota exhaustion
  const isDailyQuotaExhausted = quotaSummary?.enabled === true && (quotaSummary.daily.remaining_chars <= 0 || quotaSummary.daily.remaining_requests <= 0);
  const isMonthlyQuotaExhausted = quotaSummary?.enabled === true && (quotaSummary.monthly.remaining_chars <= 0 || quotaSummary.monthly.remaining_requests <= 0);
  const isQuotaExhausted = isDailyQuotaExhausted || isMonthlyQuotaExhausted;

  const playButtonText = isAudioLoading
    ? 'กำลังอ่าน'
    : isPlaying
    ? 'หยุด'
    : isTranslationMode && !isTranslationReady && !isTranslationError
    ? 'กำลังเตรียม...'
    : isTranslationError
    ? 'ไม่มีเสียงแปล'
    : 'ฟังเสียง';

  const playButtonAriaLabel = isPlaying
    ? 'หยุดการเล่นเสียง'
    : isTranslationMode && !isTranslationReady
    ? 'กำลังเตรียมเสียงแปล'
    : 'ฟังเสียง';

  // Status announcements for screen readers - only announce significant events
  const shouldAnnounceStatus = playbackStatus !== '' && playbackStatus !== 'พร้อมเล่นเสียง';

  return (
    <div role="group" aria-label="การทำงานของอายะฮ์" className="w-full mt-4 p-2 bg-[#F8FAFC] border border-slate-200/80 rounded-xl shadow-2xs relative">
      {shouldAnnounceStatus && (
        <div
          role="status"
          aria-live="polite"
          aria-atomic="true"
          className="sr-only"
        >
          {playbackStatus}
        </div>
      )}
      <div className="flex items-center justify-between gap-2 flex-wrap py-1 px-2">
        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            onClick={handlePlayClick}
            disabled={isPlayDisabled}
            className="group relative flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all duration-200 shadow-2xs bg-[#0E5E4F] hover:bg-[#0E5E4F]/90 text-white disabled:opacity-75"
            aria-label={playButtonAriaLabel}
          >
            {isAudioLoading ? (
              <Loader2 className="w-4 h-4 animate-spin text-white" />
            ) : isPlaying ? (
              <Pause className="w-4 h-4 fill-white" />
            ) : (
              <Play className="w-4 h-4 fill-white" />
            )}
            <span>{playButtonText}</span>
            <span className="pointer-events-none absolute -top-9 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              {isPlaying ? 'คลิกเพื่อหยุด' : isTranslationMode && !isTranslationReady ? 'กำลังเตรียมเสียงแปล' : 'ฟังอายะฮ์นี้'}
            </span>
          </button>
          <button
            onClick={onSaveNote}
            className="group relative flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 rounded-lg text-xs font-medium transition shadow-2xs"
            aria-label="บันทึกลงโน้ต"
          >
            <Bookmark className="w-3.5 h-3.5 text-slate-500 group-hover:text-[#0E5E4F]" />
            <span>บันทึกลงโน้ต</span>
            <span className="pointer-events-none absolute -top-9 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              บันทึกอายะฮ์นี้ลงในโน้ตส่วนตัว
            </span>
          </button>
          <button
            onClick={onAskAI}
            className="group relative flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 rounded-lg text-xs font-medium transition shadow-2xs"
            aria-label="ถาม AI"
          >
            <Sparkles className="w-3.5 h-3.5 text-amber-500" />
            <span>ถาม AI</span>
            <span className="pointer-events-none absolute -top-9 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              ถาม AI อธิบายอายะฮ์นี้
            </span>
          </button>
        </div>
        <div className="flex items-center gap-3 flex-shrink-0">
          {isTranslationMode && (
            <div className="flex items-center gap-2 px-2 py-1 rounded-lg bg-white/50 border border-slate-200/50">
              {isTranslationLoading && <Loader2 className="w-4 h-4 animate-spin text-[#0E5E4F]" />}
              {isTranslationReady && !isTranslationLoading && <span className="text-[10px] font-medium text-emerald-600">พร้อมเล่นเสียงแปล</span>}
              {isTranslationError && <span className="text-[10px] font-medium text-amber-600">ไม่มีเสียงแปล</span>}
            </div>
          )}

          <label htmlFor={autoPlayToggleId} className="relative inline-flex h-5 w-9 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none" style={{ backgroundColor: isAutoPlaying ? '#0E5E4F' : '#e2e8f0' }}>
            <input
              type="checkbox"
              id={autoPlayToggleId}
              role="switch"
              checked={isAutoPlaying}
              onChange={handleAutoPlayToggle}
              className="sr-only"
              aria-label="เล่นต่อเนื่อง"
            />
            <span className="pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out" style={{ transform: isAutoPlaying ? 'translateX(20px)' : 'translateX(0)' }} />
          </label>
          <label htmlFor={autoPlayToggleId} className="text-xs font-medium text-slate-700 cursor-pointer">เล่นต่อเนื่อง</label>

          <div className="group relative">
            <button
              ref={settingsButtonRef}
              onClick={(e) => {
                e.stopPropagation();
                setIsSettingsOpen(!isSettingsOpen);
              }}
              className="flex items-center gap-1.5 p-1.5 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg transition shadow-2xs disabled:opacity-60"
              aria-label="ตั้งค่าเสียงอ่านและเสียงแปล"
              aria-expanded={isSettingsOpen}
              aria-haspopup="dialog"
            >
              {isGeneratingTranslation ? (
                <Loader2 className="w-5 h-5 animate-spin text-[#0E5E4F]" />
              ) : (
                <Settings className="w-5 h-5 text-slate-500" />
              )}
            </button>
          </div>
        </div>

      </div>
      {isTranslationMode && !isTranslationReady && !isTranslationError && translationGenerationProgress && (
        <div className="w-full px-3 pb-2 pt-1">
          <div className="flex justify-between items-center text-[10px] text-slate-500 mb-1.5 font-medium">
            <span>{translationGenerationProgress.message || 'กำลังเตรียมเสียงแปล...'}</span>
            {translationGenerationProgress.total > 0 && <span>{translationGenerationProgress.generated} / {translationGenerationProgress.total}</span>}
          </div>
          <div className="w-full bg-slate-200 rounded-full h-1.5 overflow-hidden">
            <div 
              className="bg-[#0E5E4F] h-1.5 rounded-full transition-all duration-300 relative overflow-hidden" 
              style={{ width: `${Math.max(2, translationGenerationProgress.progress || 0)}%` }}
            >
              <div className="absolute inset-0 bg-white/20 w-full h-full animate-pulse" />
            </div>
          </div>
        </div>
      )}
      {isSettingsOpen && (
        <div ref={panelContainerRef} className="absolute z-50" style={{ bottom: 'calc(100% + 8px)', left: '0' }}>
          <div ref={settingsPanelRef} role="dialog" aria-modal="true" aria-label="ตั้งค่าเสียง" className="w-72 bg-white border border-slate-200 rounded-xl shadow-lg overflow-hidden">
            <div className="p-3 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">ตั้งค่าเสียง</h3>
              <button onClick={() => setIsSettingsOpen(false)} className="p-1 rounded hover:bg-slate-100 text-slate-500" aria-label="ปิดการตั้งค่า">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-3 space-y-3">
              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-2">รูปแบบการเล่นเสียง</label>
                <div className="space-y-2" role="radiogroup" aria-label="รูปแบบการเล่นเสียง">
                  {Object.keys(modeLabels).map((modeKey) => {
                    const m = modeKey;
                    const s = modeLabels[m];
                    const sel = playbackMode === m;
                    const needsT = m !== 'recitation';
                    const rdy = !needsT || isTranslationReady;
                    const missing = needsT && !isTranslationReady && !isTranslationLoading && !isTranslationError;
                    return (
                      <ModeOption
                        key={modeKey}
                        mode={m as ReaderAudioMode}
                        label={s.label}
                        description={s.description}
                        selected={sel}
                        disabled={!rdy && !missing}
                        radioGroupName={playbackModeRadioName}
                        onSelect={() => handleModeChange(m as ReaderAudioMode)}
                      />
                    );
                  })}
                </div>
              </div>

              {isTranslationMode && (
                <div className="pt-2 border-t border-slate-100">
                  <label className="block text-[11px] font-medium text-slate-600 mb-2">ภาษาเสียงแปล</label>
                  <select
                    value={playbackLanguage}
                    onChange={(e) => onUpdateSettings({ translationLang: e.target.value })}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-[#0E5E4F]/20"
                    aria-label="ภาษาเสียงแปล"
                  >
                    <option value="th">ภาษาไทย</option>
                    <option value="en">ภาษาอังกฤษ</option>
                    <option value="id">ภาษาอินโดนีเซีย</option>
                  </select>
                </div>
              )}

              {isTranslationMode && quotaSummary?.enabled && (
                <div className="pt-2 border-t border-slate-100">
                  <div className="flex items-center gap-2 mb-2">
                    <TrendingUp className="w-4 h-4 text-slate-500" />
                    <label className="block text-[11px] font-medium text-slate-600">โควตาการสร้างเสียงแปล</label>
                  </div>
                  {quotaLoading ? (
                    <div className="flex items-center gap-2 p-2 bg-slate-50 rounded-lg">
                      <Loader2 className="w-4 h-4 animate-spin text-[#0E5E4F]" />
                      <span className="text-sm text-slate-600">กำลังโหลดข้อมูลโควตา...</span>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      <div className="p-2 bg-blue-50 border border-blue-100 rounded-lg">
                        <div className="flex justify-between text-[11px] mb-1">
                          <span className="text-blue-800 font-medium">รายวัน</span>
                          <span className="text-blue-600">{quotaSummary.daily.used_chars.toLocaleString()} / {quotaSummary.daily.limit_chars.toLocaleString()} ตัวอักษร</span>
                        </div>
                        <div className="w-full bg-blue-100 rounded-full h-1.5">
                          <div
                            className="bg-blue-600 h-1.5 rounded-full transition-all duration-300"
                            style={{ width: `${quotaSummary.daily.limit_chars > 0 ? (quotaSummary.daily.used_chars / quotaSummary.daily.limit_chars) * 100 : 0}%` }}
                          />
                        </div>
                        <div className="flex justify-between text-[10px] text-blue-700 mt-1">
                          <span>คำขอ: {quotaSummary.daily.used_requests} / {quotaSummary.daily.limit_requests}</span>
                          <span>เหลือ: {quotaSummary.daily.remaining_chars.toLocaleString()} ตัวอักษร</span>
                        </div>
                      </div>
                      <div className="p-2 bg-indigo-50 border border-indigo-100 rounded-lg">
                        <div className="flex justify-between text-[11px] mb-1">
                          <span className="text-indigo-800 font-medium">รายเดือน</span>
                          <span className="text-indigo-600">{quotaSummary.monthly.used_chars.toLocaleString()} / {quotaSummary.monthly.limit_chars.toLocaleString()} ตัวอักษร</span>
                        </div>
                        <div className="w-full bg-indigo-100 rounded-full h-1.5">
                          <div
                            className="bg-indigo-600 h-1.5 rounded-full transition-all duration-300"
                            style={{ width: `${quotaSummary.monthly.limit_chars > 0 ? (quotaSummary.monthly.used_chars / quotaSummary.monthly.limit_chars) * 100 : 0}%` }}
                          />
                        </div>
                        <div className="flex justify-between text-[10px] text-indigo-700 mt-1">
                          <span>คำขอ: {quotaSummary.monthly.used_requests} / {quotaSummary.monthly.limit_requests}</span>
                          <span>เหลือ: {quotaSummary.monthly.remaining_chars.toLocaleString()} ตัวอักษร</span>
                        </div>
                      </div>
                    </div>
                  )}
                  {(isDailyQuotaExhausted || isMonthlyQuotaExhausted) && (
                    <div className="p-2 bg-red-50 border border-red-200 rounded-lg">
                      <div className="flex items-center gap-2 text-red-800">
                        <AlertCircle className="w-4 h-4 flex-shrink-0" />
                        <span className="text-sm">
                          {isDailyQuotaExhausted && isMonthlyQuotaExhausted
                            ? 'โควตารายวันและรายเดือนหมดแล้ว'
                            : isDailyQuotaExhausted
                            ? 'โควตารายวันหมดแล้ว - รอรีเซ็ตวันพรุ่งนี้'
                            : 'โควตารายเดือนหมดแล้ว - รอรีเซ็ตเดือนหน้า'}
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {isTranslationMode && (isTranslationError || isGeneratingTranslation) && (
                <div className="pt-2 border-t border-slate-100">
                  {isTranslationError && (
                    <div className="flex items-center gap-2 p-3 bg-amber-50 border border-amber-200 rounded-lg">
                      <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0" />
                      <span className="text-sm text-amber-800 flex-1">ไม่พบเสียงแปลภาษาไทยสำหรับซูเราะฮ์นี้</span>
                    </div>
                  )}
                  <DownloadButton
                    isGenerating={isGeneratingTranslation}
                    onClick={handleDownloadTranslation}
                    onCancel={onCancelTranslationGeneration}
                    disabled={isGeneratingTranslation || isQuotaExhausted}
                    progress={translationGenerationProgress}
                    quotaExhausted={isQuotaExhausted}
                  />
                  {generationError && <p className="mt-2 text-sm text-red-600 text-center">{generationError}</p>}
                </div>
              )}

              <div className="pt-2 border-t border-slate-100">
                <label className="block text-[11px] font-medium text-slate-600 mb-2">ความเร็วเสียง</label>
                <select
                  value={String(playbackSpeed)}
                  onChange={(e) => onUpdateSettings({ playbackSpeed: Number(e.target.value) as ReaderAudioSpeed })}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-[#0E5E4F]/20"
                  aria-label="ความเร็วเสียง"
                >
                  <option value="0.85">0.85x</option>
                  <option value="1">1x</option>
                  <option value="1.15">1.15x</option>
                </select>
              </div>
            </div>
            <div className="absolute w-3 h-3 bg-white border-r border-b border-slate-200 transform rotate-45 -bottom-1.5" style={{ left: '16px' }} />
          </div>
        </div>
      )}
    </div>
  );
}