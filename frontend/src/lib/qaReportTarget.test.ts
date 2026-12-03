import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { getQaReport, getQaReportHistory, getSavedQaReport } from '@/api/qa';
import { queryKeys } from '@/api/queryKeys';
import { paths } from '@/paths';
import { parseQaReportTarget } from './qaReportTarget';

vi.mock('@/api/client', () => ({ api: vi.fn() }));

describe('종료한 연습 리포트', () => {
  beforeEach(() => vi.clearAllMocks());

  it('두 값이 없으면 최신을 보고, 불완전하거나 모호한 주소는 거부한다', () => {
    expect(parseQaReportTarget('')).toBeUndefined();
    expect(parseQaReportTarget('?report=12')).toBeUndefined();
    for (const search of [
      '?talkId=abc',
      '?practice=1',
      '?talkId=&practice=1',
      '?talkId=abc&practice=0',
      '?talkId=abc&practice=2.1',
      '?talkId=abc&practice=2147483648',
      '?talkId=abc&practice=1&practice=2',
    ]) {
      expect(parseQaReportTarget(search)).toBeNull();
    }
  });

  it('지정 조회는 발표와 연습 번호가 있는 API로만 보내고, 주소 없이 연 탭은 최신 API를 쓴다', async () => {
    const target = parseQaReportTarget('?talkId=attempt-25&practice=2');
    expect(target).toEqual({ talkId: 'attempt-25', practice: 2 });
    await getQaReport(21, target!);
    await getQaReport(21);
    expect(api).toHaveBeenNthCalledWith(
      1,
      '/api/proposals/21/qa/report/talks/attempt-25/practices/2',
    );
    expect(api).toHaveBeenNthCalledWith(2, '/api/proposals/21/qa/report');
  });

  it('직전 READY가 캐시에 있어도 다른 발표·연습·제안의 조회는 비어 있다', () => {
    const cache = new QueryClient();
    cache.setQueryData(queryKeys.qaReport(21), { status: 'READY' });
    cache.setQueryData(queryKeys.qaPracticeReport(21, 'abc', 1), { status: 'READY' });
    expect(cache.getQueryData(queryKeys.qaPracticeReport(21, 'abc', 2))).toBeUndefined();
    expect(cache.getQueryData(queryKeys.qaPracticeReport(21, 'def', 1))).toBeUndefined();
    expect(cache.getQueryData(queryKeys.qaPracticeReport(22, 'abc', 1))).toBeUndefined();
  });

  it('날짜 목록과 저장 리포트의 주소·캐시는 종료 접수 리포트와 구분한다', async () => {
    const exact = { talkId: 'attempt-25', practice: 2 };
    expect(paths.qaReport(21, exact)).toBe('/proposals/21/qa-report?talkId=attempt-25&practice=2');
    expect(paths.qaSavedReport(21, 2)).toBe('/proposals/21/qa-report?report=2');

    await getQaReportHistory(21);
    await getSavedQaReport(21, 2);
    expect(api).toHaveBeenNthCalledWith(1, '/api/proposals/21/qa/report/history');
    expect(api).toHaveBeenNthCalledWith(2, '/api/proposals/21/qa/report/saved/2');

    const cache = new QueryClient();
    cache.setQueryData(queryKeys.qaSavedReport(21, 2), { status: 'READY' });
    expect(cache.getQueryData(queryKeys.qaPracticeReport(21, exact.talkId, 2))).toBeUndefined();
  });
});
