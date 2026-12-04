// src/mocks/attempts.ts — 회차 만들기·분석 시작·상태 확인·리포트 응답 예시 (백엔드 API가 생기기 전까지 사용)
// 상태가 실제처럼 바뀌도록 메모리에 회차를 들고 있음: 만들기 UPLOADING → 분석 시작 ANALYZING
// → 상태 확인마다 단계가 QUEUED → TRANSCRIBING → MEASURING → REPORTING → 5번째에 DONE
// (실제 서버처럼 stage는 상태 확인에서만 옴. 만들기·분석 시작 응답은 null)
import { ApiError } from '@/api/client';
import { withMockScenes } from './reportScenes';
import type {
  AnalysisStage,
  AttemptImportResponse,
  AttemptStatusResponse,
  AttemptSummary,
  ImportCandidate,
  ReportRangeMetric,
  ReportScorePoint,
  ReportSlideSpan,
  ReportSlideTimeline,
  ReportView,
  VideoSource,
} from '@/types/api';

const STAGES_WHILE_POLLING: AnalysisStage[] = ['QUEUED', 'TRANSCRIBING', 'MEASURING', 'REPORTING'];
const POLLS_UNTIL_DONE = STAGES_WHILE_POLLING.length + 1; // 상태를 몇 번 물으면 끝나는지 (5초 간격이면 약 20초)

interface MockAttempt {
  proposalId?: number;
  savedVideoId?: number;
  status: AttemptStatusResponse;
  polls: number;
  videoSource: VideoSource; // 회차 목록에 그대로 나옴
  rehearsedAt: string; // 만든 시각 (서버처럼 한국 시간, 'Z' 없이)
}

// 지금 시각을 서버 LocalDateTime 모양으로 (예 '2026-11-20T11:05:00')
function nowLocal(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
}

const attempts = new Map<number, MockAttempt>();
let nextAttemptId = 100;
let nextAttemptNo = 4; // 예시 제안에 이미 1~3회차가 있다고 가정

function delay<T>(value: T, ms = 300): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms));
}

function findAttempt(attemptId: number): MockAttempt {
  const found = attempts.get(attemptId);
  if (found !== undefined) return found;
  // 새로고침 등으로 메모리에 없으면 이미 끝난 회차로 봄
  const restored: MockAttempt = {
    status: { attemptId, attemptNo: 3, status: 'DONE', failReason: null, stage: null },
    polls: POLLS_UNTIL_DONE,
    videoSource: 'UPLOAD',
    rehearsedAt: nowLocal(),
  };
  attempts.set(attemptId, restored);
  return restored;
}

export function mockCreateAttempt(
  videoSource: VideoSource,
  proposalId?: number,
): Promise<AttemptStatusResponse> {
  const attemptId = nextAttemptId++;
  const status: AttemptStatusResponse = {
    attemptId,
    attemptNo: nextAttemptNo++,
    status: 'UPLOADING',
    failReason: null,
    stage: null,
  };
  attempts.set(attemptId, { status, proposalId, polls: 0, videoSource, rehearsedAt: nowLocal() });
  return delay({ ...status });
}

export function mockSaveRecording(
  attemptId: number,
  videoId: number,
): Promise<AttemptStatusResponse> {
  const attempt = findAttempt(attemptId);
  attempt.savedVideoId = videoId;
  return delay({ ...attempt.status });
}

export function mockStartAnalysis(attemptId: number): Promise<AttemptStatusResponse> {
  const attempt = findAttempt(attemptId);
  delete attempt.savedVideoId;
  attempt.status = { ...attempt.status, status: 'ANALYZING', stage: null };
  attempt.polls = 0;
  return delay({ ...attempt.status });
}

export function mockGetAttemptStatus(attemptId: number): Promise<AttemptStatusResponse> {
  const attempt = findAttempt(attemptId);
  if (attempt.status.status === 'ANALYZING') {
    attempt.polls += 1;
    attempt.status =
      attempt.polls >= POLLS_UNTIL_DONE
        ? { ...attempt.status, status: 'DONE', stage: null }
        : { ...attempt.status, stage: STAGES_WHILE_POLLING[attempt.polls - 1] ?? null };
  }
  return delay({ ...attempt.status });
}

