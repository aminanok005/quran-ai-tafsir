import re

with open("apps/web/app/page.tsx", "r") as f:
    content = f.read()

# โค้ดสำหรับ handleDownloadTranslationAudio
sse_function = """
  const handleDownloadTranslationAudio = useCallback(async () => {
    if (!surah) return;
    
    setTranslationGenerationProgress({
      progress: 0,
      message: 'กำลังเริ่มต้นเตรียมเสียง...',
      generated: 0,
      total: 0,
      phase: 'checking_cache'
    });
    setTranslationAudioState('loading');
    
    try {
      const response = await fetch(`/api/v1/quran/translation-audio/${surah}/generate-missing?edition=${playbackLanguage === 'th' ? 'th.thai' : 'en.asad'}`, {
        method: 'POST',
        headers: {
          'Accept': 'text/event-stream',
        }
      });
      
      if (!response.ok) {
        throw new Error(await response.text() || 'Failed to start generation');
      }
      
      if (!response.body) {
        throw new Error('ReadableStream not supported in this browser');
      }
      
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      
      let isDone = false;
      while (!isDone) {
        const { value, done } = await reader.read();
        if (done) {
          isDone = true;
          break;
        }
        
        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split('\n');
        
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6));
              
              setTranslationGenerationProgress(prev => ({
                ...prev,
                ...data,
                phase: data.status === 'completed' ? 'complete' : data.status === 'error' ? 'error' : (data.phase || 'generating')
              }));
              
              if (data.status === 'completed') {
                setTranslationAudioState('ready');
                fetchQuotaSummary();
              } else if (data.status === 'error') {
                setTranslationAudioState('error');
              }
              
            } catch (e) {
              console.error("Failed to parse SSE data chunk", e);
            }
          }
        }
      }
    } catch (e) {
      console.error("Translation generation failed:", e);
      setTranslationGenerationProgress(prev => ({
        ...prev!,
        error: e instanceof Error ? e.message : 'เกิดข้อผิดพลาดในการสร้างเสียงแปล',
        phase: 'error'
      }));
      setTranslationAudioState('error');
    }
  }, [surah, playbackLanguage, fetchQuotaSummary]);

  const handleCancelTranslationGeneration = useCallback(() => {
    // Note: Since SSE streams don't have a standardized abort mechanism built-in on the server side
    // we just reset the UI state. Real implementation might need an AbortController.
    setTranslationGenerationProgress(prev => ({
      ...prev!,
      phase: 'cancelled',
      message: 'ยกเลิกแล้ว'
    }));
    setTranslationAudioState('error'); // fallback to error/missing state
  }, []);
"""

# ค้นหาตำแหน่งเพื่อแทรกฟังก์ชันก่อน const fetchQuotaSummary
idx = content.find("const fetchQuotaSummary = useCallback(async () => {")

if idx != -1:
    new_content = content[:idx] + sse_function + content[idx:]
    
    # อัปเดต readerControlBarProps เพื่อส่งฟังก์ชันให้ AyahControlBar1Row
    new_content = new_content.replace(
        "onAskAI: openAiExplanation,",
        "onAskAI: openAiExplanation,\n    onDownloadTranslationAudio: handleDownloadTranslationAudio,\n    onCancelTranslationGeneration: handleCancelTranslationGeneration,\n    translationGenerationProgress,"
    )
    
    with open("apps/web/app/page.tsx", "w") as f:
        f.write(new_content)
    print("Successfully patched page.tsx with SSE download handler")
else:
    print("Could not find fetchQuotaSummary to inject code")
