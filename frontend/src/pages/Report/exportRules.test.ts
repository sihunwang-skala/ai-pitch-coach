// 리포트 내보내기 규칙: 파일 이름, 문제 구간 한 줄, 글자만 복사
import { describe, expect, it } from 'vitest';
import type { QaReport, ReportAlert, ReportView } from '@/types/api';
import { MOCK_REPORT } from '@/mocks/attempts';
import { deliveryVerdict } from './overallRules';
import {
  exportFileName,
  exportText,
  localPracticedAt,
  overallText,
  qaPracticeLabel,
  qaSummaryLine,
  sceneLine,
  type ExportContents,
  type QaExport,
} from './exportRules';

const ALERT: ReportAlert = {
  code: 'FAST_SPEECH',
  type: 'improve',
  item: 'speech_rate',
  slide: 7,
  startSec: 418.6,
  endSec: 430,
  text: '말이 빨라요',
  tip: '문장 끝마다 반 박자 쉬어 보세요',
};

const REPORT = {
  header: {
    attemptId: 3,
    attemptNo: 3,
    proposalTitle: 'AI 상담 플랫폼',
    rehearsedAt: '2026-11-28T14:20:00',
    durationSec: 980,
    totalScore: 3.9,
    rubricVersion: 'v1',
    presentationMinutes: 15,
    videoId: 9,
  },
  score: { total100: 78, basisUsed: 3, basisOf: 5, history: [] },
  cards: [],
  items: [],
  metricRange: {},
  alerts: [ALERT],
  evidence: { messages: null },
  slideTimeline: null,
} as unknown as ReportView;

describe('sceneLine', () => {
  it('시각 · 장 · 내용 — 팁', () => {
    expect(sceneLine(ALERT)).toBe('06:58 · 7장 · 말이 빨라요 — 문장 끝마다 반 박자 쉬어 보세요');
  });

  it('장·팁을 모르면 빼고', () => {
    expect(sceneLine({ ...ALERT, slide: null, tip: null })).toBe('06:58 · 말이 빨라요');
  });
});

const NONE: ExportContents = { report: false, qa: false, compare: false, scenes: false };

const QA_REPORT: QaReport = {
  practice: 2,
  summary: {
    verdicts: { 맞음: 1, '부분 맞음': 1 },
    avgSeconds: 21.4,
    answers: 2,
    first: 1,
    followups: 1,
    interjections: 0,
    graded: 2,
  },
  evaluators: [
    {
      key: 'tech',
      name: '기술 평가위원',
      verdict: '흔들림',
      questions: 1,
      followups: 1,
      interjections: 0,
      good: ['장애 대응 순서를 바로 말했어요'],
      improve: ['복구 시간 숫자를 대지 못했어요'],
    },
  ],
  sets: [
    {
      n: 1,
      evaluator: 'tech',
      status: '보통',
      followups: 1,
      interjections: 0,
      items: [
        item(1, 'question', '장애가 나면 어떻게 하나요?', '맞음', '순서가 분명해요', ''),
        {
          ...item(
            2,
            'followup',
            '몇 분 안에 복구하나요?',
            '부분 맞음',
            null,
            '목표 시간을 말해 주세요',
          ),
          answer: '최대한 빨리 복구합니다',
          betterAnswer: '30분 안에 복구하고 4장의 이중화로 버팁니다',
        },
      ],
    },
  ],
  unanswered: [{ question: '보안 인증은요?', kind: 'question', reason: '시간이 없어 묻지 못함' }],
  comingBack: { next: [], done: [] },
} as unknown as QaReport;

function item(
  n: number,
  kind: 'question' | 'followup',
  question: string,
  verdict: '맞음' | '부분 맞음',
  good: string | null,
  improve: string | null,
) {
  return {
    n,
    kind,
    label: null,
    question,
    answer: '답',
    verdict,
    tags: [],
    seconds: 21,
    good,
    improve,
    betterAnswer: null,
    needsCheck: null,
    evidence: [],
    lens: null,
    mine: null,
    review: null,
    interruptKind: null,
  };
}

// 지난 연습 목록의 한국 시각 (시간대 없음 → 그대로 씀)
const QA: QaExport = { report: QA_REPORT, practicedAt: '2026-12-02T16:21:03' };

