# Master Prompt & Refactoring Specification: Compact 1-Row Quran Control Bar with Loading States & Hover Tooltips

**Role:** Senior Frontend Architect & Islamic UX/UI Engineer (React, Next.js, Tailwind CSS, Lucide Icons)  
**Task:** Refactor the Quran Reader Action Control Bar from a 2-row layout into a clean, unified **1-Row Action Bar** with non-intrusive Hover Tooltips and comprehensive Loading States for all audio & settings triggers.

---

## 🎯 1. Core Requirements Summary

1. **Single Row Layout (1 Row Consolidation):**
   - Consolidate all reader actions (`ฟังเสียง`, `บันทึกลงโน๊ต`, `ถาม AI`, `เล่นต่อเนื่อง`, `ตั้งค่าเสียงอ่านและคำแปล`) into **one single horizontal flex container**.
   - Strip verbose static text (such as `"เล่นอายะฮ์ถัดไปอัตโนมัติ"` and `"พร้อมเล่นเสียง"`) to prevent horizontal clutter and text wrapping.

2. **Non-Intrusive Hover Tooltips (Hover Popover):**
   - Replace static text descriptions with smooth, non-intrusive hover tooltips (using Tailwind / Radix UI Tooltip).
   - Tooltips pop up cleanly on hover without obstructing the Quranic text or adjacent actions.

3. **Loading Statuses & Interactive States:**
   - **`ฟังเสียง` (Audio Play Button):** Shows a spinner (`Loader2 animate-spin`) when loading/buffering audio. Switches between Play (`▶`), Pause (`⏸`), and Loading states seamlessly.
   - **`เล่นต่อเนื่อง` (Continuous Toggle):** Displays a subtle loading ring or pulsing indicator when pre-fetching the next Ayah's audio stream (`isBufferingNext`).
   - **`เลือกค่า เสียงอ่านและคำแปล` (Settings Selector):** Shows an inline spinner or skeleton pulse when switching reciters, translations, or audio speeds.

4. **Strict Negative Constraints:**
   - **DO NOT MODIFY** any other part of the interface (e.g., Ayah cards, Uthmani Arabic typography, Thai translation card, top reader header, or sidebars).

---

## 💻 2. React (JSX) & Tailwind CSS Refactored Component

