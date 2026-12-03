// 이 문장 다시 말하기 규칙 (W-F4, 작업 명세 C6·F5)
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import type { PracticeResult, PracticeView } from '@/types/api';
import { MOCK_REPORT } from '@/mocks/attempts';
import type { Plan, ReportWithScenes } from './sceneTypes';
import {
  MAX_RECORD_SEC,
  audioContentType,
  checkText,
  completedOf,
  isLocked,
  lockOf,
  lockText,
  currentLock,
  strongerLock,
  recordView,
  retryOf,
  latestDone,
  pauseText,
  pickRecorderMime,
  practiceLine,
  rateText,
  shouldAutoStop,
  submitPractice,
  type PracticeDeps,
} from './practiceRules';

function view(partial: Partial<PracticeView>): PracticeView {
  return {
    practiceId: 1,
    attemptId: 13,
    messageId: 'M1',
    tryNo: 1,
    completedCount: 0,
    line: '시범 운영의 답변 정답률 기준은 95% 이상입니다.',
    status: 'ANALYZING',
    failReason: null,
    createdAt: '2026-12-03T20:00:00',
    result: null,
    ...partial,
  };
}

const RESULT: PracticeResult = {
  saidText: '시범 운영의 답변 정답률 기준은 95% 이상입니다.',
  durationSec: 6,
  content: { ok: true, missing: [], changed: [] },
  lineCheck: { ok: true, missing: [], changed: [] },
  pauseComparison: { status: 'COMPARABLE', originalSec: 0.2, currentSec: 0.7, deltaSec: 0.5 },
  pauses: [{ afterText: '95% 이상입니다', sec: 0.7 }],
  rateSps: 5.24,
  gesture: 'NOT_MEASURED',
  original: { quote: '기준은 95%', t0: 161.2, t1: 166.9, rateSps: 6.1, pauses: [] },
};

function deps(overrides: Partial<PracticeDeps> = {}): PracticeDeps {
  return {
    create: vi.fn(async () => ({
      practiceId: 7,
      tryNo: 1,
      completedCount: 0,
      uploadUrl: 'https://s3/put',
      headers: { 'Content-Type': 'audio/webm' },
      expiresAt: '2026-12-03T20:10:00',
    })),
    renew: vi.fn(async () => ({
      uploadUrl: 'https://s3/put2',
      headers: { 'Content-Type': 'audio/webm' },
      expiresAt: '2026-12-03T20:20:00',
    })),
    put: vi.fn(async () => undefined),
    analyze: vi.fn(async () => view({ practiceId: 7 })),
    ...overrides,
  };
}

const AUDIO = new Blob(['x'], { type: 'audio/webm;codecs=opus' });
const INPUT = { messageId: 'M1', line: '95% 이상입니다', audio: AUDIO, practiceId: null };