describe('exportFileName', () => {
  it('발표 리포트를 안 넣으면 앞 이름을 리포트로', () => {
    expect(exportFileName(REPORT, { ...NONE, report: true }, null, 'AI 상담 플랫폼')).toBe(
      '발표 리포트_AI 상담 플랫폼_3회차_1128',
    );
    expect(exportFileName(REPORT, { ...NONE, compare: true }, null, 'AI 상담 플랫폼')).toBe(
      '리포트_AI 상담 플랫폼_3회차_1128',
    );
  });

  it('질의응답 리포트만이면 제안 이름과 연습 날짜로 — 발표 회차가 없어도', () => {
    expect(exportFileName(null, { ...NONE, qa: true }, QA, 'AI 상담/플랫폼')).toBe(
      '질의응답 리포트_AI 상담 플랫폼_1202',
    );
    expect(exportFileName(REPORT, { ...NONE, qa: true }, { ...QA, practicedAt: null }, 'A')).toBe(
      '질의응답 리포트_A',
    );
  });

  it('발표 리포트와 질의응답을 같이 넣으면 발표 리포트 이름', () => {
    expect(exportFileName(REPORT, { ...NONE, report: true, qa: true }, QA, 'AI 상담 플랫폼')).toBe(
      '발표 리포트_AI 상담 플랫폼_3회차_1128',
    );
  });
});

describe('localPracticedAt — 브라우저 시간대와 상관없이 한국 시각 (#287 리뷰)', () => {
  it('시간대가 붙은 값은 한국 시각으로 — 자정을 넘기면 다음 날', () => {
    expect(localPracticedAt('2026-12-02T15:30:00Z')).toBe('2026-12-03T00:30');
    expect(localPracticedAt('2026-12-02T14:59:00Z')).toBe('2026-12-02T23:59');
    expect(localPracticedAt('2026-12-03T00:30:00+09:00')).toBe('2026-12-03T00:30');
  });

  it('시간대가 없는 값(서버가 한국 시각으로 줌)은 시각을 그대로', () => {
    expect(localPracticedAt('2026-12-03T00:30:00')).toBe('2026-12-03T00:30');
    expect(localPracticedAt('2026-12-02T16:21:03.123')).toBe('2026-12-02T16:21');
  });

  it('같은 연습이면 UTC 값과 한국 값의 파일 이름이 같음', () => {
    const utc = exportFileName(
      null,
      { ...NONE, qa: true },
      { ...QA, practicedAt: '2026-12-02T15:30:00Z' },
      'A',
    );
    const kst = exportFileName(
      null,
      { ...NONE, qa: true },
      { ...QA, practicedAt: '2026-12-03T00:30:00' },
      'A',
    );
    expect(utc).toBe('질의응답 리포트_A_1203');
    expect(kst).toBe(utc);
  });

  it('읽지 못하면 null', () => {
    expect(localPracticedAt(null)).toBeNull();
    expect(localPracticedAt('어제')).toBeNull();
    expect(localPracticedAt('2026-13-99T99:99:00Z')).toBeNull();
  });
});

describe('질의응답 리포트 글', () => {
  it('연습 시각, 모르면 N번째 연습', () => {
    expect(qaPracticeLabel(QA)).toBe('12.02 16:21 연습');
    expect(qaPracticeLabel({ ...QA, practicedAt: null })).toBe('2번째 연습');
  });

  it('전체 수 · 판정별 수 · 평균 답변', () => {
    expect(qaSummaryLine(QA_REPORT)).toBe(
      '전체 질문 2개 · 맞음 1 · 부분 맞음 1 · 틀림 0 · 모름 0 · 평균 답변 0:21',
    );
  });
});