// 회차 목록 예시: 1~3회차는 끝난 회차(가져옴·감지 없이 올린 파일·녹화), 그 뒤로 이 탭에서 만든 회차
const MOCK_FINISHED_ATTEMPTS: AttemptSummary[] = [
  {
    attemptId: 1,
    attemptNo: 1,
    status: 'DONE',
    failReason: null,
    videoSource: 'ENGINE',
    rehearsedAt: '2026-11-12T14:07:00',
    durationSec: 312.5,
    totalScore: 3.4,
    rubricVersion: '0.8',
    totalItems: ['speech_rate', 'delivery', 'confidence', 'tone_manner'],
  },
  {
    attemptId: 2,
    attemptNo: 2,
    status: 'DONE',
    failReason: null,
    videoSource: 'UPLOAD',
    rehearsedAt: '2026-11-15T10:30:00',
    durationSec: 287.0,
    totalScore: 3.2,
    rubricVersion: '0.8',
    totalItems: ['speech_rate', 'delivery'], // 감지 없이 올린 파일 → 총점 항목이 2개뿐이라 1회차와 총점을 잇지 않음
  },
  {
    attemptId: 3,
    attemptNo: 3,
    status: 'DONE',
    failReason: null,
    videoSource: 'RECORDING',
    rehearsedAt: '2026-11-18T19:12:00',
    durationSec: 296.4,
    totalScore: 3.9,
    rubricVersion: '0.8',
    totalItems: ['speech_rate', 'delivery', 'confidence', 'tone_manner'],
  },
];

// 1~3번 제안은 예시 회차(끝난 발표 3개)가 있고, 그 밖(4번 · 새로 만든 제안)은 없음 → 질의응답 연습 잠김 화면을 볼 수 있음
// 새로 만든 회차는 해당 제안의 목록에서만 보인다.
export function mockGetAttempts(proposalId: number): Promise<AttemptSummary[]> {
  const finished = proposalId <= 3 ? MOCK_FINISHED_ATTEMPTS : [];
  const created: AttemptSummary[] = [...attempts.values()]
    .filter((attempt) => attempt.proposalId === undefined || attempt.proposalId === proposalId)
    .filter(({ status }) => status.attemptNo > MOCK_FINISHED_ATTEMPTS.length) // 예시 1~3회차와 겹치지 않게
    .map(({ status, videoSource, rehearsedAt, savedVideoId }) => ({
      savedVideoId,
      attemptId: status.attemptId,
      attemptNo: status.attemptNo,
      status: status.status,
      failReason: status.failReason,
      videoSource,
      rehearsedAt,
      durationSec: null,
      totalScore: null,
      rubricVersion: null,
      totalItems: [],
    }));
  return delay([...finished, ...created].sort((a, b) => a.attemptNo - b.attemptNo));
}

// 회차 취소 — 업로드 중·실패한 회차만 지울 수 있음 (서버는 그 외 409)
export function mockCancelAttempt(attemptId: number): Promise<void> {
  const attempt = attempts.get(attemptId);
  if (
    attempt !== undefined &&
    (attempt.status.status === 'UPLOADING' || attempt.status.status === 'FAILED')
  ) {
    attempts.delete(attemptId);
    if (attempt.status.attemptNo === nextAttemptNo - 1) nextAttemptNo -= 1; // 마지막 회차를 지우면 번호를 다시 씀
  }
  return delay(undefined);
}

// 회차별 종합 점수 예시 — 화면은 바로 앞 회차와의 차이(▲ 5점 2회차보다)만 씀 (지금 회차 점은 mockGetReport가 붙임)
const MOCK_SCORE_HISTORY: ReportScorePoint[] = [
  { attemptId: 1, attemptNo: 1, total100: 69 },
  { attemptId: 2, attemptNo: 2, total100: 74 },
];

export function mockGetReport(attemptId: number): Promise<ReportView> {
  // 서버처럼 리포트가 없는 회차는 409 — 분석 중이면 리포트 화면이 '리포트 만드는 중'을 보여 줌
  const created = attempts.get(attemptId)?.status.status;
  if (created === 'FAILED') {
    return Promise.reject(
      new ApiError(
        409,
        'ATTEMPT_ANALYSIS_FAILED',
        '분석에 실패한 회차예요. 영상을 다시 올려 주세요',
      ),
    );
  }
  if (created === 'UPLOADING' || created === 'ANALYZING') {
    return Promise.reject(
      new ApiError(409, 'REPORT_NOT_READY', '아직 분석 중이에요. 잠시 후 다시 확인해 주세요'),
    );
  }
  // 새로 만든 회차 → 예시 1~3회차(회차 고르기 목록과 같은 번호) → 둘 다 아니면 3
  const attemptNo =
    attempts.get(attemptId)?.status.attemptNo ??
    MOCK_FINISHED_ATTEMPTS.find((attempt) => attempt.attemptId === attemptId)?.attemptNo ??
    3;
  // 회차별 종합 점수: 이 회차까지만 (서버처럼). 1회차뿐이면 점 하나, 새로 만든 회차면 예시 점 뒤에 이어짐
  const history = MOCK_SCORE_HISTORY.filter((point) => point.attemptNo < attemptNo).concat({
    attemptId,
    attemptNo,
    total100: MOCK_REPORT.score.total100,
  });
  // 장면·체크 칸(C5)은 회차마다 다른 모양 — mocks/reportScenes.ts
  const report: ReportView = withMockScenes(
    {
      ...MOCK_REPORT,
      header: { ...MOCK_REPORT.header, attemptId, attemptNo },
      score: { ...MOCK_REPORT.score, history },
    },
    attemptNo,
  );
  return delay(report);
}