```tsx
'use client';

import React, { useState } from 'react';
import { 
  Play, 
  Pause, 
  Loader2, 
  Bookmark, 
  Sparkles, 
  Settings, 
  Check, 
  Volume2 
} from 'lucide-react';

interface AudioSettings {
  reciterId: string;
  reciterName: string;
  translationLang: string;
  playbackSpeed: number;
}

interface AyahControlBarProps {
  ayahNumber: number;
  onPlayAudio?: () => void;
  onSaveNote?: () => void;
  onAskAI?: () => void;
  onToggleAutoPlay?: (enabled: boolean) => void;
  onUpdateSettings?: (newSettings: Partial<AudioSettings>) => void;
}

export default function AyahControlBar1Row({
  ayahNumber,
  onPlayAudio,
  onSaveNote,
  onAskAI,
  onToggleAutoPlay,
  onUpdateSettings,
}: AyahControlBarProps) {
  // State Management for Loading and Interactivity
  const [isPlaying, setIsPlaying] = useState(false);
  const [isAudioLoading, setIsAudioLoading] = useState(false);
  const [isAutoPlay, setIsAutoPlay] = useState(false);
  const [isAutoPlayBuffering, setIsAutoPlayBuffering] = useState(false);
  const [isSettingsLoading, setIsSettingsLoading] = useState(false);
  const [currentReciter, setCurrentReciter] = useState('อัลอะฟาซี');
  const [currentTranslation, setCurrentTranslation] = useState('ภาษาไทย');
  const [playbackSpeed, setPlaybackSpeed] = useState('1x');

  // Handle Play Audio Click with Loading Simulation
  const handlePlayClick = async () => {
    if (isPlaying) {
      setIsPlaying(false);
      return;
    }
    setIsAudioLoading(true);
    // Simulate audio fetch / buffering
    setTimeout(() => {
      setIsAudioLoading(false);
      setIsPlaying(true);
      if (onPlayAudio) onPlayAudio();
    }, 600);
  };

  // Handle Continuous Play Toggle
  const handleAutoPlayToggle = () => {
    const nextState = !isAutoPlay;
    setIsAutoPlay(nextState);
    if (nextState) {
      setIsAutoPlayBuffering(true);
      setTimeout(() => setIsAutoPlayBuffering(false), 500);
    }
    if (onToggleAutoPlay) onToggleAutoPlay(nextState);
  };

  // Handle Settings Change
  const handleReciterChange = (name: string) => {
    setIsSettingsLoading(true);
    setTimeout(() => {
      setCurrentReciter(name);
      setIsSettingsLoading(false);
    }, 400);
  };

  return (
    <div className="w-full mt-4 p-2 bg-[#F8FAFC] border border-slate-200/80 rounded-xl shadow-2xs">
      {/* UNIFIED 1-ROW ACTION BAR */}
      <div className="flex items-center justify-between gap-2 overflow-x-auto py-1 px-2 no-scrollbar">
        
        {/* LEFT GROUP: Core Action Buttons */}
        <div className="flex items-center gap-2 flex-shrink-0">
          
          {/* 1. Play / Pause Button with Loading Spinner */}
          <button
            onClick={handlePlayClick}
            disabled={isAudioLoading}
            className={`group relative flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all duration-200 shadow-2xs ${
              isPlaying 
                ? 'bg-amber-600 hover:bg-amber-700 text-white' 
                : 'bg-[#0E5E4F] hover:bg-[#0E5E4F]/90 text-white'
            } disabled:opacity-75`}
          >
            {isAudioLoading ? (
              <Loader2 className="w-4 h-4 animate-spin text-white" />
            ) : isPlaying ? (
              <Pause className="w-4 h-4 fill-white" />
            ) : (
              <Play className="w-4 h-4 fill-white" />
            )}
            <span>{isAudioLoading ? 'กำลังโหลด...' : isPlaying ? 'กำลังเล่น' : 'ฟังเสียง'}</span>

            {/* Hover Tooltip */}
            <span className="pointer-events-none absolute -top-9 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              {isPlaying ? 'กดเพื่อหยุดชั่วคราว' : 'ฟังเสียงอ่านอายะฮ์นี้'}
            </span>
          </button>

          {/* 2. Save Note Button */}
          <button
            onClick={onSaveNote}
            className="group relative flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 rounded-lg text-xs font-medium transition shadow-2xs"
          >
            <Bookmark className="w-3.5 h-3.5 text-slate-500 group-hover:text-[#0E5E4F]" />
            <span>บันทึกลงโน๊ต</span>

            {/* Hover Tooltip */}
            <span className="pointer-events-none absolute -top-9 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              บันทึกอายะฮ์นี้ลงในสมุดโน้ตส่วนตัว
            </span>
          </button>

          {/* 3. Ask AI Button */}
          <button
            onClick={onAskAI}
            className="group relative flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 rounded-lg text-xs font-medium transition shadow-2xs"
          >
            <Sparkles className="w-3.5 h-3.5 text-amber-500" />
            <span>ถาม AI</span>

            {/* Hover Tooltip */}
            <span className="pointer-events-none absolute -top-9 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              ถาม AI ช่วยอธิบายและอรรถาธิบายอายะฮ์นี้
            </span>
          </button>
        </div>

        {/* RIGHT GROUP: Continuous Toggle & Audio Settings (Merged into 1 Row) */}
        <div className="flex items-center gap-3 flex-shrink-0">
          
          {/* 4. Continuous Play Switch with Hover Popover */}
          <div className="group relative flex items-center gap-2 bg-white px-2.5 py-1.5 border border-slate-200 rounded-lg shadow-2xs">
            <button
              onClick={handleAutoPlayToggle}
              className={`relative inline-flex h-5 w-9 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
                isAutoPlay ? 'bg-[#0E5E4F]' : 'bg-slate-300'
              }`}
            >
              <span
                className={`pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                  isAutoPlay ? 'translate-x-4' : 'translate-x-0'
                }`}
              />
            </button>
            
            <span className="text-xs font-medium text-slate-700 cursor-pointer" onClick={handleAutoPlayToggle}>
              เล่นต่อเนื่อง
            </span>

            {isAutoPlayBuffering && (
              <Loader2 className="w-3 h-3 animate-spin text-[#0E5E4F]" />
            )}

            {/* Hover Tooltip Popover */}
            <span className="pointer-events-none absolute -top-9 right-0 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
              เล่นอายะฮ์ถัดไปให้อัตโนมัติเมื่อเล่นจบ
            </span>
          </div>

          {/* 5. Audio & Translation Settings Selector with Loading Spinner */}
          <div className="group relative">
            <button
              disabled={isSettingsLoading}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg text-xs font-medium text-slate-700 transition shadow-2xs disabled:opacity-60"
            >
              {isSettingsLoading ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#0E5E4F]" />
              ) : (
                <Settings className="w-3.5 h-3.5 text-slate-500" />
              )}
              
              <span className="truncate max-w-[180px]">
                {isSettingsLoading ? 'กำลังอัปเดตเสียง...' : `ตั้งค่าเสียง · ${currentReciter} · ${currentTranslation} · ${playbackSpeed}`}
              </span>

              {/* Hover Tooltip Popover */}
              <span className="pointer-events-none absolute -top-9 right-0 opacity-0 group-hover:opacity-100 transition-opacity bg-slate-900 text-white text-[11px] px-2.5 py-1 rounded shadow-md whitespace-nowrap z-20">
                เลือกผู้สำรวมเสียงอ่าน ภาษาคำแปล และความเร็วในการเล่น
              </span>
            </button>
          </div>

        </div>

      </div>
    </div>
  );
}
```

---

## 🎨 3. Key UX/UI Enhancements

| Component / Trigger | Visual Change | Loading State Behavior | Hover Popover Text |
| :--- | :--- | :--- | :--- |
| **`ฟังเสียง` (Play)** | Unified into left button group | Shows `<Loader2 animate-spin>` while fetching audio stream | `"ฟังเสียงอ่านอายะฮ์นี้"` / `"กดเพื่อหยุดชั่วคราว"` |
| **`เล่นต่อเนื่อง` (AutoPlay Toggle)** | Compact switch without long inline text | Shows inline spinner when pre-fetching next Ayah | `"เล่นอายะฮ์ถัดไปให้อัตโนมัติเมื่อเล่นจบ"` |
| **`ตั้งค่าเสียง` (Audio Settings)** | Selector pill consolidated into same row | Spinner replaces icon when changing Reciter/Locale | `"เลือกผู้สำรวมเสียงอ่าน ภาษาคำแปล และความเร็วในการเล่น"` |
| **`บันทึกลงโน๊ต` / `ถาม AI`** | Kept in single flex row with Play button | Normal interactive state | Tooltips detail personal notes / RAG prompt triggers |
