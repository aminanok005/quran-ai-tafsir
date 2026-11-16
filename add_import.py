#!/usr/bin/env python3
with open('apps/web/app/page.tsx', 'r', encoding='utf-8') as f:
    content = f.read()

# Add the import for AyahControlBar1Row
old_import = "import { ReaderAudioControls } from '../src/components/workspace/ReaderAudioControls';"
new_import = """import { ReaderAudioControls } from '../src/components/workspace/ReaderAudioControls';
import AyahControlBar1Row from '../src/components/ayah-control-bar/AyahControlBar1Row';"""

if old_import in content:
    content = content.replace(old_import, new_import)
    print("Import added successfully")
else:
    print("Import not found")
    # Try to find the line
    for i, line in enumerate(content.split('\n')):
        if 'import { ReaderAudioControls' in line:
            print(f"Found at line {i+1}: {line}")
            break

with open('apps/web/app/page.tsx', 'w', encoding='utf-8') as f:
    f.write(content)

print("Done")