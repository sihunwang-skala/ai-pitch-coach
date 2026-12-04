// 회차 비교 v4 규칙: 두 회차 고르기, 변화 칩, 목표 판정, 요약 (값은 피그마 예시와 같은 mocks/compare.ts)
import { describe, expect, it } from 'vitest';
import { MOCK_COMPARE } from '@/mocks/compare';
import type { CompareRound, CompareTargets } from '@/types/api';
import {
  activeQuick,
  labelSide,
  labelsOverlap,
  bestRound,
  canCompareQa,
  qaUnavailableMessage,
  fillerCompare,
  formatMinSec,
  gazeCompare,
  itemScoreRows,
  keywordCompare,
  missedKeywordText,
  pairSummary,
  pickPair,
  qaCompare,
  quickFrom,
  scoreBasisChanged,
  scoreDelta,
  scoreSegments,
  scoreTicks,
  singleTiles,
  timeCompare,
  timePosition,
} from './compareRules';

const rounds = MOCK_COMPARE.rounds as CompareRound[];
const targets = MOCK_COMPARE.targets as CompareTargets;
const [first, second, third] = rounds;
const firstVsLast = { from: first, to: third };
const previousVsLast = { from: second, to: third };

describe('pickPair', () => {
  it('고른 게 없으면 첫 회차와 마지막 회차', () => {
    expect(pickPair(rounds, null, null)).toEqual(firstVsLast);
  });

  it('고른 회차를 그대로 씀', () => {
    expect(pickPair(rounds, 2, 3)).toEqual(previousVsLast);
  });

  it('앞 회차가 뒤 회차보다 뒤면 뒤 회차의 직전 회차로 맞춤', () => {
    expect(pickPair(rounds, 3, 2)).toEqual({ from: first, to: second });
  });

  it('뒤 회차로 첫 회차를 고를 수는 없음 (마지막 회차로)', () => {
    expect(pickPair(rounds, null, 1).to).toBe(third);
  });
});

describe('빠른 비교', () => {
  it('첫 회차와 / 직전 회차와', () => {
    expect(quickFrom(rounds, third, 'FIRST')).toBe(first);
    expect(quickFrom(rounds, third, 'PREVIOUS')).toBe(second);
  });

  it('지금 두 회차가 어느 쪽인지', () => {
    expect(activeQuick(rounds, firstVsLast)).toBe('FIRST');
    expect(activeQuick(rounds, previousVsLast)).toBe('PREVIOUS');
    expect(activeQuick([...rounds, { ...third, attemptId: 4 }], previousVsLast)).toBe('PREVIOUS');
  });

  it('회차가 2개면 첫 회차가 곧 직전 회차 → 첫 회차와', () => {
    expect(activeQuick([first, second], { from: first, to: second })).toBe('FIRST');
  });
});

