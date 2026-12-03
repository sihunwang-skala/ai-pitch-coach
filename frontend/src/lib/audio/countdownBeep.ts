// src/lib/audio/countdownBeep.ts — 질의응답 연습 시작 전 3초를 셀 때 초마다 '띵', 시작할 때 조금 높은 '띵' (소리 파일 없이 만듦)
// 리허설 녹화 카운트다운에는 쓰지 않음 (질의응답 화면에서만 부름)

const COUNT_HZ = 880; // 3·2·1: 높은 라 (스피커 확인 소리와 같은 높이)
const START_HZ = 1320; // 시작: 한 단계 높은 미 — 세는 소리와 구분되게
const COUNT_SEC = 0.15;
const START_SEC = 0.35;
const VOLUME = 0.2;

// 남은 초 → 낼 소리. 0이면 시작 소리
export function getBeep(left: number): { hz: number; sec: number } {
  return left <= 0 ? { hz: START_HZ, sec: START_SEC } : { hz: COUNT_HZ, sec: COUNT_SEC };
}

// context에 짧은 소리 하나를 냄. 끝나면 연결을 끊음 (context는 부른 쪽이 닫음)
export function playBeep(context: BaseAudioContext, left: number): void {
  const { hz, sec } = getBeep(left);
  const oscillator = context.createOscillator();
  const gain = context.createGain();
  oscillator.type = 'sine';
  oscillator.frequency.value = hz;

  // 처음과 끝을 부드럽게 (딱 소리가 나지 않게): 0 → 크게 → 0
  const now = context.currentTime;
  gain.gain.setValueAtTime(0, now);
  gain.gain.linearRampToValueAtTime(VOLUME, now + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.001, now + sec);

  oscillator.connect(gain).connect(context.destination);
  oscillator.onended = () => {
    oscillator.disconnect();
    gain.disconnect();
  };
  oscillator.start(now);
  oscillator.stop(now + sec);
}

// 카운트다운 한 번 동안 쓰는 소리 통. 소리를 못 내는 브라우저(AudioContext 없음·막힘)면 조용히 넘어감 — 화면은 그대로 돎
export class CountdownBeeper {
  private context: AudioContext | null = null;

  beep(left: number): void {
    try {
      if (this.context === null) {
        if (typeof AudioContext === 'undefined') return;
        // 연습 시작하기를 누른 직후라 만들 수 있음 (자동 재생 막기는 사용자가 누른 뒤에는 풀림)
        this.context = new AudioContext();
      }
      if (this.context.state === 'suspended') void this.context.resume().catch(() => undefined);
      playBeep(this.context, left);
    } catch {
      // 소리는 덤이라 실패해도 연습은 그대로
    }
  }

  // 시작 소리가 끝날 즈음 닫음 (바로 닫으면 마지막 소리가 끊김)
  close(): void {
    const context = this.context;
    this.context = null;
    if (context === null) return;
    window.setTimeout(() => void context.close().catch(() => undefined), (START_SEC + 0.1) * 1000);
  }
}
