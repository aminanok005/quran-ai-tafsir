#!/usr/bin/env python3
with open('apps/web/app/page.tsx', 'r', encoding='utf-8') as f:
    content = f.read()

# First replacement: lines ~1376-1390 area
# Original: {selected && playbackControls(
#   <>\n    <button type=\"button\" data-reader-action=\"save\" ...\n  </>,\n)}
# New: {selected && playbackControls(
#   <AyahControlBar1Row ayahNumber={id} onPlayAudio={async ...} ... /> )}

old1 = '''{selected && playbackControls(
                  <>\n                    <button type=\"button\" data-reader-action=\"save\" onClick={() => { void saveNote(\`{surahName} {surah}:${ayah}\`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\\n\\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ')); }} className=\"reader-action-button reader-action-secondary\">
                      <Bookmark aria-hidden=\"true\" size={18} />
                      <span>บันทึกลงโน้ต</span>
                    </button>
                    <button type=\"button\" data-reader-action=\"ask\" onClick={() => { setCenterView('dialogue'); setMobileView('dialogue'); }} className=\"reader-action-button reader-action-secondary\">
                      <Sparkles aria-hidden=\"true\" size={18} />
                      <span>ถาม AI</span>
                    </button>
                  </>,\n                )}'''

new1 = '''{selected && playbackControls(
                  <AyahControlBar1Row
                    ayahNumber={id}
                    onPlayAudio={async () => {
                      const controller = playbackControllerRef.current;
                      if (controller) {
                        void controller.startSingle(playbackOptions());
                      }
                    }}
                    onSaveNote={async () => {
                      void saveNote(\`{surahName} {surah}:{ayah}\`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\\n\\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ'));
                    }}
                    onAskAI={() => {
                      setCenterView('dialogue');
                      setMobileView('dialogue');
                    }}
                    onToggleAutoPlay={({ enabled }: { enabled: boolean }) => {
                      changePlaybackMode(enabled ? 'auto' : 'single');
                    }}
                    onUpdateSettings={({ reciterName, translationLang, playbackSpeed }: Partial<AudioSettings>) => {
                      setPlaybackSpeed(playbackSpeed);
                    }}
                  />)}'''

# Second replacement: lines ~1507-1520 area
old2 = '''{selected && playbackControls(
                      <>\n                        <button type=\"button\" data-reader-action=\"save\" onClick={() => { void saveNote(\`{surahName} {surah}:${ayah}\`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\\n\\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ')); }} className=\"reader-action-button reader-action-secondary\">
                          <Bookmark aria-hidden=\"true\" size={18} />
                          <span>บันทึกลงโน้ต</span>
                        </button>
                        <button type=\"button\" data-reader-action=\"ask\" onClick={openAiExplanation} className=\"reader-action-button reader-action-secondary\">
                          <Sparkles aria-hidden=\"true\" size={18} />
                          <span>ถาม AI</span>
                        </button>
                      </>,\n                    )}'''

new2 = '''{selected && playbackControls(
                  <AyahControlBar1Row
                    ayahNumber={id}
                    onPlayAudio={async () => {
                      const controller = playbackControllerRef.current;
                      if (controller) {
                        void controller.startSingle(playbackOptions());
                      }
                    }}
                    onSaveNote={async () => {
                      void saveNote(\`{surahName} {surah}:{ayah}\`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\\n\\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ'));
                    }}
                    onAskAI={() => {
                      setCenterView('dialogue');
                      setMobileView('dialogue');
                    }}
                    onToggleAutoPlay={({ enabled }: { enabled: boolean }) => {
                      changePlaybackMode(enabled ? 'auto' : 'single');
                    }}
                    onUpdateSettings={({ reciterName, translationLang, playbackSpeed }: Partial<AudioSettings>) => {
                      setPlaybackSpeed(playbackSpeed);
                    }}
                  /></>}'''

if old1 in content:
    content = content.replace(old1, new1)
    print("First replacement successful")
else:
    print("First replacement NOT found")

if old2 in content:
    content = content.replace(old2, new2)
    print("Second replacement successful")
else:
    print("Second replacement NOT found")

with open('apps/web/app/page.tsx', 'w', encoding='utf-8') as f:
    f.write(content)

print("Done")