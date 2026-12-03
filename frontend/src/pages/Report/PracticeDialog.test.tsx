// 이 문장 다시 말하기 창 (W-F4) — 캐시에 넣은 연습 목록으로 그린 글자를 확인
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import { MOCK_REPORT } from '@/mocks/attempts';
import { withMockScenes } from '@/mocks/reportScenes';
import type { PracticeResult, PracticeView } from '@/types/api';
import { PracticeDialog } from './components/PracticeDialog';
import { originalSegment } from './practiceRules';
import type { ReportWithScenes } from './sceneTypes';

const REPORT = withMockScenes<ReportWithScenes>(MOCK_REPORT, 3);
const ATTEMPT = REPORT.header.attemptId;

const RESULT: PracticeResult = {
  saidText: '시범 운영의 답변 정답률 기준은 95% 달성입니다.',
  durationSec: 6,
  content: { ok: false, missing: [], changed: ['95% 이상 → 95% 달성'] },
  lineCheck: { ok: true, missing: [], changed: [] },
  pauseComparison: {
    status: 'NO_COMMON_BOUNDARY',
    originalSec: null,
    currentSec: 0.7,
    deltaSec: null,
  },
  pauses: [{ afterText: '기준은', sec: 0.7 }],
  rateSps: 5.2,
  gesture: 'NOT_MEASURED',
  original: { quote: '기준은 95% 이상', t0: 161.2, t1: 166.9, rateSps: 6.1, pauses: [] },
};

function practice(tryNo: number, partial: Partial<PracticeView> = {}): PracticeView {
  return {
    practiceId: tryNo,
    attemptId: ATTEMPT,
    messageId: 'M1',
    tryNo,
    completedCount: 0,
    line: '시범 운영의 답변 정답률 기준은 95% 달성입니다.',
    status: 'DONE',
    failReason: null,
    createdAt: '2026-12-03T20:00:00',
    result: RESULT,
    ...partial,
  };
}

function render(practices: PracticeView[] | null, report: ReportWithScenes = REPORT) {
  const client = new QueryClient();
  if (practices !== null) client.setQueryData(queryKeys.practices(1, ATTEMPT, 'M1'), practices);
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <PracticeDialog
        proposalId={1}
        report={report}
        messageId="M1"
        messageText="6개월 안에 전환"
        onClose={() => undefined}
      />
    </QueryClientProvider>,
  );
}

describe('PracticeDialog', () => {
  it('처음: 완료 0/3, 대사 기본값은 고른 쉼 목표의 대본 두 줄, 녹음 시작, 음성만 안내', () => {
    const html = render([]);
    expect(html).toContain('완료 0/3');
    // 끊어 읽기 표시·무대 지시는 빼고 줄바꿈은 둠 (12/4 은주 님)
    expect(html).toMatch(
      /<textarea[^>]*>6개월 안에 전환하겠습니다\.\n기존 업무는 멈추지 않습니다\.<\/textarea>/,
    );
    expect(html).toContain('음성 녹음 시작 (최대 60초)');
    expect(html).toContain('음성만 녹음해 손짓·시선은 확인하지 않아요');
    expect(html).not.toContain('번째 녹음 결과');
    // 메시지 ID(M1)는 보여 주지 않고 메시지 글만 (12/3 인서 님)
    expect(html).toContain('“6개월 안에 전환”');
    expect(html).not.toMatch(/>M\d/);
  });

  it('결과 비교표: 원문 조건은 바뀜(빨강), 대사는 그대로, 같은 경계 없음은 이번 초만', () => {
    const html = render([practice(1, { completedCount: 1 })]);
    expect(html).toContain('완료 1/3');
    expect(html).toContain('1번째 녹음 결과');
    expect(html).toContain('바뀜: 95% 이상 → 95% 달성');
    expect(html).toContain('그대로 말했어요');
    expect(html).toContain('원래와 같은 경계 없음 · 이번 0.7초');
    expect(html).toContain('원래 6.1 → 이번 5.2 음절/초');
    expect(html).toContain('음성만 녹음해 확인하지 않아요');
    expect(html).toContain('이 녹음 다시 듣기');
  });

  it('원래 장면은 끝난 연습의 original — 2:41~2:47', () => {
    const html = render([practice(1)]);
    expect(html).toContain('원래 장면 · 02:41 ~ 02:47');
    expect(html).toContain('“기준은 95% 이상”');
  });

  it('DONE 세 건이면 새 녹음 잠금, 지난 결과는 그대로', () => {
    const html = render([
      practice(1, { completedCount: 3 }),
      practice(2, { completedCount: 3, status: 'FAILED', result: null }),
      practice(3, { completedCount: 3 }),
      practice(4, { completedCount: 3 }),
    ]);
    expect(html).toContain('완료 3/3');
    expect(html).toContain('이 문장은 3번 다 연습했어요');
    expect(html).not.toContain('음성 녹음 시작');
    expect(html).toContain('4번째 녹음 결과');
  });

  it('분석 중이면 확인 중 표시, 녹음 시작은 막힘', () => {
    const html = render([practice(1, { status: 'ANALYZING', result: null })]);
    expect(html).toContain('이번 녹음을 확인하는 중이에요…');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>● 음성 녹음 시작/);
  });
});

