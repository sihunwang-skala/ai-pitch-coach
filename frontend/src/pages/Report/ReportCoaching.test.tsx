// 리포트 첫 화면(고칠 것 세 장)과 접힌 상세의 화면 (W-F2) — renderToStaticMarkup로 그린 글자를 확인
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { MOCK_REPORT } from '@/mocks/attempts';
import { withMockScenes } from '@/mocks/reportScenes';
import { CoachingCards } from './components/CoachingCards';
import { ReportDetail, StrategyChecks } from './components/ReportDetail';
import type { ReportWithScenes } from './sceneTypes';

const noop = () => undefined;

function cards(report: ReportWithScenes, canSeek = true) {
  return renderToStaticMarkup(
    <CoachingCards report={report} canSeek={canSeek} onSeek={noop} onPractice={noop} />,
  );
}

function detail(report: ReportWithScenes, defaultOpen = false) {
  return renderToStaticMarkup(
    <ReportDetail
      report={report}
      canSeek
      onSeek={noop}
      onPractice={noop}
      defaultOpen={defaultOpen}
    />,
  );
}

const persuasive = withMockScenes<ReportWithScenes>(MOCK_REPORT, 3);

// 설득형 + 공통 기준 항목 하나 (구성 체크에 R1·R2 말고 다른 항목이 섞여 옴)
const persuasiveWithCommon: ReportWithScenes = {
  ...persuasive,
  items: persuasive.items.map((item) =>
    item.key === 'structure'
      ? {
          ...item,
          checks: [
            ...(item.checks ?? []),
            {
              id: 'C1',
              label: '핵심 메시지를 말로 밝힘',
              pass: true,
              quote: '오늘 드릴 말씀은 하나입니다',
              rejected: '',
              delivered: null,
              total: null,
            },
          ],
        }
      : item,
  ),
};
const engagement = withMockScenes<ReportWithScenes>(MOCK_REPORT, 2);

describe('첫 화면', () => {
  it('세 칸 — 분류 · 시각 · 굵은 행동 제목 · 한 문장 · 구간 듣기, 첫 칸만 강조 (12/3 인서 님 참고 화면)', () => {
    const html = cards(persuasive);
    expect(html.match(/<li class="[^"]*column/g)).toHaveLength(3);
    expect(html.match(/<li class="[^"]*first/g)).toHaveLength(1);
    // 엔진 장면 순서: 핵심 문장 앞 군말(반복 문의 62%) → 도입 군말 → 작아진 목소리
    expect(html.indexOf('핵심 문장은 “음” 없이')).toBeLessThan(
      html.indexOf('‘음, 어’ 대신 잠깐 쉬기'),
    );
    expect(html.indexOf('‘음, 어’ 대신 잠깐 쉬기')).toBeLessThan(html.indexOf('결론에 힘 싣기'));
    expect(html).toContain('이 문장을 한 단계 크게 말해 보세요.');
    expect(html).toContain('03:22');
    // 확인 못 한·지킨 고른 목표는 장면 뒤라 세 칸 밖
    expect(html).not.toContain('고른 목표 ·');
  });

  it('칸마다 엔진이 본 것 · 확실도를 작게 남김 (#327 지원 님)', () => {
    const html = cards(persuasive);
    expect(html).toContain('핵심 내용에서 주변보다 음량이 작았어요. · 확실도 높음');
    expect(html).toContain('핵심 문장 직전에 군말이 들렸어요. · 확실도 보통');
    // 옛 리포트(요약 규칙 칸)는 설명이 곧 근거라 따로 없음
    expect(cards(MOCK_REPORT)).not.toContain('확실도');
  });

  it('다시 연습하기는 첫 칸 문장으로 — 메시지가 없으면 버튼 없음', () => {
    expect(cards(persuasive)).toMatch(/<button[^>]*>다시 연습하기<\/button>/);
    expect(cards(MOCK_REPORT)).not.toContain('다시 연습하기');
  });

  it('메시지 ID(M1)·엔진 용어(측정·관찰·정렬 확인)는 화면에 없음 (12/3 인서 님)', () => {
    const html = cards(persuasive) + detail(persuasive, true);
    expect(html).not.toMatch(/>M\d/);
    expect(html).not.toContain('정렬 확인');
    expect(html).not.toMatch(/>(측정|관찰)</);
    expect(html).not.toContain('R1 ·');
  });

  it('총점·단서 세 숫자를 보여 주지 않음', () => {
    const html = cards(persuasive);
    expect(html).not.toContain(`${MOCK_REPORT.score.total100}점`);
    expect(html).not.toMatch(/\d\/\d/);
  });

  it('구간 듣기는 영상이 있을 때만 — 모의 질의응답 버튼과 이름이 다름', () => {
    expect(cards(persuasive).match(/구간 듣기/g)).toHaveLength(3);
    expect(cards(persuasive, false)).not.toContain('구간 듣기');
    expect(cards(persuasive)).not.toContain('질의응답');
  });

  it('측정 보류 이유를 남김', () => {
    expect(cards(persuasive)).toContain('상체가 화면에 다 들어오지 않아 손짓은 재지 못했어요');
  });

  it('옛 리포트는 요약 규칙 칸 — 시각·구간 듣기·다시 연습하기 없이', () => {
    const html = cards(MOCK_REPORT);
    expect(html).toContain('제한 시간 안에 끝내기');
    expect(html).toContain('장별 시간에서 가장 긴 장부터 줄이세요.');
    expect(html).not.toContain('구간 듣기');
    expect(html).not.toContain('이 문장 다시 말하기');
  });

  it('근거가 없으면 빈 상태', () => {
    const html = cards({
      ...MOCK_REPORT,
      alerts: [],
      header: { ...MOCK_REPORT.header, overSec: 0 },
      metricRange: { ...MOCK_REPORT.metricRange, outside: [] },
      evidence: { ...MOCK_REPORT.evidence, habits: null },
    });
    expect(html).toContain('이번 회차에서 짚을 장면을 찾지 못했어요.');
  });
});

