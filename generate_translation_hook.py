with open("apps/web/app/page.tsx", "r") as f:
    lines = f.readlines()

for i, line in enumerate(lines):
    if "export default function " in line or "function QuranReader(" in line:
        print(f"Line {i+1}: {line.strip()}")
