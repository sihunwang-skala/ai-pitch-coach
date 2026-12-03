import { describe, expect, it } from 'vitest';
import { MOCK_REPORT } from '@/mocks/attempts';
import type { ReportAlert, ReportView } from '@/types/api';
import { deliveryVerdict, strategyVerdict } from './overallRules';

function alert(code: string, type: ReportAlert['type'] = 'improve'): ReportAlert {
  return { code, type, item: null, slide: null, startSec: 0, endSec: 1, text: null, tip: null };
}

function withReport(patch: Partial<ReportView>): ReportView {
  return { ...MOCK_REPORT, ...patch };
}

describe('deliveryVerdict', () => {
  it('많이 걸린 지적부터, 3번 이상은 bad', () => {
    const report = withReport({
      header: { ...MOCK_REPORT.header, presentationMinutes: null },
      alerts: [
        alert('GAZE_AWAY'),
        alert('FILLER'),
        alert('FILLER'),
        alert('FILLER'),
        alert('FILLER', 'good'),
      ],
      evidence: { ...MOCK_REPORT.evidence, habits: null },
    });
    const { lines } = deliveryVerdict(report);
    expect(lines.map((line) => line.key)).toEqual(['FILLER', 'GAZE_AWAY']);
    expect(lines[0]).toMatchObject({ tone: 'bad', tag: '말' });
    expect(lines[0].text).toContain('3번');
    expect(lines[1]).toMatchObject({ tone: 'warn', tag: '시선·행동' });
  });

  it('제한 시간을 넘기면 시간 줄이 맨 앞', () => {
    const report = withReport({
      header: { ...MOCK_REPORT.header, durationSec: 650, presentationMinutes: 10 },
      alerts: [alert('FAST_SPEECH')],
    });
    expect(deliveryVerdict(report).lines[0]).toMatchObject({ key: 'time', tone: 'bad' });
  });

  it('걸린 게 없으면 칭찬 한 줄', () => {
    const report = withReport({
      header: { ...MOCK_REPORT.header, presentationMinutes: null },
      alerts: [],
      metricRange: { ...MOCK_REPORT.metricRange, outside: [] },
      evidence: { ...MOCK_REPORT.evidence, habits: null },
    });
    expect(deliveryVerdict(report).lines).toEqual([
      expect.objectContaining({ key: 'clean', tone: 'good' }),
    ]);
  });

  it('점수에 따라 첫 줄이 바뀜', () => {
    const low = withReport({ score: { ...MOCK_REPORT.score, total100: 40 } });
    const high = withReport({ score: { ...MOCK_REPORT.score, total100: 90 } });
    expect(deliveryVerdict(low).headline).toContain('들어가면 안 돼요');
    expect(deliveryVerdict(high).headline).toContain('들어가도 됩니다');
  });
});

describe('strategyVerdict', () => {
  it('전략이 없으면 null', () => {
    expect(strategyVerdict(MOCK_REPORT, null)).toBeNull();
  });

  it('설득형: 빠뜨린 메시지와 틀린 숫자가 bad로 먼저', () => {
    const report = withReport({
      evidence: {
        ...MOCK_REPORT.evidence,
        messages: {
          total: 3,
          missed: [{ id: 'M1', text: '무중단 전환', quote: null, startSec: null, reason: null }],
          delivered: [],
        },
        numbers: {
          matched: 2,
          mismatches: [
            {
              sentence: null,
              said: '6개월',
              kind: '틀림',
              source: '제안서',
              docFragment: '7개월',
              docSentence: null,
              startSec: 10,
            },
          ],
        },
      },
    });
    const verdict = strategyVerdict(report, 'PERSUASIVE');
    expect(verdict?.lines.slice(0, 2).map((line) => line.key)).toEqual([
      'messages-missed',
      'numbers-wrong',
    ]);
    expect(verdict?.lines[0].text).toContain('무중단 전환');
  });

  it('기업 발표: ~요체가 30%를 넘으면 말투 경고', () => {
    const report = withReport({
      evidence: {
        ...MOCK_REPORT.evidence,
        habits: {
          openers: [],
          phrases: [],
          repeats: [],
          endings: { nida: 5, yo: 5, other: 0, hedgeCount: 0, hedgeFlag: false },
        },
      },
    });
    const keys = strategyVerdict(report, 'CORPORATE')?.lines.map((line) => line.key);
    expect(keys).toContain('endings');
  });

  it('참여형: 시선 비율이 낮으면 bad', () => {
    const report = withReport({
      cards: MOCK_REPORT.cards.map((card) =>
        card.key === 'gaze' ? { ...card, value: 0.4 } : card,
      ),
    });
    const gaze = strategyVerdict(report, 'ENGAGEMENT')?.lines.find((line) => line.key === 'gaze');
    expect(gaze?.tone).toBe('bad');
  });
});
