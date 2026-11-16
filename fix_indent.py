with open("services/api/services/translation_audio.py", "r") as f:
    lines = f.readlines()

with open("services/api/services/translation_audio.py", "w") as f:
    in_fallback = False
    for i, line in enumerate(lines):
        if "# Fallback for local testing without Redis" in line:
            in_fallback = True
            f.write(line)
            continue
            
        if in_fallback and i >= 990:
            # เราจะเพิ่ม 4 spaces ให้กับโค้ดทั้งหมดที่ตามมาจนกว่าจะถึง end of else block
            if line.startswith("                    ") and not line.startswith("                        ") and "async with lock" not in line:
                 # ร่นเข้าไปอีก 1 level (4 spaces)
                 f.write("    " + line)
            elif line.startswith("                        "):
                 f.write("    " + line)
            elif line.startswith("                            "):
                 f.write("    " + line)
            elif line.startswith("                                "):
                 f.write("    " + line)
            else:
                 f.write(line)
            
            # ถ้าจบ indent block แล้ว (กลับมาที่ระดับ class/method)
            if not line.startswith(" ") and line.strip() != "":
                in_fallback = False
        else:
            f.write(line)
