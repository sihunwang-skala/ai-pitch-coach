import { describe, expect, it, vi } from 'vitest';
import { LiveCaptionSender, type LiveCaptionApi } from './liveCaptionSender';
import type { SpeechChunk } from './speechChunks';

function chunk(start: number): SpeechChunk {
  return { start, end: start + 20, pcm: new ArrayBuffer(8) };
}

// 보내기를 손으로 끝내는 가짜 서버: 보낸 차례와 끝 알림을 기록함
function fakeApi(options: { openFails?: boolean } = {}) {
  const calls: string[] = [];
  const replies: { resolve: () => void; reject: () => void }[] = [];
  const api: LiveCaptionApi = {
    open: () => (options.openFails ? Promise.reject(new Error('down')) : Promise.resolve('live-1')),
    send: (liveId, offset) => {
      calls.push(`send ${liveId} ${offset}`);
      return new Promise((resolve, reject) =>
        replies.push({ resolve, reject: () => reject(new Error('x')) }),
      );
    },
    end: (liveId, skipped) => {
      calls.push(`end ${liveId} skipped=${skipped}`);
      return Promise.resolve();
    },
  };
  // 지금 기다리는 보내기 하나에 답함
  async function reply(ok = true) {
    await vi.waitFor(() => expect(replies.length).toBeGreaterThan(0));
    const next = replies.shift();
    if (ok) next?.resolve();
    else next?.reject();
    await Promise.resolve();
  }
  return { api, calls, reply, pending: () => replies.length };
}

describe('LiveCaptionSender', () => {
  it('조각을 하나씩 차례로 보냄 — 앞 조각 응답을 받은 뒤 다음 조각', async () => {
    const server = fakeApi();
    const sender = new LiveCaptionSender(server.api);
    sender.add(chunk(0));
    sender.add(chunk(17.5));
    await vi.waitFor(() => expect(server.calls).toEqual(['send live-1 0']));
    expect(server.pending()).toBe(1);
    await server.reply();
    await vi.waitFor(() => expect(server.calls).toEqual(['send live-1 0', 'send live-1 17.5']));
  });

  it('보내기가 실패해도 다음 조각을 계속 보내고 실패 수를 셈', async () => {
    const server = fakeApi();
    const sender = new LiveCaptionSender(server.api);
    sender.add(chunk(0));
    sender.add(chunk(20));
    await server.reply(false);
    await server.reply(true);
    const summary = await sender.finish();
    expect(summary).toEqual({ live_id: 'live-1', failed: 1, skipped: 0 });
  });

  it('보낼 줄이 6개 넘게 밀리면 새 조각은 건너뛰고 건너뛴 수를 끝 알림에 넣음', async () => {
    const server = fakeApi();
    const sender = new LiveCaptionSender(server.api);
    sender.add(chunk(0));
    await vi.waitFor(() => expect(server.pending()).toBe(1)); // 1개 보내는 중
    for (let i = 1; i < 9; i += 1) sender.add(chunk(i * 20)); // 6개 대기 + 2개 건너뜀
    const finishing = sender.finish();
    for (let i = 0; i < 7; i += 1) await server.reply();
    expect(await finishing).toEqual({ live_id: 'live-1', failed: 0, skipped: 2 });
    expect(server.calls.filter((call) => call.startsWith('send'))).toHaveLength(7);
    expect(server.calls.at(-1)).toBe('end live-1 skipped=2');
  });

  it('끝 알림은 마지막 조각 응답을 받은 다음에만 감', async () => {
    const server = fakeApi();
    const sender = new LiveCaptionSender(server.api);
    sender.add(chunk(0));
    const finishing = sender.finish();
    await vi.waitFor(() => expect(server.pending()).toBe(1));
    expect(server.calls).toEqual(['send live-1 0']);
    await server.reply();
    await finishing;
    await vi.waitFor(() => expect(server.calls).toEqual(['send live-1 0', 'end live-1 skipped=0']));
  });

  it('기다리는 시간이 넘으면 지금 숫자로 먼저 돌려주고, 끝 알림은 남은 조각을 다 보낸 뒤에 감', async () => {
    const server = fakeApi();
    const sender = new LiveCaptionSender(server.api);
    sender.add(chunk(0));
    const summary = await sender.finish(10);
    expect(summary).toEqual({ live_id: 'live-1', failed: 0, skipped: 0 });
    expect(server.calls).toEqual(['send live-1 0']);
    await server.reply();
    await vi.waitFor(() => expect(server.calls.at(-1)).toBe('end live-1 skipped=0'));
  });

  it('세션을 못 열면 조각을 보내지 않고 끝도 알리지 않음 (live_id null → 엔진은 영상만으로)', async () => {
    const server = fakeApi({ openFails: true });
    const sender = new LiveCaptionSender(server.api);
    sender.add(chunk(0));
    expect(await sender.finish()).toEqual({ live_id: null, failed: 0, skipped: 0 });
    expect(server.calls).toEqual([]);
  });

  it('조각이 하나도 없어도 세션이 열리면 끝을 알림', async () => {
    const server = fakeApi();
    const sender = new LiveCaptionSender(server.api);
    expect(await sender.finish()).toEqual({ live_id: 'live-1', failed: 0, skipped: 0 });
    await vi.waitFor(() => expect(server.calls).toEqual(['end live-1 skipped=0']));
  });
});
