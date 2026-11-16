import re

with open('apps/web/app/page.tsx', 'r') as f:
    content = f.read()

start = content.find('  const openAiExplanation = () => {')
end = content.find('  const updateDialogueMessage =', start)

block = content[start:end]
content = content[:start] + content[end:]

props_start = content.find('  const readerStatus = playbackStatus')
content = content[:props_start] + block + content[props_start:]

with open('apps/web/app/page.tsx', 'w') as f:
    f.write(content)
