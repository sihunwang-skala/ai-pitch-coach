// src/lib/qaAudio.ts — 질의응답 연습의 소리 장치: 마이크 소리 보내기 · AI 목소리 틀기 (숫자 변환은 lib/qaPcm.ts)
// 소리 장치(AudioContext)는 하나를 같이 씀. 브라우저는 사용자가 누른 순간에만 소리를 켜 주기도 해서,
// '연습 시작하기'를 누를 때 prepareQaAudio로 먼저 켜 두고 3초 뒤 연결할 때 그대로 씀
import {
  ByteChunker,
  Downsampler,
  floatToPcm16,
  MIC_CHUNK_BYTES,
  MIC_RATE,
  Pcm16Decoder,
  VOICE_RATE,
} from './qaPcm';

let sharedContext: AudioContext | null = null;

// 소리 장치를 만들고 켬. 이미 있으면 그것을 돌려줌. 켜지지 않아도 던지지 않음 (켜졌는지는 state로 확인)
export async function prepareQaAudio(): Promise<AudioContext> {
  if (sharedContext === null || sharedContext.state === 'closed') {
    sharedContext = new AudioContext();
  }
  const context = sharedContext;
  if (context.state === 'suspended') {
    try {
      await context.resume();
    } catch {
      // 못 켰으면 state가 running이 아님 → 부르는 쪽이 안내함
    }
  }
  return context;
}

// 소리 장치를 닫음 (연습을 끝내거나 화면을 떠날 때)
export function releaseQaAudio() {
  const context = sharedContext;
  sharedContext = null;
  if (context !== null && context.state !== 'closed') void context.close();
}

// 마이크 소리를 그대로 화면 쪽으로 넘기기만 하는 작은 처리기. 줄이고 끊는 일은 화면 쪽(qaPcm)에서 함
// 파일을 따로 두면 빌드 설정이 필요해서 글로 적어 두고 주소(Blob)로 만들어 올림
const MIC_WORKLET_NAME = 'qa-mic-tap';
const MIC_WORKLET_CODE = `
class QaMicTap extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel && channel.length > 0) this.port.postMessage(channel.slice());
    return true;
  }
}
registerProcessor('${MIC_WORKLET_NAME}', QaMicTap);
`;

export interface QaMic {
  setSending: (sending: boolean) => void; // 켜면 그때부터의 소리만 보냄 (꺼져 있던 동안의 소리는 버림)
  flush: () => void; // 아직 100ms가 안 돼 남아 있던 마지막 조각을 보냄 (답변을 끝낼 때)
  close: () => void;
}

// 마이크를 열고, 보내기가 켜져 있는 동안 16kHz PCM16을 100ms씩 onChunk로 넘김
// 마이크를 못 열면 getUserMedia가 던진 오류가 그대로 나감
export async function openQaMic(
  context: AudioContext,
  onChunk: (chunk: Uint8Array<ArrayBuffer>) => void,
): Promise<QaMic> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  let node: AudioWorkletNode;
  let source: MediaStreamAudioSourceNode;
  try {
    const url = URL.createObjectURL(new Blob([MIC_WORKLET_CODE], { type: 'text/javascript' }));
    try {
      await context.audioWorklet.addModule(url);
    } finally {
      URL.revokeObjectURL(url);
    }
    source = context.createMediaStreamSource(stream);
    node = new AudioWorkletNode(context, MIC_WORKLET_NAME, {
      numberOfInputs: 1,
      numberOfOutputs: 0, // 스피커로 내보내지 않음 (내 목소리가 다시 들리지 않게)
      channelCount: 1,
    });
    source.connect(node);
  } catch (error) {
    stream.getTracks().forEach((track) => track.stop()); // 마이크 표시등이 켜진 채 남지 않게
    throw error;
  }

  const downsampler = new Downsampler(context.sampleRate, MIC_RATE);
  const chunker = new ByteChunker(MIC_CHUNK_BYTES);
  let sending = false;
  node.port.onmessage = (event: MessageEvent<Float32Array>) => {
    if (!sending) return;
    chunker.push(floatToPcm16(downsampler.push(event.data))).forEach(onChunk);
  };

  return {
    setSending: (next) => {
      if (next && !sending) chunker.clear(); // 지난 답변의 남은 조각이 섞이지 않게
      sending = next;
    },
    flush: () => {
      const rest = chunker.flush();
      if (rest !== null) onChunk(rest);
    },
    close: () => {
      sending = false;
      node.port.onmessage = null;
      source.disconnect();
      node.disconnect();
      stream.getTracks().forEach((track) => track.stop());
    },
  };
}

const PLAY_LEAD_SEC = 0.05; // 첫 조각을 조금 뒤에 틀어 조각 사이가 끊기지 않게

export interface QaVoicePlayer {
  enqueue: (chunk: ArrayBuffer) => void; // 받은 조각을 앞 조각 바로 뒤에 이어 틂
  whenIdle: () => Promise<void>; // 지금까지 받은 소리를 다 틀면 끝남
  stop: () => void; // 틀던 소리를 멈추고 기다리던 whenIdle도 끝냄
}

// AI 목소리(24kHz PCM16 조각)를 받은 순서대로 이어서 틂
export function createQaVoicePlayer(context: AudioContext): QaVoicePlayer {
  const decoder = new Pcm16Decoder();
  const playing = new Set<AudioBufferSourceNode>();
  const waiting = new Set<() => void>(); // whenIdle을 기다리는 쪽을 깨우는 함수들
  let nextTime = 0; // 다음 조각을 틀 시각 (context.currentTime 기준)

  return {
    enqueue: (chunk) => {
      const samples = decoder.push(chunk);
      if (samples.length === 0) return;
      const buffer = context.createBuffer(1, samples.length, VOICE_RATE);
      buffer.getChannelData(0).set(samples);
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      const startAt = Math.max(context.currentTime + PLAY_LEAD_SEC, nextTime);
      source.start(startAt);
      nextTime = startAt + buffer.duration;
      playing.add(source);
      source.onended = () => playing.delete(source);
    },
    whenIdle: () =>
      new Promise<void>((resolve) => {
        // 기다리는 동안 조각이 더 오면 그만큼 더 기다림
        const check = () => {
          const leftMs = (nextTime - context.currentTime) * 1000;
          if (leftMs <= 0) {
            waiting.delete(wake);
            resolve();
            return;
          }
          timer = setTimeout(check, leftMs);
        };
        let timer: ReturnType<typeof setTimeout> | null = null;
        const wake = () => {
          if (timer !== null) clearTimeout(timer);
          resolve();
        };
        waiting.add(wake);
        check();
      }),
    stop: () => {
      playing.forEach((source) => {
        source.onended = null;
        try {
          source.stop();
        } catch {
          // 아직 시작 전이거나 이미 끝난 조각
        }
      });
      playing.clear();
      decoder.reset();
      nextTime = 0;
      waiting.forEach((wake) => wake());
      waiting.clear();
    },
  };
}
