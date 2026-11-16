import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

fetch_start = content.find("const fetchQuotaSummary = useCallback(async () => {")
fetch_end = content.find("  }, []);", fetch_start) + len("  }, []);")

fetch_block = content[fetch_start:fetch_end]
content = content[:fetch_start] + content[fetch_end:]

download_start = content.find("const handleDownloadTranslationAudio = useCallback(async () => {")
content = content[:download_start] + fetch_block + "\n\n  " + content[download_start:]

with open("apps/web/app/page.tsx", "w") as f:
    f.write(content)
