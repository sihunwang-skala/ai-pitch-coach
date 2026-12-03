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
      header: { ...MOCK_REPORT.header, presentationMinutes: null, overSec: null },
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
      header: { ...MOCK_REPORT.header, durationSec: 650, presentationMinutes: 10, overSec: null },
      alerts: [alert('FAST_SPEECH')],
    });
    expect(deliveryVerdict(report).lines[0]).toMatchObject({ key: 'time', tone: 'bad' });
  });

  it('걸린 게 없으면 칭찬 한 줄', () => {
    const report = withReport({
      header: { ...MOCK_REPORT.header, presentationMinutes: null, overSec: null },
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
    const high = withReport({
      header: { ...MOCK_REPORT.header, overSec: null, presentationMinutes: null },
      alerts: [],
      score: { ...MOCK_REPORT.score, total100: 90 },
    });
    expect(deliveryVerdict(low).headline).toContain('발표 전에 아래 것부터');
    expect(deliveryVerdict(high).headline).toContain('들어가도 됩니다');
  });
});

describe('deliveryVerdict — #305 리뷰', () => {
  const quiet = {
    header: { ...MOCK_REPORT.header, presentationMinutes: null, overSec: null },
    alerts: [] as ReportAlert[],
    metricRange: { ...MOCK_REPORT.metricRange, outside: [] },
    evidence: { ...MOCK_REPORT.evidence, habits: null },
  };

  it('엔진이 총점을 보류했으면 그 이유를 첫 줄로', () => {
    const report = withReport({
      ...quiet,
      header: { ...quiet.header, scoreHoldMessage: '평가할 발표 발화가 부족해요' },
      score: { ...MOCK_REPORT.score, total100: null },
    });
    expect(deliveryVerdict(report).headline).toBe(
      '평가할 발표 발화가 부족해요. 총점은 보류했어요.',
    );
  });

  it('총점이 없고 보류 이유도 없으면 원인을 단정하지 않음', () => {
    const report = withReport({ ...quiet, score: { ...MOCK_REPORT.score, total100: null } });
    expect(deliveryVerdict(report).headline).not.toContain('카메라');
  });

  it('85점 이상이어도 빨간 줄(시간 초과)이 있으면 "들어가도 됩니다"를 안 씀', () => {
    const report = withReport({
      ...quiet,
      header: { ...quiet.header, overSec: 30 },
      score: { ...MOCK_REPORT.score, total100: 90 },
    });
    const verdict = deliveryVerdict(report);
    expect(verdict.lines[0]).toMatchObject({ key: 'time', tone: 'bad' });
    expect(verdict.headline).not.toContain('들어가도 됩니다');
  });

  it('엔진 over_sec을 영상 길이보다 먼저 씀 (점검 대화를 뺀 길이)', () => {
    const report = withReport({
      ...quiet,
      header: { ...quiet.header, durationSec: 650, presentationMinutes: 10, overSec: 0 },
    });
    expect(deliveryVerdict(report).lines.some((line) => line.key === 'time')).toBe(false);
  });

  it('시선·행동을 못 쟀으면 "걸린 게 없다" 대신 회색 줄을 같이', () => {
    const report = withReport({
      ...quiet,
      items: MOCK_REPORT.items.map((item) =>
        item.key === 'confidence' ? { ...item, score100: null } : item,
      ),
    });
    const keys = deliveryVerdict(report).lines.map((line) => line.key);
    expect(keys).toContain('motion-unmeasured');
  });

  it('SLIDE_STARE도 시선 지적으로 셈', () => {
    const report = withReport({ ...quiet, alerts: [alert('SLIDE_STARE')] });
    expect(deliveryVerdict(report).lines[0]).toMatchObject({
      key: 'SLIDE_STARE',
      tag: '시선·행동',
    });
  });
});

describe('예전 백엔드 응답 (overSec·scoreHoldMessage 없음) — #305 지원 님', () => {
  // 프론트가 먼저 배포되면 새 칸이 빠진 응답을 받음
  function oldHeader(patch: Partial<ReportView['header']>): ReportView['header'] {
    const header = { ...MOCK_REPORT.header, ...patch };
    delete header.overSec;
    delete header.scoreHoldMessage;
    return header;
  }

  it('초과 시간은 영상 길이로 계산 (NaN이 아님)', () => {
    const report = withReport({
      header: oldHeader({ durationSec: 650, presentationMinutes: 10 }),
      alerts: [],
    });
    const time = deliveryVerdict(report).lines.find((line) => line.key === 'time');
    expect(time?.text).toContain('50초');
    expect(time?.text).not.toContain('NaN');
  });

  it('기업 발표 탭: 700초 / 제한 10분이면 시간 초과 bad (#305 승민 님)', () => {
    const report = withReport({ header: oldHeader({ durationSec: 700, presentationMinutes: 10 }) });
    const time = strategyVerdict(report, 'CORPORATE')?.lines.find((line) => line.key === 'time');
    expect(time?.tone).toBe('bad');
    expect(time?.text).toContain('1분 40초');
  });

  it('총점이 없으면 보류 이유 대신 일반 안내 (undefined가 안 보임)', () => {
    const report = withReport({
      header: oldHeader({}),
      score: { ...MOCK_REPORT.score, total100: null },
    });
    const { headline } = deliveryVerdict(report);
    expect(headline).toBe('점수를 낼 만큼 재지 못했어요. 아래 걸린 것부터 보세요.');
    expect(headline).not.toContain('undefined');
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

  it('참여형: 시선은 엔진 지표 판정(기준 안/밖)을 따름 — 60%여도 기준 밖이면 bad', () => {
    const report = withReport({
      cards: MOCK_REPORT.cards.map((card) =>
        card.key === 'gaze' ? { ...card, value: 0.6 } : card,
      ),
      metricRange: {
        ...MOCK_REPORT.metricRange,
        metrics: [
          {
            metric: 'gaze_front_ratio',
            item: 'confidence',
            label: '정면 시선',
            valueText: '60%',
            target: '85% 이상이면 만점',
            score: 2.1,
            inRange: false,
          },
        ],
      },
    });
    const gaze = strategyVerdict(report, 'ENGAGEMENT')?.lines.find((line) => line.key === 'gaze');
    expect(gaze?.tone).toBe('bad');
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