describe('발표 점수', () => {
  it('점수 차이 칩', () => {
    expect(scoreDelta(firstVsLast)).toEqual({ text: '+9점', tone: 'good' });
    expect(scoreDelta({ from: third, to: first })).toEqual({ text: '−9점', tone: 'bad' });
    expect(scoreDelta({ from: first, to: first })).toEqual({ text: '변화 없음', tone: 'same' });
    expect(scoreDelta({ from: { ...first, total100: null }, to: third })).toBeNull();
  });

  it('항목 점수 줄', () => {
    expect(itemScoreRows(firstVsLast)[0]).toEqual({
      key: 'delivery',
      label: '전달력',
      from: 66,
      to: 74,
      delta: { text: '+8', tone: 'good' },
    });
  });

  it('세로 눈금은 10점 단위로 감쌈', () => {
    expect(scoreTicks(rounds)).toEqual([80, 70, 60]);
    expect(scoreTicks([{ ...first, total100: 70 }])).toEqual([80, 75, 70]);
    expect(scoreTicks([{ ...first, total100: null }])).toEqual([100, 50, 0]);
  });

  it('가장 높은 점수의 회차', () => {
    expect(bestRound(rounds)).toBe(third);
    expect(bestRound([{ ...first, total100: null }])).toBeNull();
  });

  it('채점 버전이 다르거나 없으면 점수 차이와 최고점을 판단하지 않음', () => {
    const updated = { ...third, rubricVersion: '1.1+msg' };
    const pair = { from: first, to: updated };
    expect(scoreDelta(pair)).toBeNull();
    expect(itemScoreRows(pair)[0]).toMatchObject({ from: 66, to: 74, delta: null });
    expect(bestRound([first, updated])).toBeNull();
    expect(scoreDelta({ from: { ...first, rubricVersion: null }, to: updated })).toBeNull();
    // 차이 칩 대신 '채점 기준 다름'을 붙일 자리 (#420 지원 님)
    expect(scoreBasisChanged(pair)).toBe(true);
    expect(scoreBasisChanged(firstVsLast)).toBe(false);
    expect(scoreBasisChanged({ from: { ...first, total100: null }, to: updated })).toBe(false);
    // 선은 끊지 않고, 기준이 바뀌는 곳만 점선 토막
    expect(scoreSegments([first, second, updated, { ...updated, total100: 80 }])).toEqual([
      {
        comparable: true,
        points: [
          { index: 0, score: 69 },
          { index: 1, score: 74 },
        ],
      },
      {
        comparable: false,
        points: [
          { index: 1, score: 74 },
          { index: 2, score: 78 },
        ],
      },
      {
        comparable: true,
        points: [
          { index: 2, score: 78 },
          { index: 3, score: 80 },
        ],
      },
    ]);
  });

  it('같은 채점 버전이라도 총점 항목이 다르면 총점만 따로 표시함', () => {
    const partial = { ...third, totalItems: ['speech_rate', 'delivery'] };
    const pair = { from: first, to: partial };
    expect(scoreDelta(pair)).toBeNull();
    expect(itemScoreRows(pair)[0].delta).toEqual({ text: '+8', tone: 'good' });
    expect(bestRound([first, partial])).toBeNull();
    expect(scoreSegments([first, partial])).toEqual([
      {
        comparable: false,
        points: [
          { index: 0, score: 69 },
          { index: 1, score: third.total100 },
        ],
      },
    ]);
  });
});

describe('scoreSegments', () => {
  it('점수 없는 회차는 건너뛰고 앞뒤 점을 바로 이음', () => {
    const middleMissing = [first, { ...second, total100: null }, third];
    expect(scoreSegments(middleMissing)).toEqual([
      {
        comparable: true,
        points: [
          { index: 0, score: 69 },
          { index: 2, score: third.total100 },
        ],
      },
    ]);
  });

  it('점수가 하나뿐이면 선이 없음', () => {
    expect(scoreSegments([first])).toEqual([]);
  });
});

describe('발표 시간', () => {
  it('분:초', () => {
    expect(formatMinSec(1120)).toBe('18:40');
    expect(formatMinSec(65)).toBe('1:05');
  });

  it('막대 위 자리: 제한 시간이 37.5%, 5분 넘으면 끝', () => {
    expect(timePosition(900, 15)).toBe(37.5);
    expect(timePosition(450, 15)).toBe(18.75);
    expect(timePosition(1200, 15)).toBe(100);
    expect(timePosition(3000, 15)).toBe(100);
  });

  it('넘은 시간이 줄면 좋아진 것, 아직 넘으면 얼마나 긴지', () => {
    expect(timeCompare(firstVsLast, 15)).toMatchObject({
      fromText: '18:40',
      toText: '16:20',
      delta: { text: '−2:20', tone: 'good' },
      toOver: true,
      status: { text: '15분보다 1:20 김', tone: 'bad' },
    });
  });

  it('제한 안이면 이내, 제한 시간이 없으면 자리·판정 없음', () => {
    expect(timeCompare(firstVsLast, 20)?.status).toEqual({ text: '20분 이내', tone: 'done' });
    expect(timeCompare(firstVsLast, 20)?.delta?.tone).toBe('same');
    expect(timeCompare(firstVsLast, null)).toMatchObject({ fromAt: null, status: null });
  });

  it('한 회차만 못 쟀으면 칸은 남기고 그 회차는 – (점은 잰 회차만), 칩 없음', () => {
    expect(timeCompare({ from: { ...first, durationSec: null }, to: third }, 15)).toMatchObject({
      fromText: '–',
      toText: '16:20',
      fromAt: null,
      delta: null,
      status: null,
    });
    const none = { from: { ...first, durationSec: null }, to: { ...third, durationSec: null } };
    expect(timeCompare(none, 15)).toBeNull();
  });
});

