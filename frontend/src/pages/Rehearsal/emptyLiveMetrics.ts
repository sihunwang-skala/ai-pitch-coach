// pages/Rehearsal/emptyLiveMetrics.ts — 아직 재지 않았을 때 실시간 지표 카드에 보여 줄 다섯 줄
// TODO: 실제 값은 브라우저 감지(얼굴·소리)에서 옴 — 어떤 값을 어떻게 받을지 은주 님과 정한 뒤 연결
import type { LiveMetric } from './components/LiveMetrics';

const ROWS = [
  { key: 'speed', label: '말 빠르기', unit: '음절/분', note: '권장 260–300' },
  { key: 'gaze', label: '시선', unit: '% 정면', note: null },
  { key: 'volume', label: '목소리 크기', unit: 'dB', note: null },
  { key: 'filler', label: '채움말', unit: '회', note: null },
  { key: 'silence', label: '긴 침묵', unit: '회', note: '3초 넘게 멈춘 횟수' },
];

export const EMPTY_LIVE_METRICS: LiveMetric[] = ROWS.map((row) => ({
  ...row,
  value: null,
  ratio: 0,
  tone: 'neutral',
  status: '측정 전',
}));
