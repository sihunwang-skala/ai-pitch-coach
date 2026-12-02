import { describe, expect, it } from 'vitest';
import { PendingSaves } from './pendingSaves';

// 밖에서 끝낼 수 있는 저장
function deferred() {
  let resolve!: () => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<void>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

// settle()이 아직 끝나지 않았는지 보려고, 마이크로태스크를 몇 번 돌림
async function flush() {
  for (let i = 0; i < 5; i += 1) await Promise.resolve();
}

describe('PendingSaves', () => {
  it('저장이 없으면 바로 true', async () => {
    expect(await new PendingSaves().settle()).toBe(true);
  });

  it('두 저장이 겹치면 늦게 끝나는 앞 저장까지 기다림 (#195 은주 님)', async () => {
    const saves = new PendingSaves();
    const slide3 = deferred();
    const slide4 = deferred();
    saves.add(slide3.promise);
    saves.leave(); // 3장 → 4장
    saves.add(slide4.promise);

    let done = false;
    const settled = saves.settle().then((ok) => {
      done = true;
      return ok;
    });
    slide4.resolve();
    await flush();
    expect(done).toBe(false); // 3장 저장이 아직 가는 중

    slide3.resolve();
    expect(await settled).toBe(true);
  });

  it('그 장에 머문 채 실패하면 false', async () => {
    const saves = new PendingSaves();
    const save = deferred();
    saves.add(save.promise);
    save.reject(new Error('저장 실패'));
    expect(await saves.settle()).toBe(false);
  });

  it('실패한 뒤 장을 떠나면 더 막지 않음', async () => {
    const saves = new PendingSaves();
    const save = deferred();
    saves.add(save.promise);
    save.reject(new Error('저장 실패'));
    await flush();
    saves.leave();
    expect(await saves.settle()).toBe(true);
  });

  it('장을 떠난 뒤 실패해도 막지 않음', async () => {
    const saves = new PendingSaves();
    const save = deferred();
    saves.add(save.promise);
    saves.leave();
    save.reject(new Error('저장 실패'));
    expect(await saves.settle()).toBe(true);
  });

  it('같은 장에서 실패한 뒤 다시 저장해 성공하면 막지 않음', async () => {
    const saves = new PendingSaves();
    const first = deferred();
    saves.add(first.promise);
    first.reject(new Error('저장 실패'));
    await flush();
    const second = deferred();
    saves.add(second.promise);
    second.resolve();
    expect(await saves.settle()).toBe(true);
  });
});