describe('군말 · 시선 · 키워드', () => {
  it('군말: 줄면 좋아진 것, 막대는 가장 많은 횟수가 100', () => {
    const filler = fillerCompare(firstVsLast);
    expect(filler?.delta).toEqual({ text: '−17회', tone: 'good' });
    expect(filler?.words[0]).toMatchObject({ word: '어', from: 12, to: 5, fromWidth: 100 });
    expect(filler?.words).toHaveLength(3);
  });

  it('시선: 목표를 넘으면 달성, 모자라면 목표까지', () => {
    expect(gazeCompare(firstVsLast, 0.6)).toEqual({
      from: 55,
      to: 68,
      delta: { text: '+13%p', tone: 'good' },
      targetText: '목표 60% 이상',
      goal: { text: '달성', tone: 'done' },
    });
    expect(gazeCompare(firstVsLast, 0.8)?.goal).toEqual({ text: '목표까지 12%p', tone: 'bad' });
  });

  it('시선: 한 회차만 못 쟀으면 칸은 남고 변화·목표 칩 없음, 둘 다 못 쟀으면 칸을 뺌', () => {
    expect(gazeCompare({ from: { ...first, gazeRatio: null }, to: third }, 0.6)).toEqual({
      from: null,
      to: 68,
      delta: null,
      targetText: '목표 60% 이상',
      goal: null,
    });
    const none = { from: { ...first, gazeRatio: null }, to: { ...third, gazeRatio: null } };
    expect(gazeCompare(none, 0.6)).toBeNull();
  });

  it('군말: 한 회차만 못 쟀으면 그 회차는 null(–회), 변화 칩 없음', () => {
    const filler = fillerCompare({ from: first, to: { ...third, fillerCount: null } });
    expect(filler).toMatchObject({ from: 31, to: null, delta: null });
    expect(filler?.words[0]).toMatchObject({ word: '어', from: 12, to: null, toWidth: 0 });
  });

  it('키워드: 전달한 수와 빠뜨린 키워드', () => {
    const keyword = keywordCompare(firstVsLast);
    expect(keyword).toMatchObject({ fromText: '3/5', toText: '4/5' });
    expect(keyword?.delta).toEqual({ text: '+1개', tone: 'good' });
    expect(keyword?.missed).toEqual(['보안 인증(ISMS-P) 확보']);
    expect(keywordCompare(previousVsLast)?.delta?.text).toBe('변화 없음');
    expect(keywordCompare({ from: { ...first, keywords: null }, to: third })).toMatchObject({
      fromText: '–',
      toText: '4/5',
      delta: null,
    });
    const none = { from: { ...first, keywords: null }, to: { ...third, keywords: null } };
    expect(keywordCompare(none)).toBeNull();
  });

  it('빠뜨린 키워드 칩 글자', () => {
    expect(missedKeywordText(['무중단 전환'])).toBe('무중단 전환 빠짐');
    expect(missedKeywordText(['a', 'b'])).toBe('2개 빠짐');
  });
});

