import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

# Fix missing onUpdateSettings in readerControlBarProps
# The original had onUpdateSettings, let's inject it back if missing.

replace_str = """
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
"""

content = content.replace("onAskAI: openAiExplanation,\n    surahNumber: surah,", replace_str)

with open("apps/web/app/page.tsx", "w") as f:
    f.write(content)
