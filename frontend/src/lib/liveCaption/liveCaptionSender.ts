// src/lib/liveCaption/liveCaptionSender.ts — 받아쓰기 조각을 하나씩 차례로 서버에 보냄
// 엔진 화면 코드(ai/analysis-engine/web/js/rehearse.js LiveCaptions)와 같은 규칙
//  - 한 번에 하나씩 보냄 (엔진이 조각을 차례로 이어 붙임)
//  - 보낼 줄이 6개 넘게 밀리면 새 조각은 건너뜀(skipped) — 받아쓰기가 녹화를 못 따라갈 때 줄이 끝없이 길어지지 않게
//  - 보내기가 실패해도 다음 조각은 계속 보냄(failed)
//  - 녹화 끝: 마지막 조각 응답을 받은 다음에 끝을 알림 (먼저 알리면 늦게 간 조각이 버려짐)
import type { SpeechChunk } from './speechChunks';

const MAX_PENDING = 6;
export const FINISH_WAIT_MS = 30000; // 녹화 끝에 남은 조각을 기다리는 최대 시간 (엔진 화면과 같음)

// 분석을 올릴 때 timeline.live_caption에 넣는 값 (엔진 화면과 같은 칸 이름)
export interface LiveCaptionSummary {
  live_id: string | null; // 세션을 못 열었으면 null → 엔진은 영상만으로 받아 적음
  failed: number;
  skipped: number;
}

export interface LiveCaptionApi {
  open: () => Promise<string>;
  send: (liveId: string, offset: number, pcm: ArrayBuffer) => Promise<void>;
  end: (liveId: string, skippedChunks: number) => Promise<void>;
}

export class LiveCaptionSender {
  private readonly api: LiveCaptionApi;
  private readonly opening: Promise<string | null>;
  private liveId: string | null = null;
  private queue: SpeechChunk[] = [];
  private busy = false;
  private failed = 0;
  private skipped = 0;
  private idleWaiters: (() => void)[] = [];

  // 만들자마자 세션을 열기 시작함. 열기가 실패하면 조각은 보내지 않음(녹화·분석은 그대로)
  constructor(api: LiveCaptionApi) {
    this.api = api;
    this.opening = api.open().then(
      (liveId) => {
        this.liveId = liveId;
        return liveId;
      },
      () => null,
    );
  }

  add(chunk: SpeechChunk): void {
    if (this.queue.length >= MAX_PENDING) {
      this.skipped += 1;
      return;
    }
    this.queue.push(chunk);
    void this.run();
  }

  private async run(): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    const liveId = await this.opening;
    while (this.queue.length > 0) {
      const chunk = this.queue.shift();
      if (chunk === undefined || liveId === null) continue; // 세션이 없으면 버림
      try {
        await this.api.send(liveId, chunk.start, chunk.pcm);
      } catch {
        this.failed += 1;
      }
    }
    this.busy = false;
    const waiters = this.idleWaiters;
    this.idleWaiters = [];
    waiters.forEach((resolve) => resolve());
  }

  // 보낼 조각이 없어질 때 풀림 (세션 열기도 기다림)
  private whenIdle(): Promise<void> {
    if (!this.busy && this.queue.length === 0) return this.opening.then(() => undefined);
    return new Promise((resolve) => this.idleWaiters.push(resolve));
  }

  // 녹화 끝: 남은 조각을 다 보낼 때까지(최대 waitMs) 기다린 뒤 지금까지의 숫자를 돌려줌
  // 끝 알림은 남은 조각을 정말 다 보낸 다음에 뒤에서 함 (기다리다 시간이 넘어도 나중에 알림, 결과는 기다리지 않음)
  async finish(waitMs: number = FINISH_WAIT_MS): Promise<LiveCaptionSummary> {
    const idle = this.whenIdle();
    void idle.then(() => {
      if (this.liveId !== null) this.api.end(this.liveId, this.skipped).catch(() => undefined);
    });
    let timer: ReturnType<typeof setTimeout> | undefined;
    await Promise.race([
      idle,
      new Promise<void>((resolve) => (timer = setTimeout(resolve, waitMs))),
    ]);
    clearTimeout(timer);
    return { live_id: this.liveId, failed: this.failed, skipped: this.skipped };
  }
}
