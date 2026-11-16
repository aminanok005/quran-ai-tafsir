with open("apps/web/app/page.tsx", "r") as f:
    lines = f.readlines()

for i, line in enumerate(lines):
    if "handleDownloadTranslationAudio =" in line or "handleCancelTranslationGeneration =" in line or "fetchQuotaSummary =" in line:
        print(f"{i+1}: {line.strip()}")
