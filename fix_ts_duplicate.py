import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

split_str = "ent';\n\nimport { Suspense"
if split_str in content:
    parts = content.split(split_str)
    new_content = "use client';\n\nimport { Suspense" + parts[1]
    with open("apps/web/app/page.tsx", "w") as f:
        f.write(new_content)
    print("Fixed massive file duplication")
else:
    print("Could not find the duplicate marker")
