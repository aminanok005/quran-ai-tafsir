with open("services/api/services/translation_audio.py", "r") as f:
    lines = f.readlines()

with open("services/api/services/translation_audio.py", "w") as f:
    in_fallback = False
    for line in lines:
        if "# Fallback for local testing without Redis" in line:
            in_fallback = True
            f.write(line)
            continue
            
        if in_fallback:
            if "async with lock:" in line:
                f.write(line)
                continue
            
            # ถ้าเป็นบรรทัดว่าง ก็ปล่อยไว้
            if line.strip() == "":
                f.write(line)
                continue
                
            # ถ้าไม่ใช่บล็อก fallback แล้ว (หลุดออกจาก else) ให้หยุด
            if not line.startswith("                    "):
                in_fallback = False
                f.write(line)
                continue
                
            # เติม indent เข้าไป 4 spaces สำหรับบรรทัดภายใต้ async with lock:
            f.write("    " + line)
        else:
            f.write(line)