export const MOCK_IMPORT_CANDIDATES: ImportCandidate[] = [
  {
    engineReportId: '20261116-024417-147e',
    title: '동영상 2026. 11. 16. 11.40',
    rehearsedAt: '2026-11-16T11:44:18',
    durationSec: 288.0,
    totalScore: 4.2,
  },
  {
    engineReportId: '20261109-060245-f04c',
    title: '동영상 2026. 11. 6. 오후 1.19',
    rehearsedAt: '2026-11-09T15:02:54',
    durationSec: 273.5,
    totalScore: 4.3,
  },
];

export function mockGetImportCandidates(): Promise<ImportCandidate[]> {
  return delay(MOCK_IMPORT_CANDIDATES);
}

export function mockImportFromEngine(): Promise<AttemptImportResponse> {
  const attemptId = nextAttemptId++;
  attempts.set(attemptId, {
    status: {
      attemptId,
      attemptNo: nextAttemptNo++,
      status: 'DONE',
      failReason: null,
      stage: null,
    },
    polls: POLLS_UNTIL_DONE,
    videoSource: 'ENGINE',
    rehearsedAt: nowLocal(),
  });
  return delay({ attemptId });
}

// 잰 지표 전부 — 전달 지표(metricRange.metrics)와 항목 카드(items[].metrics)가 같이 씀
const MOCK_RANGE_METRICS: ReportRangeMetric[] = [
  {
    metric: 'spm',
    item: 'speech_rate',
    label: '평균 발화 속도',
    valueText: '313음절/분',
    target: '기준 260음절/분~350음절/분',
    score: 5.0,
    inRange: true,
  },
  {
    metric: 'fast_ratio',
    item: 'speech_rate',
    label: '빠른 구간 비율',
    valueText: '8%',
    target: '10% 이하면 만점',
    score: 5.0,
    inRange: true,
  },
  {
    metric: 'filler_per_min',
    item: 'delivery',
    label: '군말',
    valueText: '1.4회/분',
    target: '0.5회/분 이하면 만점',
    score: 4.0,
    inRange: false,
  },
  {
    metric: 'quiet_ratio',
    item: 'delivery',
    label: '작은 목소리 비율',
    valueText: '3%',
    target: '5% 이하면 만점',
    score: 5.0,
    inRange: true,
  },
  {
    metric: 'gaze_front_ratio',
    item: 'confidence',
    label: '정면 시선',
    valueText: '68%',
    target: '80% 이상이면 만점',
    score: 3.5,
    inRange: false,
  },
  {
    metric: 'hesitation_per_min',
    item: 'confidence',
    label: '문장 중간 긴 멈춤',
    valueText: '0.0회/분',
    target: '한 번도 없으면 만점',
    score: 5.0,
    inRange: true,
  },
];

const metricsOf = (item: string) => MOCK_RANGE_METRICS.filter((metric) => metric.item === item);

// 장별 시간 · 말 빠르기 예시: 장마다 [쓴 시간(초), 기본 말 속도, 고칠 점 수]. 막대는 5초마다, 장 안에서 조금씩 흔들리게
const MOCK_SLIDE_PLAN: [number, number, number][] = [
  [8, 330, 1],
  [16, 300, 0],
  [24, 290, 0],
  [38, 315, 2],
  [20, 300, 0],
  [18, 340, 0],
  [50, 390, 2],
  [14, 360, 0],
  [16, 290, 0],
  [18, 345, 0],
  [10, 380, 1],
  [12, 300, 0],
  [26, 280, 0],
  [18, 295, 0],
];

