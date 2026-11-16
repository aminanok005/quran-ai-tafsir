import re

with open('apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx', 'r') as f:
    content = f.read()

old_flex_container = 'className="flex items-center justify-between gap-2 overflow-x-auto py-1 px-2 no-scrollbar"'
new_flex_container = 'className="flex items-center justify-between gap-2 flex-wrap py-1 px-2"'
content = content.replace(old_flex_container, new_flex_container)

progress_bar_jsx = """
      </div>
      {isTranslationMode && !isTranslationReady && !isTranslationError && translationGenerationProgress && (
        <div className="w-full px-3 pb-2 pt-1">
          <div className="flex justify-between items-center text-[10px] text-slate-500 mb-1.5 font-medium">
            <span>{translationGenerationProgress.message || 'กำลังเตรียมเสียงแปล...'}</span>
            {translationGenerationProgress.total > 0 && <span>{translationGenerationProgress.generated} / {translationGenerationProgress.total}</span>}
          </div>
          <div className="w-full bg-slate-200 rounded-full h-1.5 overflow-hidden">
            <div 
              className="bg-[#0E5E4F] h-1.5 rounded-full transition-all duration-300 relative overflow-hidden" 
              style={{ width: `${Math.max(2, translationGenerationProgress.progress || 0)}%` }}
            >
              <div className="absolute inset-0 bg-white/20 w-full h-full animate-pulse" />
            </div>
          </div>
        </div>
      )}
      {isSettingsOpen && ("""

content = content.replace('      </div>\n      {isSettingsOpen && (', progress_bar_jsx)

with open('apps/web/src/components/ayah-control-bar/AyahControlBar1Row.tsx', 'w') as f:
    f.write(content)

