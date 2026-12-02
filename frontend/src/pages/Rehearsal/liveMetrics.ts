// pages/Rehearsal/liveMetrics.ts — 실시간 발표 오른쪽 '실시간 지표' 카드 다섯 줄을 만듦 (#15)
// 값은 브라우저에서 잰 것: 말 빠르기·목소리 크기·긴 침묵은 마이크 소리(lib/liveMetrics/audioMeter),
// 시선은 카메라 감지 장면(lib/liveMetrics/gaze), 채움말은 받아쓰기 조각 응답의 단어(lib/liveMetrics/words)
// 녹화 중 보여 주기용 어림값이라 리포트 점수와 다를 수 있음. 칩 기준은 rubric.json 숫자를 빌려 씀
import type { LiveAudioSnapshot } from '@/lib/liveCaption/liveCapture';
import type { LiveMetric, MetricTone } from './components/LiveMetrics';

const ROWS = [
  { key: 'speed', label: '말 빠르기', unit: '음절/분', note: '권장 260–350' },
  { key: 'gaze', label: '시선', unit: '% 정면', note: null },
  { key: 'volume', label: '목소리 크기', unit: null, note: '평소 대비' }, // 숫자(dBFS, 음수)는 낯설어서 칩·막대만
  { key: 'filler', label: '채움말', unit: '회', note: null },
  { key: 'silence', label: '긴 침묵', unit: '회', note: '3.5초 넘게 멈춘 횟수' },
] as const;

type MetricKey = (typeof ROWS)[number]['key'];

export const EMPTY_LIVE_METRICS: LiveMetric[] = ROWS.map((row) => ({
  ...row,
  value: null,
  ratio: 0,
  tone: 'neutral',
  status: '측정 전',
}));

export interface LiveMetricsInput {
  audio: LiveAudioSnapshot | null; // 소리를 못 잡으면 null
  gazeShare: number | null; // 최근 장면 중 청중을 본 비율 0~1
}

const SPEED_GOOD: [number, number] = [260, 350]; // rubric speech_rate 이상 범위 (리포트 5점과 같게)
const SPEED_FULL = 450; // 막대가 꽉 차는 빠르기 (rubric 구간 지적 '빨라요' 450)
const GAZE_GOOD = 0.85; // rubric 시선 5점 0.85
const GAZE_LOW = 0.5; // rubric 시선 1점 0.5
const VOLUME_DROP_DB = 8; // 평소보다 이만큼 작으면 '작아졌어요' (rubric 실시간 알림 louder 8dB)
const VOLUME_RANGE: [number, number] = [-60, -10]; // 평소 크기를 잡기 전 막대 0~1에 맞추는 dBFS 범위 [설계값]
const VOLUME_BAR_DB = 16; // 평소 크기를 잡은 뒤: 막대 가운데가 평소, 위아래 16dB에서 끝 [설계값]
const FILLER_GOOD_PER_MIN = 2; // rubric 군말 5점 분당 2회
const FILLER_FULL_PER_MIN = 12; // rubric 군말 1점 분당 12회
const SILENCE_MANY = 3; // 이만큼부터 '조금 많아요' [설계값]
const SILENCE_FULL = 5; // 막대가 꽉 차는 횟수 [설계값]

const clamp01 = (value: number) => Math.min(1, Math.max(0, value));

type Reading = Pick<LiveMetric, 'value' | 'ratio' | 'tone' | 'status'>;
const reading = (value: number, ratio: number, tone: MetricTone, status: string): Reading => ({
  value,
  ratio: clamp01(ratio),
  tone,
  status,
});
const WAITING: Reading = { value: null, ratio: 0, tone: 'neutral', status: '재는 중' };

function readSpeed(spm: number | null): Reading {
  if (spm === null) return WAITING;
  const ratio = spm / SPEED_FULL;
  if (spm > SPEED_GOOD[1]) return reading(spm, ratio, 'warn', '조금 빨라요');
  if (spm < SPEED_GOOD[0]) return reading(spm, ratio, 'warn', '조금 느려요');
  return reading(spm, ratio, 'good', '알맞아요');
}

function readGaze(share: number | null): Reading {
  if (share === null) return WAITING;
  const value = Math.round(share * 100);
  if (share >= GAZE_GOOD) return reading(value, share, 'good', '좋아요');
  if (share >= GAZE_LOW) return reading(value, share, 'neutral', '보통이에요');
  return reading(value, share, 'warn', '자주 벗어나요');
}

// 숫자는 안 보이고(value null) 평소 대비 칩과 막대만
function readVolume(db: number | null, baselineDb: number | null): Reading {
  if (db === null) return WAITING;
  if (baselineDb === null) {
    const ratio = (db - VOLUME_RANGE[0]) / (VOLUME_RANGE[1] - VOLUME_RANGE[0]);
    return { value: null, ratio: clamp01(ratio), tone: 'neutral', status: '재는 중' };
  }
  const ratio = clamp01(0.5 + (db - baselineDb) / (2 * VOLUME_BAR_DB));
  if (db < baselineDb - VOLUME_DROP_DB) {
    return { value: null, ratio, tone: 'warn', status: '작아졌어요' };
  }
  if (db > baselineDb + VOLUME_DROP_DB) {
    return { value: null, ratio, tone: 'neutral', status: '커졌어요' };
  }
  return { value: null, ratio, tone: 'good', status: '그대로예요' };
}

// 분당 횟수는 받아 적은 끝 초로 나눔 (지금 녹화 시간으로 나누면 아직 안 받아 적은 15~30초까지 들어가 낮게 나옴)
function readFillers(fillers: number | null, transcribedSec: number | null): Reading {
  if (fillers === null) return WAITING;
  // 녹화 첫 1분은 1분으로 보고 나눔 (처음 몇 초에 한 번 나왔다고 분당 값이 크게 튀지 않게)
  const perMin = fillers / Math.max(1, (transcribedSec ?? 0) / 60);
  const ratio = perMin / FILLER_FULL_PER_MIN;
  if (perMin > FILLER_GOOD_PER_MIN) return reading(fillers, ratio, 'warn', '조금 많아요');
  return reading(fillers, ratio, 'good', fillers === 0 ? '없어요' : '좋아요');
}

function readSilences(count: number, hasSpoken: boolean): Reading {
  if (!hasSpoken) return WAITING;
  const ratio = count / SILENCE_FULL;
  if (count >= SILENCE_MANY) return reading(count, ratio, 'warn', '조금 많아요');
  return reading(count, ratio, 'good', count === 0 ? '없어요' : '괜찮아요');
}

export function buildLiveMetrics({ audio, gazeShare }: LiveMetricsInput): LiveMetric[] {
  const readings: Record<MetricKey, Reading> = {
    speed: readSpeed(audio?.spm ?? null),
    gaze: readGaze(gazeShare),
    volume: readVolume(audio?.db ?? null, audio?.baselineDb ?? null),
    filler: readFillers(audio?.fillers ?? null, audio?.transcribedSec ?? null),
    silence: audio === null ? WAITING : readSilences(audio.longSilences, audio.hasSpoken),
  };
  return ROWS.map((row) => ({ ...row, ...readings[row.key] }));
}
