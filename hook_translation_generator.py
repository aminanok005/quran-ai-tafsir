import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

# ค้นหา readerControlBarProps เพื่อเพิ่ม onDownloadTranslationAudio 
start_idx = content.find("const readerControlBarProps = {")

if start_idx != -1:
    print("Found readerControlBarProps")
else:
    print("Not found readerControlBarProps")
