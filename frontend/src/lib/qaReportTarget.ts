export interface QaReportTarget {
  talkId: string;
  practice: number;
}

// 어떤 연습도 지정하지 않았으면 최신 리포트, 주소에 일부만 있거나 잘못됐으면 null.
export function parseQaReportTarget(search: string): QaReportTarget | undefined | null {
  const params = new URLSearchParams(search);
  if (!params.has('talkId') && !params.has('practice')) return undefined;
  const talkIds = params.getAll('talkId');
  const practices = params.getAll('practice');
  if (talkIds.length !== 1 || practices.length !== 1) return null;
  const talkId = talkIds[0];
  const practice = Number(practices[0]);
  if (
    !/^[A-Za-z0-9_-]{1,64}$/.test(talkId) ||
    !/^[1-9]\d*$/.test(practices[0]) ||
    practice > 2147483647
  ) {
    return null;
  }
  return { talkId, practice };
}
