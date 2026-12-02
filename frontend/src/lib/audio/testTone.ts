// src/lib/audio/testTone.ts — 스피커 확인용 짧은 '띵' 소리 (소리 파일 없이 만듦)
// 기본 출력 장치로 틂. 출력 장치 고르기(setSinkId)는 Chrome만 돼서 하지 않음

const TONE_HZ = 880; // 높은 라
const TONE_SEC = 0.5;
const TONE_VOLUME = 0.25;

// context에 0.5초 동안 소리를 내고, 다 끝나면 돌아옴. context는 부른 쪽이 닫음
// 사용자가 누른 안에서 만든(또는 resume한) context여야 소리가 남 (브라우저 자동 재생 막기)
export function playTestTone(context: BaseAudioContext): Promise<void> {
  const oscillator = context.createOscillator();
  const gain = context.createGain();
  oscillator.type = 'sine';
  oscillator.frequency.value = TONE_HZ;

  // 처음과 끝을 부드럽게 (딱 소리가 나지 않게): 0 → 크게 → 0
  const now = context.currentTime;
  gain.gain.setValueAtTime(0, now);
  gain.gain.linearRampToValueAtTime(TONE_VOLUME, now + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.001, now + TONE_SEC);

  oscillator.connect(gain).connect(context.destination);
  return new Promise((resolve) => {
    oscillator.onended = () => {
      oscillator.disconnect();
      gain.disconnect();
      resolve();
    };
    oscillator.start(now);
    oscillator.stop(now + TONE_SEC);
  });
}