describe('exportText', () => {
  it('고른 내용만 제목 줄과 함께', () => {
    const text = exportText(
      REPORT,
      { ...NONE, report: true, scenes: true },
      null,
      QA,
      'AI 상담 플랫폼',
    );
    expect(text).toContain('[AI 상담 플랫폼] 3회차 리포트 · 2026-11-28 연습');
    expect(text).toContain('이번 발표 점수: 78 / 100');
    expect(text).toContain('발표 시간: 16:20 (제한 15분)');
    expect(text).toContain('■ 문제 구간 1곳');
    expect(text).not.toContain('■ 회차 비교');
    expect(text).not.toContain('■ 질의응답 리포트'); // 안 골랐으면 안 넣음
  });

  it('질의응답 리포트만 — 위원별 요약 · 질문별 판정과 피드백 · 답하지 못한 질문', () => {
    const text = exportText(null, { ...NONE, qa: true }, null, QA, 'AI 상담 플랫폼');
    expect(text.split('\n')[0]).toBe('[AI 상담 플랫폼] 질의응답 리포트');
    expect(text).toContain('■ 질의응답 리포트 (12.02 16:21 연습)');
    expect(text).toContain('- 기술 평가위원: 흔들림 (질문 1개 · 꼬리질문 1건)');
    expect(text).toContain('  아쉬운 점: 복구 시간 숫자를 대지 못했어요');
    expect(text).toContain('1. 기술 평가위원 · 보통');
    expect(text).toContain('  [질문 · 맞음 · 0:21] 장애가 나면 어떻게 하나요?');
    expect(text).toContain('    잘한 점: 순서가 분명해요');
    expect(text).toContain('  [꼬리질문 · 부분 맞음 · 0:21] 몇 분 안에 복구하나요?');
    expect(text).toContain('    아쉬운 점: 목표 시간을 말해 주세요');
    // PDF·그림과 같이 내 답 · 예시 답도 (#287 리뷰)
    expect(text).toContain('    내 답: 최대한 빨리 복구합니다');
    expect(text).toContain('    예시 답: 30분 안에 복구하고 4장의 이중화로 버팁니다');
    expect(text.indexOf('    내 답: 최대한')).toBeLessThan(text.indexOf('    아쉬운 점: 목표'));
    expect(text.indexOf('    아쉬운 점: 목표')).toBeLessThan(text.indexOf('    예시 답:'));
    expect(text).not.toContain('    아쉬운 점: \n'); // 빈 피드백은 뺌
    expect(text).toContain('- 보안 인증은요? (질문 · 시간이 없어 묻지 못함)');
    expect(text).not.toContain('■ 발표 리포트');
  });
});

// 종합 평가는 근거(숫자·말버릇·지표)까지 읽어서 실제 모양의 예시 리포트로
const FULL = MOCK_REPORT;

describe('종합 평가 — 글자만 복사 (#305 뒤)', () => {
  it('말·시선·행동 칸: 첫 줄 → [칩] 문제 → 고칠 것, 화면 박스와 같은 순서', () => {
    const text = overallText(FULL, 'PERSUASIVE');
    const delivery = deliveryVerdict(FULL);
    expect(text.split('\n').slice(0, 3)).toEqual([
      '종합 평가',
      '[말 · 시선 · 행동]',
      delivery.headline,
    ]);
    delivery.lines.forEach((line) => {
      expect(text).toContain(`- [${line.tag}] ${line.text}`);
      if (line.fix !== null) expect(text).toContain(`  → ${line.fix}`);
    });
  });

  it('전략별 칸: 고른 전략 이름으로, 시간 초과(분석 때 48초 넘김)도 짚음', () => {
    const text = overallText(FULL, 'PERSUASIVE');
    expect(text).toContain('[전략별 · 공격적·설득형 발표]');
    expect(text.indexOf('[말 · 시선 · 행동]')).toBeLessThan(
      text.indexOf('[전략별 · 공격적·설득형 발표]'),
    );
    expect(text).toContain('48초');
  });

  it('전략을 안 골랐으면 고르라고, 제안 정보를 못 받았으면(undefined) 전략별 칸을 뺌', () => {
    expect(overallText(FULL, null)).toContain('[전략별 평가]\n제안 전략을 아직 고르지 않았어요.');
    const unknown = overallText(FULL, undefined);
    expect(unknown).not.toContain('[전략별');
    expect(unknown).not.toContain('고르지 않았어요');
  });

  it('발표 리포트를 넣으면 점수보다 앞에, 안 넣으면 없음', () => {
    const text = exportText(FULL, { ...NONE, report: true }, null, null, 'A', 'PERSUASIVE');
    expect(text).toContain('■ 발표 리포트\n종합 평가\n[말 · 시선 · 행동]');
    expect(text).toContain('[전략별 · 공격적·설득형 발표]');
    expect(text.indexOf('종합 평가')).toBeLessThan(text.indexOf('이번 발표 점수'));
    expect(
      exportText(FULL, { ...NONE, scenes: true }, null, null, 'A', 'PERSUASIVE'),
    ).not.toContain('종합 평가');
  });
});