describe('읽을 대사의 처음 값', () => {
  it('고른 목표가 없는 회차(2회차)는 메시지 글', () => {
    const html = render([], withMockScenes<ReportWithScenes>(MOCK_REPORT, 2));
    expect(html).toMatch(/<textarea[^>]*>6개월 안에 전환<\/textarea>/);
  });
});

describe('originalSegment — 원래 장면', () => {
  it('연습 결과가 없으면 리포트의 말한 문장·문장 구간', () => {
    expect(originalSegment([], REPORT, 'M1')).toEqual({
      quote: '여섯 달 안에 바꾸겠습니다',
      t0: 42.5,
      t1: 47,
    });
  });

  it('끝난 연습의 original이 null(정렬 실패)이면 리포트 값으로 채우지 않고 숨김 (C6, #337 승민 님 5)', () => {
    const done = practice(1, { result: { ...RESULT, original: null } });
    expect(originalSegment([done], REPORT, 'M1')).toBeNull();
    expect(render([done])).not.toContain('원래 장면');
  });

  it('말하지 않은 메시지(인용 없음)는 null → 칸을 숨김', () => {
    expect(originalSegment([], REPORT, 'M3')).toBeNull();
  });

  it('옛 리포트는 메시지 판정의 시각만, 끝 시각 모름', () => {
    expect(originalSegment([], MOCK_REPORT, 'M2')).toEqual({
      quote: '내부 서버에서 처리하고',
      t0: 96,
      t1: null,
    });
  });

  it('만들기 10번이면 녹음 칸 대신 잠금 문구, 끝난 결과가 없으면 아래 결과 말은 뺌 (#359)', () => {
    const failed = Array.from({ length: 10 }, (_, i) =>
      practice(i + 1, { status: 'FAILED', result: null }),
    );
    const html = render(failed);
    expect(html).toContain(
      '이 문장은 이 회차에서 더 연습할 수 없어요. 새 리허설 회차에서 다시 연습해 주세요.',
    );
    expect(html).not.toContain('아래에서 결과를 다시 볼 수 있어요');
    expect(html).not.toContain('음성 녹음 시작');
    expect(html).not.toContain('다시 녹음');
  });

  it('한도 응답은 창 밖에 남아 같은 문장을 다시 열어도 잠금, 다른 문장은 그대로 (#365 지원 님)', () => {
    // 9번 목록이 캐시된 채(다시 받기 실패) 만들기가 409 PRACTICE_TRY_LIMIT을 받아 캐시에 남은 상태
    const client = new QueryClient();
    const nine = Array.from({ length: 9 }, (_, i) =>
      practice(i + 1, { status: 'FAILED', result: null }),
    );
    client.setQueryData(queryKeys.practices(1, ATTEMPT, 'M1'), nine);
    client.setQueryData(queryKeys.practices(1, ATTEMPT, 'M2'), nine);
    client.setQueryData(queryKeys.practiceLimit(1, ATTEMPT, 'M1'), 'tries');
    const open = (messageId: string) =>
      renderToStaticMarkup(
        <QueryClientProvider client={client}>
          <PracticeDialog
            proposalId={1}
            report={REPORT}
            messageId={messageId}
            messageText="6개월 안에 전환"
            onClose={() => undefined}
          />
        </QueryClientProvider>,
      );
    const reopened = open('M1'); // 창을 닫으면 언마운트돼서 새로 그린 것과 같음
    expect(reopened).toContain('이 문장은 이 회차에서 더 연습할 수 없어요.');
    expect(reopened).not.toContain('음성 녹음 시작');
    const other = open('M2');
    expect(other).not.toContain('더 연습할 수 없어요');
    expect(other).toContain('음성 녹음 시작');
  });
});
