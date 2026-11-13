// pages/Compare/metricText.ts — 회차별 지표 표를 복사용 글자로 바꿈 (엑셀·메신저에 붙여 넣을 수 있게 탭으로 구분)
import type { CompareAttempt, CompareMetric } from '@/types/api';

export function formatAttemptNo(attempt: CompareAttempt): string {
  return `${attempt.attemptNo}회차`;
}

export function toMetricText(attempts: CompareAttempt[], metrics: CompareMetric[]): string {
  const header = ['지표', ...attempts.map(formatAttemptNo), '변화'];
  const rows = metrics.map((metric) => [metric.label, ...metric.values, metric.deltaText ?? '—']);
  return [header, ...rows].map((cells) => cells.join('\t')).join('\n');
}