describe('질의응답 지표', () => {
  it('비율과 목표까지 남은 %p', () => {
    const qa = qaCompare(firstVsLast, targets);
    expect(qa?.questionText).toBe('질문 수 14 → 18개');
    expect(qa?.tiles.map((tile) => [tile.from.percent, tile.to.percent, tile.delta?.text])).toEqual(
      [
        [33, 64, '+31%p'],
        [29, 11, '−18%p'],
      ],
    );
    expect(qa?.tiles.map((tile) => tile.goal?.text)).toEqual(['목표까지 6%p', '목표까지 1%p']);
    expect(qa?.tiles[0]).toMatchObject({ targetText: '목표 70% 이상', delta: { tone: 'good' } });
    expect(qa?.tiles[1]).toMatchObject({ targetText: '목표 10% 이하', delta: { tone: 'good' } });
  });

  it('받은 꼬리질문이 없는 회차는 0%가 아니라 비율 없음 — 차이·목표 판정도 없음', () => {
    const noFollowup = { ...first, qa: { ...first.qa!, followupReceived: 0, followupHandled: 0 } };
    const tile = qaCompare({ from: first, to: noFollowup }, targets)?.tiles[0];
    expect(tile).toMatchObject({ to: { percent: null, fraction: '0/0' }, delta: null, goal: null });
    expect(
      pairSummary({ from: noFollowup, to: third }, targets).improved.map((row) => row.key),
    ).not.toContain('FOLLOWUP');
  });

  it('질의응답 리포트가 있는 회차가 2개 이상이어야 비교할 수 있음', () => {
    expect(canCompareQa(rounds)).toBe(true);
    const onlyOne = [first, { ...second, qa: null }, { ...third, qa: null }];
    expect(canCompareQa(onlyOne)).toBe(false);
    expect(canCompareQa(rounds.map((round) => ({ ...round, qa: null })))).toBe(false);
    expect(canCompareQa([first, { ...second, qa: null }, third])).toBe(true);
  });

  it('비교할 수 없을 때 안내 — 회차 기준 문구, 고른 회차에 질의응답이 없으면 그 회차 (#316 승민 님·은주 님)', () => {
    const onlyOne = [first, { ...second, qa: null }, { ...third, qa: null }];
    expect(qaUnavailableMessage(onlyOne, { from: first, to: onlyOne[2] })).toContain(
      '리허설 두 회차 이상에서 질의응답을 해야',
    );
    const noSecond = { ...second, qa: null };
    expect(qaUnavailableMessage([first, noSecond, third], { from: noSecond, to: third })).toBe(
      `${second.attemptNo}회차는 질의응답을 하지 않았어요. 질의응답을 한 두 회차를 고르면 비교할 수 있어요`,
    );
    expect(qaUnavailableMessage(rounds, { from: first, to: third })).toBeNull();
  });

  it('한 회차라도 질의응답 연습이 없으면 비교하지 않음', () => {
    expect(qaCompare({ from: { ...first, qa: null }, to: third }, targets)).toBeNull();
  });
});

describe('pairSummary', () => {
  it('많이 좋아진 것부터 3개, 목표 밖은 발표 지표 중 남은 것', () => {
    const summary = pairSummary(firstVsLast, targets);
    expect(summary.improved.map((row) => [row.label, row.chip])).toEqual([
      ['군말', '−55%'],
      ['꼬리질문 받아낸 비율', '+31%p'],
      ['답 못한 비율', '−18%p'],
    ]);
    expect(summary.offTarget.map((row) => [row.label, row.fromText, row.toText, row.chip])).toEqual(
      [
        ['발표 시간', '18:40', '16:20', '15분 초과'],
        ['핵심 키워드', '3/5', '4/5', '보안 인증(ISMS-P) 확보 빠짐'],
      ],
    );
  });

  it('직전 회차와 비교', () => {
    expect(pairSummary(previousVsLast, targets).improved.map((row) => row.chip)).toEqual([
      '−36%',
      '+14%p',
      '−8%p',
    ]);
  });

  it('나빠진 것은 좋아진 항목에 넣지 않음', () => {
    expect(pairSummary({ from: third, to: first }, targets).improved).toEqual([]);
  });

  it('한 회차라도 못 잰 지표는 요약에서 뺌', () => {
    const missing = { ...first, durationSec: null, fillerCount: null, keywords: null };
    const summary = pairSummary({ from: missing, to: third }, targets);
    expect(summary.improved.map((row) => row.key)).toEqual(['FOLLOWUP', 'UNANSWERED', 'GAZE']);
    expect(summary.offTarget).toEqual([]);
  });
});

