import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

new_content = re.sub(r"const lines = chunk\.split\('[\r\n]+'\);", r"const lines = chunk.split('\\n');", content)

with open("apps/web/app/page.tsx", "w") as f:
    f.write(new_content)

print("Done")