describe('submitPractice — 만들기 → 올리기 → 분석 접수', () => {
  it('정상: 분석 중(202)이면 analyzing, 같은 연습 ID', async () => {
    const d = deps();
    const outcome = await submitPractice(d, INPUT);
    expect(outcome).toEqual({ kind: 'analyzing', practiceId: 7 });
    expect(d.create).toHaveBeenCalledWith({
      messageId: 'M1',
      line: '95% 이상입니다',
      contentType: 'audio/webm',
      sizeBytes: AUDIO.size,
    });
  });

  it('이미 끝났으면(200 DONE) done', async () => {
    const d = deps({ analyze: vi.fn(async () => view({ practiceId: 7, status: 'DONE' })) });
    expect(await submitPractice(d, INPUT)).toEqual({ kind: 'done', practiceId: 7 });
  });

  it('업로드 실패: uploadFailed — 분석을 부르지 않음(횟수 안 셈), 다시 시도는 같은 연습 ID로', async () => {
    const d = deps({
      put: vi.fn(async () => Promise.reject(new ApiError(0, 'S3_UPLOAD_FAILED', '못 올림'))),
    });
    const outcome = await submitPractice(d, INPUT);
    expect(outcome).toEqual({ kind: 'uploadFailed', practiceId: 7, message: '못 올림' });
    expect(d.analyze).not.toHaveBeenCalled();

    const retry = deps();
    await submitPractice(retry, { ...INPUT, practiceId: 7 });
    expect(retry.create).not.toHaveBeenCalled();
    expect(retry.renew).toHaveBeenCalledWith(7);
    expect(retry.put).toHaveBeenCalledTimes(1);
  });

  it('다시 시도 중 주소 다시 받기가 실패해도 같은 연습 ID로 남아 다음 클릭은 만들지 않고 renew (#364 지원 님)', async () => {
    const first = deps({
      renew: vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
    });
    const outcome = await submitPractice(first, { ...INPUT, practiceId: 10 });
    expect(outcome).toEqual({ kind: 'error', message: 'Failed to fetch', practiceId: 10 });
    expect(first.create).not.toHaveBeenCalled();

    const retry = retryOf(outcome);
    expect(retry).toEqual({ practiceId: 10, uploaded: false });
    const next = deps();
    await submitPractice(next, {
      ...INPUT,
      practiceId: retry!.practiceId,
      uploaded: retry!.uploaded,
    });
    expect(next.create).not.toHaveBeenCalled();
    expect(next.renew).toHaveBeenCalledWith(10);
    expect(next.put).toHaveBeenCalledTimes(1);
  });

  it('서명 만료(403)면 주소를 다시 받아 한 번 더 올림', async () => {
    const put = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(403, 'S3_UPLOAD_FAILED', '만료'))
      .mockResolvedValueOnce(undefined);
    const d = deps({ put });
    expect(await submitPractice(d, INPUT)).toEqual({ kind: 'analyzing', practiceId: 7 });
    expect(d.renew).toHaveBeenCalledWith(7);
    expect(put).toHaveBeenCalledTimes(2);
  });

  it('분석 실패(FAILED)면 failed — 횟수에 안 들어감', async () => {
    const d = deps({
      analyze: vi.fn(async () =>
        view({ practiceId: 7, status: 'FAILED', failReason: 'AUDIO_UNCLEAR' }),
      ),
    });
    expect(await submitPractice(d, INPUT)).toEqual({ kind: 'failed', practiceId: 7 });
  });

  it('엔진이 바쁘면(503) busy — 같은 녹음으로 다시 분석', async () => {
    const d = deps({ analyze: vi.fn(async () => Promise.reject(new ApiError(503, null, '바쁨'))) });
    expect(await submitPractice(d, INPUT)).toEqual({
      kind: 'busy',
      practiceId: 7,
      message: '바쁨',
    });
  });

  it('분석 접수의 429(ANALYSIS_QUEUE_FULL)·연결 끊김도 같은 연습 ID로 다시 — 새 연습을 만들지 않음 (#337 승민 님 3)', async () => {
    const queue = deps({
      analyze: vi.fn(async () =>
        Promise.reject(new ApiError(429, 'ANALYSIS_QUEUE_FULL', '다른 연습을 분석 중')),
      ),
    });
    expect(await submitPractice(queue, INPUT)).toEqual({
      kind: 'busy',
      practiceId: 7,
      message: '다른 연습을 분석 중',
    });
    const offline = deps({
      analyze: vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
    });
    expect(await submitPractice(offline, INPUT)).toMatchObject({ kind: 'busy', practiceId: 7 });
  });

  it('이미 올린 녹음을 다시 시도하면 분석 접수만 (만들기·주소·올리기 안 부름)', async () => {
    const d = deps();
    expect(await submitPractice(d, { ...INPUT, practiceId: 7, uploaded: true })).toEqual({
      kind: 'analyzing',
      practiceId: 7,
    });
    expect(d.create).not.toHaveBeenCalled();
    expect(d.renew).not.toHaveBeenCalled();
    expect(d.put).not.toHaveBeenCalled();
    expect(d.analyze).toHaveBeenCalledWith(7);
  });

  it('분석 접수에서 409 PRACTICE_LIMIT이면 바로 limit (#337 승민 님 4)', async () => {
    const d = deps({
      analyze: vi.fn(async () => Promise.reject(new ApiError(409, 'PRACTICE_LIMIT', '세 번까지'))),
    });
    expect(await submitPractice(d, INPUT)).toEqual({
      kind: 'limit',
      lock: 'done',
      message: '세 번까지',
    });
  });

  it('세 번 끝났으면(409 PRACTICE_LIMIT) limit', async () => {
    const d = deps({
      create: vi.fn(async () => Promise.reject(new ApiError(409, 'PRACTICE_LIMIT', '세 번까지'))),
    });
    expect(await submitPractice(d, INPUT)).toEqual({
      kind: 'limit',
      lock: 'done',
      message: '세 번까지',
    });
  });

  it('만들기 10번을 넘었으면(409 PRACTICE_TRY_LIMIT) limit — 다시 시도 없이 잠금 (#359)', async () => {
    const d = deps({
      create: vi.fn(async () =>
        Promise.reject(new ApiError(409, 'PRACTICE_TRY_LIMIT', '이 회차에서 더 연습할 수 없어요')),
      ),
    });
    expect(await submitPractice(d, INPUT)).toEqual({
      kind: 'limit',
      lock: 'tries',
      message: '이 회차에서 더 연습할 수 없어요',
    });
    expect(d.put).not.toHaveBeenCalled();
  });

  it('대사가 비었거나 300자를 넘으면 보내지 않음', async () => {
    const d = deps();
    expect((await submitPractice(d, { ...INPUT, line: '  ' })).kind).toBe('invalid');
    expect((await submitPractice(d, { ...INPUT, line: '가'.repeat(301) })).kind).toBe('invalid');
    expect(d.create).not.toHaveBeenCalled();
  });

  it('지원하지 않는 녹음 형식이면 보내지 않음', async () => {
    const d = deps();
    const outcome = await submitPractice(d, {
      ...INPUT,
      audio: new Blob(['x'], { type: 'video/webm' }),
    });
    expect(outcome.kind).toBe('invalid');
  });
});