describe('singleTiles', () => {
  it('1회차 결과: 목표 밖인 칸만 빨간 칩', () => {
    expect(singleTiles(first, targets).map((tile) => [tile.value, tile.unit, tile.warn])).toEqual([
      ['69', '/ 100', null],
      ['18:40', null, '15분 3:40 초과'],
      ['31', '회', '목표 밖'],
      ['55', '%', '목표 60% 이상'],
      ['3', '/ 5', '2개 빠짐'],
    ]);
  });

  it('측정 못 한 값은 –', () => {
    const empty = { ...first, total100: null, durationSec: null, gazeRatio: null, keywords: null };
    expect(singleTiles(empty, targets).map((tile) => tile.value)).toEqual([
      '–',
      '–',
      '31',
      '–',
      '–',
    ]);
  });
});

describe('labelSide — 발표 시간 막대 글자 자리', () => {
  it('멀면 왼쪽 점은 가운데, 오른쪽 점은 점에서 시작', () => {
    expect(labelSide(30, 70)).toBe('center');
    expect(labelSide(70, 30)).toBe('start');
  });

  it('가까우면(6:44 · 6:47) 왼쪽 점 글자는 점 왼쪽, 오른쪽 점 글자는 점 오른쪽으로 나눔', () => {
    expect(labelSide(44.8, 45.2)).toBe('end');
    expect(labelSide(45.2, 44.8)).toBe('start');
  });

  it('가까운데 왼쪽 끝이면 왼쪽 점 글자를 점 왼쪽으로 못 붙임', () => {
    expect(labelSide(5, 8)).toBe('start');
  });

  it('멀어도 왼쪽 점이 왼쪽 끝이면 가운데 대신 점에서 시작 (칸 밖으로 안 나가게)', () => {
    expect(labelSide(5, 60)).toBe('start');
    expect(labelSide(20, 60)).toBe('center');
  });

  it('다른 회차를 못 쟀으면 점 하나 — 가운데, 양끝에서는 칸 안쪽으로', () => {
    expect(labelSide(40, null)).toBe('center');
    expect(labelSide(5, null)).toBe('start');
    expect(labelSide(95, null)).toBe('end');
  });
});

describe('labelsOverlap — 양끝에 몰린 두 점 (#320 승민 님)', () => {
  it('오른쪽 끝(90·93), 왼쪽 끝(5·8), 같은 자리는 겹침 → 앞 회차 글자를 올림', () => {
    expect(labelsOverlap(90, 93)).toBe(true);
    expect(labelsOverlap(5, 8)).toBe(true);
    expect(labelsOverlap(50, 50)).toBe(true);
    // 제한 10분 · 1회차 14:00 · 2회차 14:30 → 87.5 · 93.75, 둘 다 5분 넘게 초과 → 100 · 100
    expect(labelsOverlap(87.5, 93.75)).toBe(true);
    expect(labelsOverlap(100, 100)).toBe(true);
  });

  it('가운데에서 가까워도 올림 — 양옆으로 나눠도 글자가 점 쪽으로 들어와 겹침, 멀면 안 겹침', () => {
    expect(labelsOverlap(44.8, 45.2)).toBe(true);
    expect(labelsOverlap(40, 50)).toBe(true);
    expect(labelsOverlap(30, 70)).toBe(false);
  });
});
