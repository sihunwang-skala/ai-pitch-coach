// pages/Report/components/KpiCards.tsx — 요약 카드 4개 (피그마 v4 ul.kpis)
// 지금 데이터로 채우는 것: 발표 시간, 범위 밖 지표. 핵심 키워드·필수 항목은 회의(안건 2·4·6) 뒤에 채움
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportHeader, ReportMetricRange } from '@/types/api';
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

// 기준 범위를 벗어난 지표 수. 칩에는 기준에서 가장 먼 지표 이름 (예 '정면 시선 외 1개')
function rangeKpi(range: ReportMetricRange): Kpi {
  const label = '범위 밖 지표';
  if (range.measuredCount === 0) {
    return { label, value: '–', chip: { tone: 'neutral', text: '측정 불가' } };
  }
  const count = range.outside.length;
  if (count === 0) {
    return { label, value: '0개', chip: { tone: 'good', text: '모두 기준 안' } };
  }
  const worst = range.outside[0].label ?? '지표';
  return {
    label,
    value: `${count}개`,
    chip: { tone: 'warn', text: count === 1 ? worst : `${worst} 외 ${count - 1}개` },
  };
}

interface KpiCardsProps {
  header: ReportHeader;
  metricRange: ReportMetricRange;
}

export function KpiCards({ header, metricRange }: KpiCardsProps) {
  const kpis: Kpi[] = [
    { label: '핵심 키워드', value: '–', chip: NOT_READY },
    { label: '필수 항목 전달', value: '–', chip: NOT_READY },
    timeKpi(header),
    rangeKpi(metricRange),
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
