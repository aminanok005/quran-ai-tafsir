import re

with open('apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx', 'r') as f:
    content = f.read()

# Let's replace the flex container to remove the scrollbar and instead display a progress bar when generating.

search_block = """      <div className="flex items-center justify-between gap-2 overflow-x-auto py-1 px-2 no-scrollbar">"""

# We will replace it with a layout that handles overflowing buttons better (maybe flex-wrap or just hiding overflow without scroll) 
# AND add a progress bar at the bottom when generating translation.
