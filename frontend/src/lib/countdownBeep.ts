// lib/countdownBeep.ts — 녹화 시작 전 카운트다운에 맞춘 '띠 띠 띠' 소리 (12/4 인서 님)
// 숫자가 바뀔 때마다 짧게 한 번, 마지막 1초는 높고 조금 길게 → 0이 되면 녹화 시작
// 0에서는 울리지 않음 — 녹화 첫머리에 삐 소리가 들어가지 않게
// AudioContext는 '발표 시작하기'를 누를 때 만들어야 소리가 남 (브라우저 자동 재생 막기)
// '바로 시작'·'취소'를 누르면 울리던 소리를 그 자리에서 끔 — 녹화를 켜기 전에 불러야 녹화 첫머리에 소리가 들어가지 않음 (#420 지원 님)

export interface BeepTone {
  frequency: number; // Hz
  duration: number; // 초
}

const TICK: BeepTone = { frequency: 880, duration: 0.1 };
const LAST: BeepTone = { frequency: 1320, duration: 0.25 };

// 남은 초 → 울릴 소리. 1이면 마지막 소리, 2 이상이면 짧은 소리, 0 이하는 없음
export function beepFor(left: number): BeepTone | null {
  if (left <= 0) return null;
  return left === 1 ? LAST : TICK;
}

export interface CountdownBeeper {
  play: (tone: BeepTone) => void;
  silence: () => void; // 울리는 중인 소리를 바로 끔
  close: () => void;
}

const FADE_OUT_SEC = 0.005; // 끌 때 딸깍 소리가 나지 않을 만큼만 줄이고 멈춤

// 버튼을 누른 순간 부름. 소리를 못 내는 브라우저면 null (소리 없이 숫자만)
export function createCountdownBeeper(): CountdownBeeper | null {
  if (typeof AudioContext === 'undefined') return null;
  const context = new AudioContext();
  // 울리는 중인 소리 (끝나면 빠짐)
  const playing = new Set<{ oscillator: OscillatorNode; gain: GainNode }>();
  return {
    play(tone) {
      if (context.state === 'suspended') void context.resume();
      const start = context.currentTime;
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = 'sine';
      oscillator.frequency.value = tone.frequency;
      // 딸깍 소리가 나지 않게 짧게 켜고 끔
      gain.gain.setValueAtTime(0, start);
      gain.gain.linearRampToValueAtTime(0.2, start + 0.01);
      gain.gain.setValueAtTime(0.2, start + tone.duration - 0.03);
      gain.gain.linearRampToValueAtTime(0, start + tone.duration);
      oscillator.connect(gain).connect(context.destination);
      const voice = { oscillator, gain };
      playing.add(voice);
      oscillator.onended = () => playing.delete(voice);
      oscillator.start(start);
      oscillator.stop(start + tone.duration);
    },
    silence() {
      const now = context.currentTime;
      for (const voice of playing) {
        // 잡아 둔 켜고 끔을 지우고, 지금 크기에서 아주 짧게 줄여 멈춤
        voice.gain.gain.cancelScheduledValues(now);
        voice.gain.gain.setValueAtTime(voice.gain.gain.value, now);
        voice.gain.gain.linearRampToValueAtTime(0, now + FADE_OUT_SEC);
        voice.oscillator.stop(now + FADE_OUT_SEC);
      }
      playing.clear();
    },
    close() {
      playing.clear();
      void context.close();
    },
  };
}
