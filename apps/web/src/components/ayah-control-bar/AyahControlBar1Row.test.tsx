import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import AyahControlBar1Row, { type AudioSettings } from './AyahControlBar1Row';

function renderBar(overrides: Partial<React.ComponentProps<typeof AyahControlBar1Row>> = {}) {
  const props: React.ComponentProps<typeof AyahControlBar1Row> = {
    ayahNumber: 1,
    playbackState: 'idle',
    translationAudioState: 'idle',
    playbackMode: 'recitation',
    playbackLanguage: 'th',
    playbackSpeed: 1,
    audioUrl: 'https://audio.example/1.mp3',
    onPlayAudio: jest.fn().mockResolvedValue(undefined),
    onStop: jest.fn().mockResolvedValue(undefined),
    onToggleAutoPlay: jest.fn(),
    onSaveNote: jest.fn(),
    onAskAI: jest.fn(),
    onUpdateSettings: jest.fn(),
    ...overrides,
  };
  return render(<AyahControlBar1Row {...props} />);
}

function openSettings() {
  fireEvent.click(screen.getAllByRole('button', { name: 'ตั้งค่าเสียงอ่านและเสียงแปล' })[0]);
}

afterEach(() => {
  cleanup();
  jest.restoreAllMocks();
});

describe('AyahControlBar1Row', () => {
  it('generates unique auto-play and radio-group ids per instance', () => {
    render(<><AyahControlBar1Row
      ayahNumber={1}
      playbackState="idle"
      translationAudioState="idle"
      playbackMode="recitation"
      playbackLanguage="th"
      playbackSpeed={1}
      audioUrl="https://audio.example/1.mp3"
      onPlayAudio={jest.fn()}
      onStop={jest.fn()}
      onToggleAutoPlay={jest.fn()}
      onSaveNote={jest.fn()}
      onAskAI={jest.fn()}
      onUpdateSettings={jest.fn()}
    /><AyahControlBar1Row
      ayahNumber={2}
      playbackState="idle"
      translationAudioState="idle"
      playbackMode="recitation"
      playbackLanguage="th"
      playbackSpeed={1}
      audioUrl="https://audio.example/2.mp3"
      onPlayAudio={jest.fn()}
      onStop={jest.fn()}
      onToggleAutoPlay={jest.fn()}
      onSaveNote={jest.fn()}
      onAskAI={jest.fn()}
      onUpdateSettings={jest.fn()}
    /></>);

    const autoPlayInputs = screen.getAllByRole('switch', { name: 'เล่นต่อเนื่อง' });
    expect(autoPlayInputs).toHaveLength(2);
    expect(autoPlayInputs[0].id).not.toBe(autoPlayInputs[1].id);
    expect(autoPlayInputs[0].id).not.toBe('');

    openSettings();
    const groups = document.querySelectorAll('[role="radiogroup"]');
    expect(groups.length).toBeGreaterThan(0);
    const names = Array.from(groups).map((group) => (group.querySelector('input[type="radio"]') as HTMLInputElement | null)?.name);
    expect(names[0]).toBeDefined();
    expect(names[0]).not.toBe(names[1]);
  });

  it('does not show an auto-play buffering spinner without a real translation request', async () => {
    jest.useFakeTimers();
    try {
      renderBar({ playbackMode: 'recitation' });
      const toggle = screen.getByRole('switch', { name: 'เล่นต่อเนื่อง' });
      fireEvent.click(toggle);
      await act(async () => {
        jest.advanceTimersByTime(5000);
      });
      // No fake buffering window: the toggle reflects real playback state only.
      expect((toggle as HTMLInputElement).disabled).toBe(false);
      expect(document.querySelectorAll('.animate-spin')).toHaveLength(0);
    } finally {
      jest.useRealTimers();
    }
  });

  it('fetches the quota summary once per settings open', async () => {
    const onFetchQuotaSummary = jest.fn().mockResolvedValue(undefined);
    renderBar({ playbackMode: 'translation', onFetchQuotaSummary });
    openSettings();
    await act(async () => {});
    expect(onFetchQuotaSummary).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'ปิดการตั้งค่า' }));
    openSettings();
    await act(async () => {});
    expect(onFetchQuotaSummary).toHaveBeenCalledTimes(2);
  });

  it('keeps the settings dialog reachable while translation audio is being prepared', async () => {
    const onUpdateSettings = jest.fn();
    renderBar({
      playbackMode: 'recitation',
      onUpdateSettings: (settings: Partial<AudioSettings>) => {
        onUpdateSettings(settings);
      },
    });
    openSettings();
    const radiogroup = screen.getByRole('radiogroup', { name: 'รูปแบบการเล่นเสียง' });
    const thaiRadio = Array.from(radiogroup.querySelectorAll('input[type="radio"]'))
      .find((radio) => radio.closest('label')?.textContent?.includes('เสียงแปลไทย'));
    fireEvent.click(thaiRadio!.closest('label')!);
    expect(onUpdateSettings).toHaveBeenCalledWith({ translationLang: 'translation' });
  });
});