describe('완료 n/3과 잠금', () => {
  it('완료 수는 서버 completedCount와 DONE 수 중 큰 것, 세 번이면 잠금', () => {
    const list = [
      view({ tryNo: 1, status: 'DONE', completedCount: 2 }),
      view({ tryNo: 2, status: 'FAILED', completedCount: 2 }),
      view({ tryNo: 3, status: 'DONE', completedCount: 2 }),
    ];
    expect(completedOf(list)).toBe(2);
    expect(isLocked(list)).toBe(false);
    const three = [...list, view({ tryNo: 4, status: 'DONE', completedCount: 3 })];
    expect(completedOf(three)).toBe(3);
    expect(isLocked(three)).toBe(true);
    expect(completedOf([])).toBe(0);
  });

  it('완료가 3번이 안 돼도 만든 번호가 10번이면 잠금 — 완료 3번을 먼저 봄 (#359)', () => {
    const nine = Array.from({ length: 9 }, (_, i) => view({ tryNo: i + 1, status: 'FAILED' }));
    expect(lockOf(nine)).toBeNull();
    const ten = [...nine, view({ tryNo: 10, status: 'UPLOADING' })];
    expect(lockOf(ten)).toBe('tries');
    expect(isLocked(ten)).toBe(true);
    const doneThree = [
      view({ tryNo: 8, status: 'DONE', completedCount: 3 }),
      view({ tryNo: 9, status: 'DONE', completedCount: 3 }),
      view({ tryNo: 10, status: 'DONE', completedCount: 3 }),
    ];
    expect(lockOf(doneThree)).toBe('done');
    expect(lockOf([])).toBeNull();
  });

  it('만들기 10번으로 잠겨도 녹음이 남은 다시 시도는 그 버튼만 — 완료 3번은 늘 잠금 (#364 지원 님)', () => {
    const retry = { practiceId: 10, uploaded: false };
    expect(recordView('tries', retry, true)).toBe('retryOnly');
    expect(recordView('tries', retry, false)).toBe('lock'); // 다시 녹음 등으로 녹음이 비면 잠금
    expect(recordView('tries', null, true)).toBe('lock');
    expect(recordView('done', retry, true)).toBe('lock');
    expect(recordView(null, null, false)).toBe('open');
    expect(recordView(null, retry, true)).toBe('open');
  });

  it('같은 연습 ID로 다시 보낼 수 있는 결과 — 주소 다시 받기 실패도 포함 (#364 지원 님)', () => {
    expect(retryOf({ kind: 'uploadFailed', practiceId: 10, message: '끊김' })).toEqual({
      practiceId: 10,
      uploaded: false,
    });
    expect(retryOf({ kind: 'busy', practiceId: 10, message: '바쁨' })).toEqual({
      practiceId: 10,
      uploaded: true,
    });
    expect(retryOf({ kind: 'error', practiceId: 10, message: '주소 실패' })).toEqual({
      practiceId: 10,
      uploaded: false,
    });
    expect(retryOf({ kind: 'error', practiceId: null, message: '만들기 실패' })).toBeNull();
    expect(retryOf({ kind: 'limit', lock: 'tries', message: '더 못 함' })).toBeNull();
    expect(retryOf(null)).toBeNull();
  });

  it('9번 목록 캐시 → 만들기 409 PRACTICE_TRY_LIMIT → 목록 다시 받기 실패여도 잠금, 전송 버튼 없음 (#364 지원 님 3)', async () => {
    const nine = Array.from({ length: 9 }, (_, i) => view({ tryNo: i + 1, status: 'FAILED' }));
    expect(currentLock(nine, null)).toBeNull();
    const d = deps({
      create: vi.fn(async () =>
        Promise.reject(new ApiError(409, 'PRACTICE_TRY_LIMIT', '이 회차에서 더 연습할 수 없어요')),
      ),
    });
    const outcome = await submitPractice(d, INPUT);
    expect(outcome.kind === 'limit' && outcome.lock).toBe('tries');
    const lock = currentLock(nine, outcome.kind === 'limit' ? outcome.lock : null); // 목록은 그대로 9번 (다시 받기 실패)
    expect(lock).toBe('tries');
    expect(recordView(lock, retryOf(outcome), true)).toBe('lock'); // 녹음·전송 칸 대신 잠금 문구
  });

  it('목록이든 한도 응답이든 완료 3번(done)이 먼저 (#365 지원 님 P3)', () => {
    const three = [view({ tryNo: 3, status: 'DONE', completedCount: 3 })];
    expect(currentLock(three, 'tries')).toBe('done');
    expect(currentLock([], 'done')).toBe('done');
    expect(currentLock([], null)).toBeNull();
    // 역방향: 목록은 만들기 10번·완료 2번(tries)인데 서버가 분석 접수에 PRACTICE_LIMIT(done)을 줌 → done
    const tenTwoDone = Array.from({ length: 10 }, (_, i) =>
      view({ tryNo: i + 1, status: i < 2 ? 'DONE' : 'FAILED', completedCount: 2 }),
    );
    expect(lockOf(tenTwoDone)).toBe('tries');
    expect(currentLock(tenTwoDone, 'done')).toBe('done');
    expect(currentLock(tenTwoDone, null)).toBe('tries');
  });

  it('한도 응답 보관: done은 tries로 덮지 않음', () => {
    expect(strongerLock(undefined, 'tries')).toBe('tries');
    expect(strongerLock('tries', 'done')).toBe('done');
    expect(strongerLock('done', 'tries')).toBe('done');
  });

  it('잠금 문구는 이유별로, 끝난 결과가 없으면 아래 결과 말을 뺌', () => {
    expect(lockText('done', true)).toBe(
      '이 문장은 3번 다 연습했어요. 아래에서 결과를 다시 볼 수 있어요.',
    );
    expect(lockText('tries', false)).toBe(
      '이 문장은 이 회차에서 더 연습할 수 없어요. 새 리허설 회차에서 다시 연습해 주세요.',
    );
    expect(lockText('tries', true)).toContain('아래에서 결과를 다시 볼 수 있어요.');
  });

  it('가장 최근 DONE을 결과로', () => {
    const list = [
      view({ tryNo: 1, status: 'DONE', result: RESULT }),
      view({ tryNo: 2, status: 'DONE', result: { ...RESULT, saidText: '두 번째' } }),
      view({ tryNo: 3, status: 'FAILED' }),
    ];
    expect(latestDone(list)?.result?.saidText).toBe('두 번째');
  });
});

