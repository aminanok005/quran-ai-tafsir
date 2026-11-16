#!/usr/bin/env python3
with open('apps/web/app/page.tsx', 'r', encoding='utf-8') as f:
    content = f.read()

# First replacement - find and replace the first playbackControls children
# The pattern is: {selected && playbackControls(\n  <>\n    <button ...\n  </>,\n)}
old1 = """{selected && playbackControls(
                  <>\n                    <button type=\"button\" data-reader-action=\"save\" onClick={() => { void saveNote(\`{surahName} {surah}:${ayah}\`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\\n\\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ')); }} className=\"reader-action-button reader-action-secondary\">
                      <Bookmark aria-hidden=\"true\" size={18} />
                      <span>บันทึกลงโน้ต</span>
                    </button>
                    <button type=\"button\" data-reader-action=\"ask\" onClick={() => { setCenterView('dialogue'); setMobileView('dialogue'); }} className=\"reader-action-button reader-action-secondary\">
                      <Sparkles aria-hidden=\"true\" size={18} />
                      <span>ถาม AI</span>
                    </button>
                  </>,\n                )}"""

new1 = """{selected && playbackControls(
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
                  />)}"""

# Second replacement
old2 = """{selected && playbackControls(
                      <>\n                        <button type=\"button\" data-reader-action=\"save\" onClick={() => { void saveNote(\`{surahName} {surah}:${ayah}\`, [selectedArabic, translationsByAyah[ayah] ?? ''].filter(Boolean).join('\\n\\n'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : 'บันทึกโน้ตไม่สำเร็จ')); }} className=\"reader-action-button reader-action-secondary\">
                          <Bookmark aria-hidden=\"true\" size={18} />
                          <span>บันทึกลงโน้ต</span>
                        </button>
                        <button type=\"button\" data-reader-action=\"ask\" onClick={openAiExplanation} className=\"reader-action-button reader-action-secondary\">
                          <Sparkles aria-hidden=\"true\" size={18} />
                          <span>ถาม AI</span>
                        </button>
                      </>,\n                    )}"""

new2 = """{selected && playbackControls(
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
                  /></>}"""

replacements = [(old1, new1), (old2, new2)]
success_count = 0

for i, (old, new) in enumerate(replacements, 1):
    if old in content:
        content = content.replace(old, new)
        print(f"Replacement {i} successful")
        success_count += 1
    else:
        print(f"Replacement {i} NOT found")
        # Debug: show context
        idx = content.find('playbackControls(')
        if idx >= 0:
            print(f"  playbackControls found at {idx}")
            print(f"  Context: {repr(content[idx:idx+200])}")

with open('apps/web/app/page.tsx', 'w', encoding='utf-8') as f:
    f.write(content)

print(f"\\nTotal successful: {success_count}/2")