function mockSlideTimeline(): ReportSlideTimeline {
  let startSec = 0;
  const slides: ReportSlideSpan[] = MOCK_SLIDE_PLAN.map(
    ([durationSec, spm, improveCount], index) => {
      const bars = Array.from({ length: Math.ceil(durationSec / 5) }, (_, bar) =>
        bar === 1 && index === 4 ? null : spm + ((bar * 37 + index * 13) % 50) - 25,
      );
      const slide = {
        order: index + 1,
        page: index + 1,
        title: index === 0 ? '표지' : null,
        startSec,
        endSec: startSec + durationSec,
        durationSec,
        improveCount,
        spm,
        skipped: false,
        speedBars: bars,
      };
      startSec += durationSec;
      return slide;
    },
  );
  // 15장: 대사를 말하지 않고 넘긴 장
  slides.push({
    order: 15,
    page: 15,
    title: null,
    startSec: null,
    endSec: null,
    durationSec: 0,
    improveCount: 0,
    spm: null,
    skipped: true,
    speedBars: [],
  });
  return { durationSec: startSec, fastSpm: 350, barSec: 5, estimated: true, slides };
}

// 발표 리포트 예시 (실제 엔진 리포트 모양을 줄인 것)
export const MOCK_REPORT: ReportView = {
  header: {
    attemptId: 13,
    attemptNo: 3,
    proposalTitle: 'SKT 사내 업무 혁신 제안',
    rehearsedAt: '2026-11-16T11:44:18',
    durationSec: 288.0,
    totalScore: 4.2,
    rubricVersion: '0.8',
    presentationMinutes: 4, // 4분 48초 발표라 영상 제목 옆에 '48초 초과'(빨강)로 보임
    videoId: null, // 가짜 데이터에는 영상 파일이 없음
    overSec: 48,
    scoreHoldMessage: null,
  },
  score: {
    total100: 80, // 총점 4.2 → 80
    basisUsed: 3,
    basisOf: 5,
    history: [],
  },
  cards: [
    {
      key: 'speechRate',
      label: '평균 말 속도',
      valueText: '313음절/분',
      value: 313.4,
      delta: null,
      deltaText: null,
    },
    {
      key: 'gaze',
      label: '시선 유지율',
      valueText: '68%',
      value: 0.68,
      delta: null,
      deltaText: null,
    },
    {
      key: 'midPause',
      label: '문장 중간 긴 멈춤',
      valueText: '1.4회/분',
      value: 1.4,
      delta: null,
      deltaText: null,
    },
    { key: 'filler', label: '군말', valueText: '14회', value: 14, delta: null, deltaText: null },
    {
      key: 'missing',
      label: '내용 누락',
      valueText: null,
      value: null,
      delta: null,
      deltaText: null,
    },
  ],
  items: [
    {
      key: 'speech_rate',
      label: '발화 속도',
      score: 4.7,
      score100: 93,
      inTotal: true,
      evidence: ['평균 발화 속도 313음절/분 (기준 270~350) → 5.0점'],
      improveCount: 2,
      metrics: metricsOf('speech_rate'),
      unmeasured: [],
      comment: '7장 이후 빨라졌어요.',
      tip: '숫자 앞에서 한 박자 쉬어 보세요.',
      focus: {
        metric: 'spm',
        label: '평균 발화 속도',
        valueText: '313음절/분',
        target: '270~350',
        score: 5.0,
      },
    },
    {
      key: 'delivery',
      label: '전달력',
      score: 4.1,
      score100: 78,
      inTotal: true,
      evidence: ['군말 1.4회/분 → 4.0점'],
      improveCount: 1,
      metrics: metricsOf('delivery'),
      unmeasured: [],
      comment: "'어…', '그…'가 13장 앞뒤에 몰렸어요.",
      tip: null,
      focus: null,
    },
    {
      key: 'confidence',
      label: '시선·안정감',
      score: 3.6,
      score100: 65,
      inTotal: true,
      evidence: ['정면 시선 68% → 3.5점'],
      improveCount: 1,
      metrics: metricsOf('confidence'),
      unmeasured: ['몸 흔들림'], // 일부만 잼 → 카드 아래 '재지 못한 지표: 몸 흔들림'
      comment: '화면보다 청중 쪽을 보는 시간이 길었어요.',
      tip: null,
      focus: {
        metric: 'gaze_front_ratio',
        label: '정면 시선',
        valueText: '68%',
        target: '80% 이상',
        score: 3.5,
      },
    },
    {
      key: 'tone_manner',
      label: '톤앤매너',
      score: null, // 감지 결과가 없어 측정 불가 (항목 카드 '측정 불가')
      score100: null,
      inTotal: true,
      evidence: [],
      improveCount: 0,
      metrics: [],
      unmeasured: ['목소리 높낮이', '손짓 비율', '손짓 크기', '미소 비율'],
      comment: null,
      tip: null,
      focus: null,
    },
    {
      key: 'structure',
      label: '구성·메시지',
      score: 3.0, // 시험 중이라 총점에는 안 들어감 (항목 카드 '참고용')
      score100: 50,
      inTotal: false,
      evidence: [],
      improveCount: 0,
      metrics: [
        {
          metric: 'structure_rate',
          item: 'structure',
          label: '구성 체크',
          valueText: '3 / 5',
          target: '모두 통과하면 만점',
          score: 3.0,
          inRange: false,
        },
      ],
      unmeasured: [],
      comment: '마무리 요약이 짧아요.',
      tip: null,
      focus: null,
    },
  ],
  metricRange: {
    measuredCount: 6,
    outside: [
      {
        metric: 'gaze_front_ratio',
        item: 'confidence',
        label: '정면 시선',
        valueText: '68%',
        target: '80% 이상이면 만점',
        score: 3.5,
        inRange: false,
      },
      {
        metric: 'filler_per_min',
        item: 'delivery',
        label: '군말',
        valueText: '1.4회/분',
        target: '0.5회/분 이하면 만점',
        score: 4.0,
        inRange: false,
      },
    ],
    metrics: MOCK_RANGE_METRICS,
  },
  alerts: [
    {
      code: 'FAST_SPEECH',
      type: 'improve',
      item: 'speech_rate',
      slide: 1,
      startSec: 10,
      endSec: 20,
      text: '말이 빨라요 (약 369음절/분, 평소 302)',
      tip: '문장 끝마다 반 박자 쉬어 보세요',
    },
    {
      code: 'GAZE_AWAY',
      type: 'improve',
      item: 'confidence',
      slide: 2,
      startSec: 20,
      endSec: 30,
      text: '아래쪽을 4.8초 봤어요',
      tip: '청중 쪽을 보며 말해 보세요',
    },
    {
      code: 'FACE_NOT_VISIBLE',
      type: 'hold',
      item: 'confidence',
      slide: null,
      startSec: 95,
      endSec: 101,
      text: '얼굴이 화면에 안 보여요 (판단 보류)',
      tip: null,
    },
    {
      code: 'GOOD_GESTURE',
      type: 'good',
      item: 'tone_manner',
      slide: 4,
      startSec: 140,
      endSec: 150,
      text: '청중을 보며 손짓을 섞어 설명했어요',
      tip: null,
    },
  ],
  // 근거 카드 셋 (가상 예시)
  evidence: {
    messages: {
      total: 5,
      missed: [
        {
          id: 'M3',
          text: '보안 인증(ISMS-P) 확보',
          quote: null,
          startSec: null,
          reason: '보안 이야기는 했지만 인증 이름은 말하지 않았어요.',
        },
      ],
      delivered: [
        {
          id: 'M1',
          text: '6개월 안에 전환',
          quote: '여섯 달 안에 바꾸겠습니다',
          startSec: 42.5,
          reason: null,
        },
        {
          id: 'M2',
          text: '내부 서버 처리',
          quote: '내부 서버에서 처리하고',
          startSec: 96.0,
          reason: null,
        },
        {
          id: 'M4',
          text: '24시간 응대',
          quote: '밤낮없이 바로 답하는',
          startSec: 150.2,
          reason: null,
        },
        {
          id: 'M5',
          text: '반복 문의 62%',
          quote: '육십이 퍼센트는',
          startSec: 201.8,
          reason: null,
        },
      ],
    },
    numbers: {
      matched: 6,
      mismatches: [
        {
          sentence: '상담원 120명이 함께 씁니다',
          said: '120명',
          kind: '질문 나올 수 있음',
          source: 'RFP',
          docFragment: '150명',
          docSentence: '상담원 150명 규모로 운영한다',
          startSec: 250.0,
        },
        {
          sentence: '구축 기간은 6개월입니다',
          said: '6개월',
          kind: '틀림',
          source: '제안서',
          docFragment: '7개월',
          docSentence: '구축 기간은 7개월로 한다',
          startSec: 418.0,
        },
      ],
    },
    habits: {
      openers: [{ word: '그래서', count: 18, scriptCount: 2 }],
      phrases: [{ text: '말씀드리면', count: 4, scriptCount: 0, perMin: 0.8 }],
      repeats: [{ word: '이', count: 1 }],
      endings: { nida: 29, yo: 17, other: 4, hedgeCount: 6, hedgeFlag: true },
    },
  },
  slideTimeline: mockSlideTimeline(),
  scenes: null, // 장면 칸은 W-F2가 회차마다 채움 (W3 C5)
};