describe('녹음', () => {
  it('60초가 되면 자동 정지', () => {
    expect(MAX_RECORD_SEC).toBe(60);
    expect(shouldAutoStop(59)).toBe(false);
    expect(shouldAutoStop(60)).toBe(true);
  });

  it('녹음 형식은 지원하는 것 중 앞에서부터, 보낼 때는 세미콜론 앞만', () => {
    expect(pickRecorderMime((type) => type === 'audio/mp4')).toBe('audio/mp4');
    expect(pickRecorderMime(() => false)).toBeNull();
    expect(audioContentType('audio/webm;codecs=opus')).toBe('audio/webm');
    expect(audioContentType('audio/mp4')).toBe('audio/mp4');
    expect(audioContentType('video/webm')).toBeNull();
    expect(audioContentType('')).toBeNull();
  });
});

describe('결과 비교표 문장', () => {
  it('원문 조건·대사: 맞음 / 빠짐·바뀜 / 판단 보류', () => {
    expect(checkText({ ok: true, missing: [], changed: [] })).toBe('그대로 말했어요');
    expect(
      checkText({ ok: false, missing: ['미달 항목 확대 제외'], changed: ['95% 이상 → 95% 달성'] }),
    ).toBe('빠짐: 미달 항목 확대 제외 · 바뀜: 95% 이상 → 95% 달성');
    expect(checkText({ ok: null, missing: [], changed: [] })).toBe(
      '판단 보류 (근거가 부족하거나 음성이 불명확해요)',
    );
  });

  it('쉼: 비교 가능 / 같은 경계 없음(이번 초만) / 비교 불가', () => {
    expect(pauseText(RESULT)).toBe('원래 0.2초 → 이번 0.7초 (+0.5초)');
    expect(
      pauseText({
        ...RESULT,
        pauseComparison: {
          status: 'NO_COMMON_BOUNDARY',
          originalSec: null,
          currentSec: 0.7,
          deltaSec: null,
        },
      }),
    ).toBe('원래와 같은 경계 없음 · 이번 0.7초');
    expect(
      pauseText({
        ...RESULT,
        pauseComparison: {
          status: 'UNAVAILABLE',
          originalSec: null,
          currentSec: null,
          deltaSec: null,
        },
      }),
    ).toBe('원래와 비교할 수 없어요');
  });

  it('말 빠르기: 둘 다 있으면 원래 → 이번, 한쪽만 있으면 그쪽만', () => {
    expect(rateText(RESULT)).toBe('원래 6.1 → 이번 5.2 음절/초');
    expect(rateText({ ...RESULT, original: null })).toBe('이번 5.2 음절/초');
    expect(rateText({ ...RESULT, rateSps: null, original: null })).toBe('재지 못했어요');
  });
});

