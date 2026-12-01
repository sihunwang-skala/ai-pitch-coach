// 리포트 내보내기 규칙: 파일 이름, 문제 구간 한 줄, 글자만 복사
import { describe, expect, it } from 'vitest';
import type { ReportAlert, ReportView } from '@/types/api';
import { exportFileName, exportText, sceneLine } from './exportRules';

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

describe('exportFileName', () => {
  it('발표 리포트를 안 넣으면 앞 이름을 리포트로', () => {
    expect(exportFileName(REPORT, { report: true, compare: false, scenes: false })).toBe(
      '발표 리포트_AI 상담 플랫폼_3회차_1128',
    );
    expect(exportFileName(REPORT, { report: false, compare: true, scenes: false })).toBe(
      '리포트_AI 상담 플랫폼_3회차_1128',
    );
  });
});

describe('exportText', () => {
  it('고른 내용만 제목 줄과 함께', () => {
    const text = exportText(REPORT, { report: true, compare: false, scenes: true }, null);
    expect(text).toContain('[AI 상담 플랫폼] 3회차 리포트 · 2026-11-28 연습');
    expect(text).toContain('이번 발표 점수: 78 / 100');
    expect(text).toContain('발표 시간: 16:20 (제한 15분)');
    expect(text).toContain('■ 문제 구간 1곳');
    expect(text).not.toContain('■ 회차 비교');
  });
});
