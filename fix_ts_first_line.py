with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

if content.startswith("use client';"):
    content = "'use client';" + content[len("use client';"):]
    with open("apps/web/app/page.tsx", "w") as f:
        f.write(content)
    print("Fixed first line")
