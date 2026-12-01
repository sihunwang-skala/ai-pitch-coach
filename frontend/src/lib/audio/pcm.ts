// src/lib/audio/pcm.ts — 소리 덩어리 바꾸기 (브라우저 소리 ↔ 서버가 주고받는 PCM16)
// 서버로 보내는 소리는 모두 16kHz 모노 PCM16 little-endian (엔진 받아쓰기 · 질의응답 음성 서버 둘 다)

export const SPEECH_RATE = 16000; // 서버로 보내는 소리의 샘플레이트

// 브라우저 소리(-1~1 실수, rate Hz)를 16kHz PCM16으로 바꿈. 사이 값은 앞뒤 두 샘플을 이어서 구함
// 엔진 화면 코드(ai/analysis-engine/web/js/gestures.js resamplePCM16)와 같은 방식 — 녹화 중 받아쓰기 조각에 씀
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

// 끊임없이 들어오는 마이크 소리를 낮은 샘플레이트로 줄임 (질의응답 마이크). 덩어리가 나뉘어 들어와도 이어서 계산하려고
// 남은 값을 기억함. 사이 값들을 평균 내서, 그냥 건너뛸 때 생기는 잡음(높은 소리가 낮은 소리로 접히는 것)을 줄임
export class Downsampler {
  private readonly step: number; // 입력 몇 개가 출력 하나가 되는지 (48,000 → 16,000이면 3)
  private position = 0;
  private sum = 0;
  private count = 0;

  constructor(inputRate: number, outputRate: number = SPEECH_RATE) {
    this.step = inputRate / outputRate;
  }

  push(input: Float32Array): Float32Array {
    if (this.step <= 1) return input; // 이미 같거나 더 낮으면 그대로 (마이크는 보통 44,100·48,000)
    const output = new Float32Array(Math.ceil(input.length / this.step) + 1);
    let written = 0;
    for (const sample of input) {
      this.sum += sample;
      this.count += 1;
      this.position += 1;
      if (this.position >= this.step) {
        output[written] = this.sum / this.count;
        written += 1;
        this.sum = 0;
        this.count = 0;
        this.position -= this.step;
      }
    }
    return output.subarray(0, written);
  }
}

// -1~1 실수 → PCM16 little-endian 바이트 (범위를 넘으면 끝 값으로 자름, resampleToPcm16과 같은 비율)
export function floatToPcm16(samples: Float32Array): Uint8Array<ArrayBuffer> {
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  samples.forEach((sample, index) => {
    const value = Math.max(-1, Math.min(1, sample));
    view.setInt16(index * 2, Math.round(value * (value < 0 ? 32768 : 32767)), true);
  });
  return bytes;
}

// 바이트를 모아 size바이트씩 끊어 줌. 남은 것은 flush로 꺼냄 (답변을 끝낼 때 마지막 조각)
export class ByteChunker {
  private readonly size: number;
  private pending: Uint8Array<ArrayBuffer> = new Uint8Array(0);

  constructor(size: number) {
    this.size = size;
  }

  push(bytes: Uint8Array): Uint8Array<ArrayBuffer>[] {
    const merged = new Uint8Array(this.pending.length + bytes.length);
    merged.set(this.pending);
    merged.set(bytes, this.pending.length);
    const chunks: Uint8Array<ArrayBuffer>[] = [];
    let offset = 0;
    while (merged.length - offset >= this.size) {
      chunks.push(merged.slice(offset, offset + this.size));
      offset += this.size;
    }
    this.pending = merged.slice(offset);
    return chunks;
  }

  // 남은 것을 돌려주고 비움. 남은 것이 없으면 null
  flush(): Uint8Array<ArrayBuffer> | null {
    if (this.pending.length === 0) return null;
    const rest = this.pending;
    this.pending = new Uint8Array(0);
    return rest;
  }

  clear(): void {
    this.pending = new Uint8Array(0);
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
