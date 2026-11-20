// pages/Report/components/KpiCards.tsx — 요약 카드 4개 (피그마 v4 ul.kpis)
// 지금 데이터로 채울 수 있는 건 "발표 시간"뿐. 나머지는 회의(핵심 키워드·필수 항목·지표 범위) 뒤에 채움
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportHeader } from '@/types/api';
import { formatClock, formatDuration } from '@/utils/duration';
import styles from '../ReportPage.module.css';

interface Chip {
  tone: 'good' | 'warn' | 'bad' | 'neutral';
  text: string;
}

interface Kpi {
  label: string;
  value: string;
  chip: Chip;
}

const NOT_READY: Chip = { tone: 'neutral', text: '준비 중' };

// 실제 발표 시간 vs 제안에 정한 제한 시간
function timeKpi(header: ReportHeader): Kpi {
  if (header.durationSec === null) return { label: '발표 시간', value: '–', chip: NOT_READY };
  const spentSec = Math.round(header.durationSec);
  const value = formatClock(spentSec);
  if (header.presentationMinutes === null) {
    return { label: '발표 시간', value, chip: { tone: 'neutral', text: '제한 시간 없음' } };
  }
  const overSec = spentSec - header.presentationMinutes * 60;
  if (overSec > 0)
    return {
      label: '발표 시간',
      value,
      chip: { tone: 'bad', text: `${formatDuration(overSec)} 초과` },
    };
  if (overSec === 0) return { label: '발표 시간', value, chip: { tone: 'good', text: '딱 맞음' } };
  return {
    label: '발표 시간',
    value,
    chip: { tone: 'good', text: `${formatDuration(-overSec)} 남음` },
  };
}

interface KpiCardsProps {
  header: ReportHeader;
}

export function KpiCards({ header }: KpiCardsProps) {
  const kpis: Kpi[] = [
    { label: '핵심 키워드', value: '–', chip: NOT_READY },
    { label: '필수 항목 전달', value: '–', chip: NOT_READY },
    timeKpi(header),
    { label: '범위 밖 지표', value: '–', chip: NOT_READY },
  ];

  return (
    <ul className={styles.kpis}>
      {kpis.map((kpi) => (
        <li key={kpi.label} className={`${styles.card} ${styles.kpi}`}>
          <span className={styles.kpiLabel}>{kpi.label}</span>
          <strong className={styles.kpiValue}>{kpi.value}</strong>
          <span className={`${shared.chip} ${shared[kpi.chip.tone]}`}>{kpi.chip.text}</span>
        </li>
      ))}
    </ul>
  );
}