describe('상세', () => {
  it('처음엔 접힘 — 펼침 버튼이 aria-expanded=false, 내용은 hidden', () => {
    const html = detail(persuasive);
    expect(html).toMatch(/<button[^>]*aria-expanded="false"/);
    expect(html).toMatch(/<div[^>]*hidden=""/);
  });

  it('그 회차 기준의 확인 항목 — 설득형 R1·R2', () => {
    const html = renderToStaticMarkup(<StrategyChecks report={persuasive} canSeek onSeek={noop} />);
    expect(html).toContain('설득형 기준 · 핵심 결과');
    expect(html).toContain('요청을 분명히 말함');
    // 결과 · 확인 항목 · 근거 세 칸 표, 머리 오른쪽에 상태별 개수, 내부 ID(R1·R2)는 안 보임
    expect(html).toContain('<table');
    expect(html).toContain('미충족');
    expect(html).toContain('충족 1');
    expect(html).toContain('미충족 1');
    expect(html).toContain('근거 숫자를 요청 앞뒤에서 찾지 못했어요');
    expect(html).not.toMatch(/>R[12]</);
  });

  it('청중 참여형 P1 뒤 0초·양수·못 잼, P2 판단 보류', () => {
    const html = renderToStaticMarkup(<StrategyChecks report={engagement} canSeek onSeek={noop} />);
    expect(html).toContain('청중 참여형 기준 · 핵심 결과');
    expect(html).toContain('질문 뒤 2.4초 기다렸어요');
    expect(html).toContain('질문 뒤 바로 이어 말했어요 (0초)');
    expect(html).toContain('질문 뒤 쉼은 재지 못했어요');
    expect(html).toContain('판단 보류');
    expect(html).toContain('혼자 찍은 연습이라 청중 반응은 확인할 수 없어요. 점수에서 빼요.');
  });

  it('메시지별 결과 — 장면 카드 없는 메시지도 보류 사유와 다시 말하기', () => {
    const html = detail(persuasive, true);
    expect(html).toContain('메시지별 결과');
    // 첫 화면에서 밀려난 '목표대로 했어요'는 상세에서 봄
    expect(html).toContain('목표대로 했어요 · 0.7초');
    expect(html).toContain('발표에서 이 메시지를 말하지 않아 쉼을 잴 수 없어요');
    // 메시지 다섯 줄 모두 다시 말하기
    expect(html.match(/이 문장 다시 말하기/g)).toHaveLength(5);
  });

  it('옛 리포트 — 공통 기준, 확인 항목 없음 안내', () => {
    const html = renderToStaticMarkup(
      <StrategyChecks report={MOCK_REPORT} canSeek onSeek={noop} defaultOpen />,
    );
    expect(html).toContain('공통 기준 확인 항목');
    expect(html).toContain('이 회차에는 유형별 확인 항목이 없어요.');
  });

  it('핵심 결과 카드 아래 공통 기준은 접혀 있다가 펼쳐 보기로 같은 카드 안에 이어서 (12/4 인서 님)', () => {
    const closed = renderToStaticMarkup(
      <StrategyChecks report={persuasiveWithCommon} canSeek onSeek={noop} />,
    );
    expect(closed).toMatch(
      /<button[^>]*aria-expanded="false"[^>]*>공통 기준 펼쳐 보기 ⌄<\/button>/,
    );
    expect(closed).toMatch(/<div[^>]*hidden=""[^>]*>.*공통 기준 확인 항목/);
    const open = renderToStaticMarkup(
      <StrategyChecks report={persuasiveWithCommon} canSeek onSeek={noop} defaultOpen />,
    );
    expect(open.indexOf('설득형 기준 · 핵심 결과')).toBeLessThan(
      open.indexOf('공통 기준 확인 항목'),
    );
    expect(open).toContain('접기 ⌃');
    // 공통 기준은 상세에서 빠짐
    expect(detail(persuasiveWithCommon, true)).not.toContain('공통 기준 확인 항목');
    // 유형 항목만 있으면 펼칠 것이 없음
    expect(
      renderToStaticMarkup(<StrategyChecks report={persuasive} canSeek onSeek={noop} />),
    ).not.toContain('펼쳐 보기');
  });

  it('상세를 펼치면 항목별 점수가 따로 펼치지 않아도 위에, 근거 카드 셋이 그 아래 (12/4 인서 님)', () => {
    const html = detail(persuasive, true);
    expect(html).toContain('항목별 점수 · 말하기와 참고 지표');
    // 항목별 점수 머리는 여닫는 버튼이 아님 (펼친 상세 안에서 다시 펼치지 않음)
    expect(html).not.toMatch(/<button[^>]*>.{0,80}항목별 점수 · 말하기와 참고 지표/);
    expect(html.indexOf('항목별 점수 · 말하기와 참고 지표')).toBeLessThan(
      html.indexOf('근거 · 빠뜨린 메시지 · 숫자 대조 · 내 말버릇'),
    );
    expect(html.indexOf('근거 · 빠뜨린 메시지')).toBeLessThan(html.indexOf('메시지별 결과'));
  });
});
