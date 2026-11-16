import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

# We have duplicate declarations. We need to remove the first set of handleDownloadTranslationAudio and handleCancelTranslationGeneration.

# We'll use regex to remove the first occurrence of handleDownloadTranslationAudio up to handleCancelTranslationGeneration's end.
# The block from 1010 to just before 1153.

lines = content.split('\n')
# Keep everything before line 1010 (index 1009)
part1 = lines[:1009]
# Keep everything from line 1153 (index 1152) to the end
part2 = lines[1152:]

new_lines = part1 + part2
new_content = '\n'.join(new_lines)

# Then fix the readerControlBarProps object literal duplicates
new_content = re.sub(
    r"onAskAI: openAiExplanation,[\s\S]*?translationGenerationProgress,[\s\S]*?surahNumber: surah,",
    "onAskAI: openAiExplanation,\n    surahNumber: surah,",
    new_content
)

with open("apps/web/app/page.tsx", "w") as f:
    f.write(new_content)
print("Cleaned up duplicates")
