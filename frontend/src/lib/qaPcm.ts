// src/lib/qaPcm.ts — 질의응답 연습에서 소리를 주고받을 때 쓰는 숫자 변환 (브라우저 기능을 안 써서 따로 테스트함)
// 보내는 소리: 마이크(브라우저 샘플레이트, -1~1 실수) → 16,000Hz → PCM16 little-endian → 100ms(3,200바이트)씩
// 받는 소리:   PCM16 little-endian 24,000Hz 조각 → -1~1 실수 (조각이 홀수 바이트로 끊겨 올 수 있음)

export const MIC_RATE = 16000; // 음성 서버가 받는 마이크 소리
export const VOICE_RATE = 24000; // 음성 서버가 보내는 AI 목소리
export const MIC_CHUNK_BYTES = 3200; // 100ms. 서버는 한 번에 64,000바이트까지 받음

// 마이크 소리를 낮은 샘플레이트로 줄임. 덩어리가 나뉘어 들어와도 이어서 계산하려고 남은 값을 기억함
// 줄일 때 사이 값들을 평균 내서, 그냥 건너뛸 때 생기는 잡음(높은 소리가 낮은 소리로 접히는 것)을 줄임
export class Downsampler {
  private readonly step: number; // 입력 몇 개가 출력 하나가 되는지 (48,000 → 16,000이면 3)
  private position = 0;
  private sum = 0;
  private count = 0;

  constructor(inputRate: number, outputRate: number) {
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

// -1~1 실수 → PCM16 little-endian 바이트
export function floatToPcm16(samples: Float32Array): Uint8Array<ArrayBuffer> {
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  samples.forEach((sample, index) => {
    const clamped = Math.max(-1, Math.min(1, sample));
    view.setInt16(index * 2, Math.round(clamped * 32767), true);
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

  clear() {
    this.pending = new Uint8Array(0);
  }
}

// PCM16 little-endian 조각 → -1~1 실수. 조각이 샘플 중간(홀수 바이트)에서 끊기면 남은 한 바이트를 다음 조각 앞에 붙임
export class Pcm16Decoder {
  private carry: number | null = null;

  push(chunk: ArrayBuffer): Float32Array {
    let bytes = new Uint8Array(chunk);
    if (this.carry !== null) {
      const joined = new Uint8Array(bytes.length + 1);
      joined[0] = this.carry;
      joined.set(bytes, 1);
      bytes = joined;
      this.carry = null;
    }
    const sampleCount = Math.floor(bytes.length / 2);
    if (bytes.length % 2 === 1) this.carry = bytes[bytes.length - 1] ?? null;
    const view = new DataView(bytes.buffer, bytes.byteOffset, sampleCount * 2);
    const samples = new Float32Array(sampleCount);
    for (let index = 0; index < sampleCount; index += 1) {
      samples[index] = view.getInt16(index * 2, true) / 32768;
    }
    return samples;
  }

  reset() {
    this.carry = null;
  }
}
