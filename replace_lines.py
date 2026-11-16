#!/usr/bin/env python3
with open('apps/web/app/page.tsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Replace lines 1376-1390 (1-indexed) = indices 1375-1389 (0-indexed)
# Old lines 1376-1390 (15 lines):
#   {selected && playbackControls(
#     <>\n                    <button type=\"button\" data-reader-action=\"save\" onClick...
#   )}

# New lines (11 lines):
new_block = [
    '                {selected && (\n',
    '                  <AyahControlBar1Row\n',
    '                    ayahNumber={id}\n',
    '                    onPlayAudio={async () => {\n',
    '                      const controller = playbackControllerRef.current;\n',
    '                      if (controller) {\n',
    '                        void controller.startSingle(playbackOptions());\n',
    '                      }\n',
    '                    }\n',
    '                    }\n',
    '                    onSaveNote={async () => {\n',
    '                      void saveNote(`{surahName} {surah}:{ayah}`, [selectedArabic, translationsByAyah[ayah] ?? \'\'].filter(Boolean).join(\'\\n\'), studyContext).catch((failure: unknown) => setError(failure instanceof Error ? failure.message : \'บันทึกโน้ตไม่สำเร็จ\'));\n',
    '                    }\n',
    '                    onAskAI={() => {\n',
    '                      setCenterView(\'dialogue\');\n',
    '                      setMobileView(\'dialogue\');\n',
    '                    }\n',
    '                    onToggleAutoPlay={({ enabled }: { enabled: boolean }) => {\n',
    '                      changePlaybackMode(enabled ? \'auto\' : \'single\');\n',
    '                    }\n',
    '                    onUpdateSettings={({ reciterName, translationLang, playbackSpeed }: Partial<AudioSettings>) => {\n',
    '                      setPlaybackSpeed(playbackSpeed);\n',
    '                    }\n',
    '                  />\n',
    '                )\n',
]

# Check file length
print(f"File has {len(lines)} lines")

# Replace lines 1376-1390 (1-indexed) = indices 1375-1389 (0-indexed) = 15 lines
if len(lines) > 1389:
    # Replace 15 lines starting at index 1375 with 11 new lines
    lines[1375:1390] = new_block
    print(f"Replaced lines 1376-1390 with {len(new_block)} lines")
    print(f"New line 1376: {lines[1375].rstrip()}")
    print(f"New line 1377: {lines[1376].rstrip()}")
else:
    print("File too short, cannot replace")

# Write back
with open('apps/web/app/page.tsx', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Done with first replacement")