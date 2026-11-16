with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

# Fix the newline string splitting issue
new_content = content.replace("const lines = chunk.split('\n');", "const lines = chunk.split('\\n');")
new_content = new_content.replace("const lines = chunk.split('\n\n');", "const lines = chunk.split('\\n\\n');")

with open("apps/web/app/page.tsx", "w") as f:
    f.write(new_content)
