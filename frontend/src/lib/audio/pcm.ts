// src/lib/audio/pcm.ts — 소리 덩어리 바꾸기 (브라우저 소리 ↔ 서버가 주고받는 PCM16)
// 서버로 보내는 소리는 모두 16kHz 모노 PCM16 little-endian (엔진 받아쓰기 · 질의응답 음성 서버 둘 다)

export const SPEECH_RATE = 16000; // 서버로 보내는 소리의 샘플레이트

// 브라우저 소리(-1~1 실수, rate Hz)를 16kHz PCM16으로 바꿈. 사이 값은 앞뒤 두 샘플을 이어서 구함
// 엔진 화면 코드(ai/analysis-engine/web/js/gestures.js resamplePCM16)와 같은 방식
export function resampleToPcm16(samples: Float32Array, rate: number): ArrayBuffer {
  const length = Math.round((samples.length * SPEECH_RATE) / rate);
  const out = new ArrayBuffer(length * 2);
  const view = new DataView(out);
  const last = samples.length - 1;
  for (let i = 0; i < length; i += 1) {
    const at = (i * rate) / SPEECH_RATE;
    const left = Math.floor(at);
    const mix = at - left;
    const a = samples[left] ?? 0;
    const b = samples[Math.min(left + 1, last)] ?? 0;
    const value = Math.max(-1, Math.min(1, a * (1 - mix) + b * mix));
    view.setInt16(i * 2, Math.round(value * (value < 0 ? 32768 : 32767)), true);
  }
  return out;
}

// 끊임없이 들어오는 덩어리를 16kHz PCM16으로 바꿈 (질의응답 마이크). 덩어리마다 따로 바꾸면 반올림이 쌓여 소리가 밀려서,
// 다음 덩어리에서 이어 읽을 위치와 앞 덩어리의 마지막 샘플을 들고 있음
export class StreamResampler {
  private readonly step: number; // 출력 샘플 하나마다 입력에서 나아가는 샘플 수
  private position = 0; // 다음 출력 샘플의 입력 위치 (지금 덩어리 시작 기준, -1 이상)
  private previous = 0; // 앞 덩어리의 마지막 샘플 (위치 -1)

  constructor(rate: number) {
    this.step = rate / SPEECH_RATE;
  }

  push(samples: Float32Array): Int16Array {
    const last = samples.length - 1;
    const out: number[] = [];
    while (this.position <= last) {
      const left = Math.floor(this.position);
      const mix = this.position - left;
      const a = left < 0 ? this.previous : (samples[left] ?? 0);
      const b = samples[Math.min(left + 1, last)] ?? a;
      const value = Math.max(-1, Math.min(1, a * (1 - mix) + b * mix));
      out.push(Math.round(value * (value < 0 ? 32768 : 32767)));
      this.position += this.step;
    }
    this.position -= samples.length;
    this.previous = samples[last] ?? this.previous;
    return Int16Array.from(out);
  }
}

// 서버가 보낸 PCM16(little-endian)을 재생할 수 있는 -1~1 실수로 바꿈. 끝의 홀수 바이트는 무시 (부르는 쪽이 다음 덩어리에 붙임)
export function pcm16ToFloat32(bytes: Uint8Array): Float32Array {
  const count = Math.floor(bytes.length / 2);
  const view = new DataView(bytes.buffer, bytes.byteOffset, count * 2);
  const out = new Float32Array(count);
  for (let i = 0; i < count; i += 1) out[i] = view.getInt16(i * 2, true) / 32768;
  return out;
}
