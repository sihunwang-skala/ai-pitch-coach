// pages/Report/components/OverallVerdict.tsx — 리포트 맨 위 '종합 평가' (12/3 멘토링: 무엇을 고칠지 직설적으로 먼저)
// 작은 박스 안에 탭 둘: '말 · 시선 · 행동' / '전략별 평가'(제안 전략에 맞춘 평가). 문장 규칙은 overallRules.ts
import { useId, useState } from 'react';
import { Tabs } from '@/components';
import { STRATEGY_META } from '@/constants/presentationStrategy';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { PresentationStrategy, ReportView } from '@/types/api';
import { deliveryVerdict, strategyVerdict, type Verdict } from '../overallRules';
import styles from './OverallVerdict.module.css';

type TabValue = 'delivery' | 'strategy';

interface OverallVerdictProps {
  report: ReportView;
  strategy: PresentationStrategy | null; // 제안 전략. 안 골랐거나 제안 정보를 아직 못 받았으면 null
  printAll?: boolean; // 내보내기(PDF·그림): 탭 대신 두 칸을 다 펼침
}

export function OverallVerdict({ report, strategy, printAll = false }: OverallVerdictProps) {
  const [tab, setTab] = useState<TabValue>('delivery');
  const titleId = useId(); // 화면과 내보내기 문서에 같이 그려져도 id가 겹치지 않게
  const delivery = deliveryVerdict(report);
  const byStrategy = strategyVerdict(report, strategy);
  const strategyLabel = strategy === null ? null : STRATEGY_META[strategy].label;

  const tabs = [
    { value: 'delivery', label: '말 · 시선 · 행동' },
    {
      value: 'strategy',
      label: strategyLabel === null ? '전략별 평가' : `전략별 · ${strategyLabel}`,
    },
  ];

  const strategyBody =
    byStrategy === null ? (
      <p className={styles.empty}>
        제안 전략을 아직 고르지 않았어요. 제안 정보 수정에서 전략을 고르면 그 발표에 맞춰 평가해요.
      </p>
    ) : (
      <VerdictBody verdict={byStrategy} />
    );

  return (
    <section className={styles.box} aria-labelledby={titleId}>
      <header className={styles.head}>
        <h2 id={titleId} className={styles.title}>
          종합 평가
        </h2>
        {!printAll && (
          <Tabs items={tabs} value={tab} onChange={(value) => setTab(value as TabValue)} />
        )}
      </header>
      {printAll ? (
        <>
          <h3 className={styles.subTitle}>말 · 시선 · 행동</h3>
          <VerdictBody verdict={delivery} />
          <h3 className={styles.subTitle}>{tabs[1].label}</h3>
          {strategyBody}
        </>
      ) : tab === 'delivery' ? (
        <VerdictBody verdict={delivery} />
      ) : (
        strategyBody
      )}
    </section>
  );
}

function VerdictBody({ verdict }: { verdict: Verdict }) {
  return (
    <div className={styles.body}>
      <p className={styles.headline}>{verdict.headline}</p>
      <ul className={styles.lines}>
        {verdict.lines.map((line) => (
          <li key={line.key} className={styles.line}>
            <span className={`${shared.chip} ${shared[line.tone]} ${styles.tag}`}>{line.tag}</span>
            <span className={styles.lineBody}>
              <span className={styles.text}>{line.text}</span>
              {line.fix !== null && <span className={styles.fix}>→ {line.fix}</span>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
