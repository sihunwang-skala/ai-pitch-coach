// pages/Script/pendingSaves.ts — 보낸 스크립트 저장들 (AI 코치가 [스크립트에 넣기] 전에 다 끝나기를 기다림)
// 마지막 저장 하나만 기억하면, 3장 저장이 가는 중에 4장도 저장했을 때 4장 것만 기다려서
// 3장 넣기가 아직 가는 3장 저장과 서로 덮어쓸 수 있음 → 가는 중인 저장을 모두 기억함 (#195 은주 님)
// 실패한 저장은 그 장에 머무는 동안 남겨 둬서 넣기를 막음 (쓰던 글이 저장 안 된 채라 다음 저장이 넣은 글을 덮음)
// 장을 떠나면 쓰던 글은 버려지니 치움 (#195 승민 님 1)

interface SaveEntry {
  promise: Promise<unknown>;
  failed: boolean;
  left: boolean; // 저장을 보낸 뒤 다른 장으로 갔는지
}

export class PendingSaves {
  private readonly entries = new Set<SaveEntry>();

  // 저장을 보낼 때. 성공하면 바로 빠짐, 실패하면 그 장을 떠났을 때만 빠짐
  // 앞서 실패한 저장은 치움 — 실패는 지금 장에 머문 것만 남아 있고, 새 저장이 그 글을 다시 보냄
  add(promise: Promise<unknown>): void {
    for (const entry of this.entries) if (entry.failed) this.entries.delete(entry);
    const entry: SaveEntry = { promise, failed: false, left: false };
    this.entries.add(entry);
    promise.then(
      () => this.entries.delete(entry),
      () => {
        entry.failed = true;
        if (entry.left) this.entries.delete(entry);
      },
    );
  }

  // 다른 장으로 갈 때. 가는 중인 저장은 그대로 두고(끝나기를 기다려야 함), 이미 실패한 것만 치움
  leave(): void {
    for (const entry of this.entries) {
      if (entry.failed) this.entries.delete(entry);
      else entry.left = true;
    }
  }

  // 가는 중인 저장이 모두 끝나기를 기다림. 지금 장에 실패한 저장이 남았으면 false
  async settle(): Promise<boolean> {
    await Promise.allSettled([...this.entries].map((entry) => entry.promise));
    return ![...this.entries].some((entry) => entry.failed);
  }
}
