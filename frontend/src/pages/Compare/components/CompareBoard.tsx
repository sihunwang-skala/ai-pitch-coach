// pages/Compare/components/CompareBoard.tsx — 회차 비교 v4 본문 (피그마 v4 '회차 비교 v2 · 빠른 비교')
// 비교할 두 회차를 고르면 아래 카드 넷이 그 두 회차로 다시 계산됨: 발표 점수 · 요약 · 발표 지표 · 질의응답 지표
import { useState } from 'react';
import type { CompareRound, CompareTargets } from '@/types/api';
import {
  fillerCompare,
  gazeCompare,
  keywordCompare,
  pairSummary,
  pickPair,
  qaCompare,
  qaUnavailableMessage,
  quickFrom,
  timeCompare,
  type QuickMode,
} from '../compareRules';
import styles from './CompareBoard.module.css';
import { DeliveryCompareCard } from './DeliveryCompareCard';
import { PairSummaryCard } from './PairSummaryCard';
import { QaCompareCard, QaCompareUnavailable } from './QaCompareCard';
import { ScoreCompareCard } from './ScoreCompareCard';

interface CompareBoardProps {
  rounds: CompareRound[]; // 회차 순, 2개 이상
  targets: CompareTargets;
}

export function CompareBoard({ rounds, targets }: CompareBoardProps) {
  // 고른 회차 (null = 기본값: 첫 회차 vs 마지막 회차). 회차가 새로 생겨도 기본값이 따라가게 번호만 들고 있음
  const [fromId, setFromId] = useState<number | null>(null);
  const [toId, setToId] = useState<number | null>(null);
  const pair = pickPair(rounds, fromId, toId);
  const { from, to } = pair;
  const qa = qaCompare(pair, targets);
  const qaNotice = qaUnavailableMessage(rounds, pair);

  function handleQuick(mode: QuickMode) {
    setFromId(quickFrom(rounds, to, mode).attemptId);
  }

  return (
    <div className={styles.board}>
      <ScoreCompareCard
        rounds={rounds}
        pair={pair}
        onChangeFrom={setFromId}
        onChangeTo={setToId}
        onQuick={handleQuick}
      />
      <PairSummaryCard
        fromNo={from.attemptNo}
        toNo={to.attemptNo}
        summary={pairSummary(pair, targets)}
      />
      <DeliveryCompareCard
        fromNo={from.attemptNo}
        toNo={to.attemptNo}
        time={timeCompare(pair, targets.presentationMinutes)}
        filler={fillerCompare(pair)}
        gaze={gazeCompare(pair, targets.gazeRatio)}
        keyword={keywordCompare(pair)}
      />
      {/* 질의응답을 비교할 수 없으면 이유를 알림 (질의응답을 한 회차가 2개 미만 · 고른 회차에 질의응답 없음) */}
      {qaNotice !== null ? (
        <QaCompareUnavailable message={qaNotice} />
      ) : (
        qa !== null && <QaCompareCard fromNo={from.attemptNo} toNo={to.attemptNo} qa={qa} />
      )}
    </div>
  );
}
