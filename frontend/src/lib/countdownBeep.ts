// lib/countdownBeep.ts — 녹화 시작 전 카운트다운에 맞춘 '띠 띠 띠' 소리 (12/4 인서 님)
// 숫자가 바뀔 때마다 짧게 한 번, 마지막 1초는 높고 조금 길게 → 0이 되면 녹화 시작
// 0에서는 울리지 않음 — 녹화 첫머리에 삐 소리가 들어가지 않게
// AudioContext는 '발표 시작하기'를 누를 때 만들어야 소리가 남 (브라우저 자동 재생 막기)
// '바로 시작'·'취소'를 누르면 울리던 소리를 그 자리에서 끔. 녹화는 소리가 다 멈춘 것을 확인한 뒤에 켬
//   (#420 지원 님: 끄는 5ms 동안 녹화가 먼저 켜져 안내음이 녹화 첫머리에 남았음)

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
  // 울리는 중인 소리를 바로 끔. 다 멈추고 스피커까지 나간 뒤에 풀리는 약속을 돌려줌 (울리는 소리가 없으면 바로)
  silence: () => Promise<void>;
  close: () => void;
}

const FADE_OUT_SEC = 0.005; // 끌 때 딸깍 소리가 나지 않을 만큼만 줄이고 멈춤
// 멈춤 알림(ended)이 오지 않을 때(멈춘 소리 장치 등) 이만큼 뒤에는 그냥 넘어감 — 녹화가 막히지 않게
export const SILENCE_TIMEOUT_MS = 300;

interface Voice {
  oscillator: OscillatorNode;
  gain: GainNode;
  ended: Promise<void>; // 소리가 실제로 멈추면 풀림
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// 버튼을 누른 순간 부름. 소리를 못 내는 브라우저면 null (소리 없이 숫자만)
export function createCountdownBeeper(): CountdownBeeper | null {
  if (typeof AudioContext === 'undefined') return null;
  const context = new AudioContext();
  // 울리는 중인 소리 (멈추면 빠짐)
  const playing = new Set<Voice>();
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
      const voice: Voice = {
        oscillator,
        gain,
        ended: new Promise((resolve) => {
          oscillator.onended = () => {
            playing.delete(voice);
            resolve();
          };
        }),
      };
      playing.add(voice);
      oscillator.start(start);
      oscillator.stop(start + tone.duration);
    },
    silence() {
      const voices = [...playing];
      if (voices.length === 0) return Promise.resolve();
      const now = context.currentTime;
      for (const voice of voices) {
        // 잡아 둔 켜고 끔을 지우고, 지금 크기에서 아주 짧게 줄여 멈춤
        voice.gain.gain.cancelScheduledValues(now);
        voice.gain.gain.setValueAtTime(voice.gain.gain.value, now);
        voice.gain.gain.linearRampToValueAtTime(0, now + FADE_OUT_SEC);
        voice.oscillator.stop(now + FADE_OUT_SEC);
      }
      // 모두 멈췄다는 알림을 받은 뒤, 이미 스피커 쪽으로 넘어간 소리가 다 나갈 만큼 더 기다림
      const outputSec = (context.outputLatency || 0) + (context.baseLatency || 0);
      const stopped = Promise.all(voices.map((voice) => voice.ended)).then(() =>
        wait(outputSec * 1000),
      );
      return Promise.race([stopped, wait(SILENCE_TIMEOUT_MS)]);
    },
    close() {
      playing.clear();
      void context.close();
    },
  };
}

// 울리던 소리를 끄고, 다 멈춘 뒤에 start를 부름. 기다리는 사이 무르면(isCancelled) 부르지 않음
// '바로 시작'이 녹화를 켜는 길 — 녹화가 켜지는 순간 안내음이 나지 않게 (#420 지원 님)
export async function startAfterSilence(
  beeper: CountdownBeeper | null,
  start: () => void,
  isCancelled: () => boolean,
): Promise<void> {
  await beeper?.silence();
  if (!isCancelled()) start();
}
