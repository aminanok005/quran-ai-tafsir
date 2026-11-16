import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

# Fix multiline string break from the previous replace
new_content = content.replace("const lines = chunk.split('\n');", "const lines = chunk.split('\\n');")

with open("apps/web/app/page.tsx", "w") as f:
    f.write(new_content)