describe('practiceLine — 읽을 대사의 처음 값 (12/4 은주 님)', () => {
  const PAUSE: Plan = {
    kind: 'PAUSE',
    instruction: '첫 문장을 마친 뒤 0.5~1초 쉬고 다음 문장을 이어 말해 보세요.',
    anchorText:
      '구축은 6개월 안에 / 끝냅니다.\r\n\n[화면 가리키기] 기존 업무는 // 멈추지 않습니다.',
  };

  function reportWith(
    emphasisPlan: Plan | null,
    outcomePlan: Plan | null = null,
    messageId = 'M1',
  ): ReportWithScenes {
    const row = {
      messageId,
      sentenceIdx: 0,
      t0: 10,
      t1: 14,
      selectedPlan: emphasisPlan,
      planObservation: null,
    };
    const outcome = {
      messageId,
      selectedPlan: outcomePlan,
      planObservation: null,
      t0: null,
      t1: null,
    };
    return {
      ...MOCK_REPORT,
      scenes: {
        emphasis: [row],
        coachingOutcomes: outcomePlan === null ? [] : [outcome],
      },
    } as unknown as ReportWithScenes;
  }

  it('쉼 목표면 대본 두 줄 — 끊어 읽기 표시·무대 지시·빈 줄을 빼고 줄바꿈은 둠', () => {
    expect(practiceLine(reportWith(PAUSE), 'M1', '6개월 안에 끝냅니다')).toBe(
      '구축은 6개월 안에 끝냅니다.\n기존 업무는 멈추지 않습니다.',
    );
  });

  it('숫자 사이 슬래시는 남기고 띄어 쓴 분수는 붙임 (#379 은주 님)', () => {
    const fraction: Plan = {
      ...PAUSE,
      anchorText: '시범 대상은 전체의 1 / 2입니다. / 다음은 일정입니다.\n12/4까지 // 끝냅니다.',
    };
    expect(practiceLine(reportWith(fraction), 'M1', '메시지')).toBe(
      '시범 대상은 전체의 1/2입니다. 다음은 일정입니다.\n12/4까지 끝냅니다.',
    );
  });

  it('emphasis에 없으면 coachingOutcomes의 쉼 목표', () => {
    expect(practiceLine(reportWith(null, PAUSE), 'M1', '메시지')).toBe(
      '구축은 6개월 안에 끝냅니다.\n기존 업무는 멈추지 않습니다.',
    );
  });

  it('쉼이 아닌 목표·다른 메시지의 목표·장면 없음은 메시지 글', () => {
    const volume: Plan = { ...PAUSE, kind: 'VOLUME' };
    expect(practiceLine(reportWith(volume), 'M1', '메시지')).toBe('메시지');
    expect(practiceLine(reportWith(PAUSE, null, 'M2'), 'M1', '메시지')).toBe('메시지');
    expect(practiceLine(MOCK_REPORT as ReportWithScenes, 'M1', '메시지')).toBe('메시지');
    expect(practiceLine(MOCK_REPORT as ReportWithScenes, 'M1', null)).toBe('');
  });

  it('빼고 나니 비었거나 300자를 넘으면 메시지 글', () => {
    const empty: Plan = { ...PAUSE, anchorText: '[손 들기] // \n /' };
    const long: Plan = { ...PAUSE, anchorText: `${'가'.repeat(200)}.\n${'나'.repeat(120)}.` };
    expect(practiceLine(reportWith(empty), 'M1', '메시지')).toBe('메시지');
    expect(practiceLine(reportWith(long), 'M1', '메시지')).toBe('메시지');
  });
});
