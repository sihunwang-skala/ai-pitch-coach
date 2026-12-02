// src/mocks/qaReport.ts — 질의응답 리포트 가짜 데이터 (VITE_USE_MOCK=true일 때만)
// 처음 두 번은 채점 중(GRADING) → 그다음부터 리포트 (화면이 다시 받는 흐름을 볼 수 있게). 제안 2·3은 아래 참고
// 질문·답·근거는 모두 지어낸 예시 (실제 RFP·발표 내용 아님)
import type {
  QaComingBack,
  QaComingQuestion,
  QaNextRoundRequest,
  QaReport,
  QaReportResponse,
} from '@/types/api';

const GRADING_CALLS = 2;
const calls = new Map<number, number>(); // 제안마다 몇 번 받았나
const added = new Map<number, string[]>(); // 제안마다 + 버튼으로 넣은 질문

function delay<T>(value: T, ms = 300): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms));
}

const BASE_NEXT: QaComingQuestion[] = [
  {
    question: '장애가 나면 몇 분 안에 복구하나요?',
    reason: '틀렸거나 부족했던 질문',
    fromPractice: 3,
    correct: 0,
    need: 2,
  },
];

const REPORT: Omit<QaReport, 'comingBack'> = {
  practice: 2,
  practicedAt: '2026-12-02T03:10:00+00:00',
  practiceDates: { '1': '2026-12-01T09:00:00+00:00', '2': '2026-12-02T03:10:00+00:00' },
  summary: {
    verdicts: { 맞음: 2, '부분 맞음': 2, 틀림: 1, 모름: 1 },
    avgSeconds: 21.4,
    answers: 6,
    first: 3,
    followups: 2,
    interjections: 1,
    graded: 6,
  },
  evaluators: [
    {
      key: 'tech',
      name: '기술 평가위원',
      verdict: '흔들림',
      questions: 2,
      followups: 1,
      interjections: 0,
      good: ['처리 구조를 단계별로 설명했어요'],
      improve: ['복구 시간을 숫자로 말하지 못했어요'],
    },
    {
      key: 'security',
      name: '보안 평가위원',
      verdict: '잘 받아냄',
      questions: 2,
      followups: 1,
      interjections: 0,
      good: ['인증 보유 사실을 결론부터 말했어요'],
      improve: [],
    },
    {
      key: 'price',
      name: '가격 평가위원',
      verdict: '막힘',
      questions: 2,
      followups: 0,
      interjections: 1,
      good: [],
      improve: ['유지보수 비용의 근거를 들지 못했어요'],
    },
    {
      key: 'people',
      name: '인력·지원 평가위원',
      verdict: '흔들림',
      questions: 1,
      followups: 1,
      interjections: 0,
      good: ['투입 인력 구성을 역할별로 나눠 답했어요'],
      improve: ['PM 교체 시 대책을 묻자 답이 길어졌어요'],
    },
    {
      key: 'external',
      name: '외부 자문 평가위원',
      verdict: '평가하지 못함',
      questions: 1,
      followups: 0,
      interjections: 0,
      good: [],
      improve: [],
    },
  ],
  sets: [
    {
      n: 1,
      evaluator: 'tech',
      status: '보통',
      followups: 1,
      interjections: 0,
      talkSeconds: 74, // Q&A가 잰 대화 시간 (#196). 다른 묶음은 없어서 답한 시간의 합으로 보임
      items: [
        {
          n: 1,
          kind: 'question',
          label: '질문',
          question: '데이터가 몰리는 시간에 처리 지연은 어떻게 막나요?',
          answer: '요청을 줄 세워 나눠 처리하고, 몰릴 때는 서버를 늘립니다.',
          verdict: '맞음',
          tags: [],
          seconds: 18,
          good: '처리 구조를 단계별로 설명했어요',
          improve: '',
          betterAnswer: '',
          needsCheck: false,
          evidence: [],
          lens: '성능·안정성',
          mine: false,
          review: false,
          interruptKind: null,
        },
        {
          n: 2,
          kind: 'followup',
          label: '꼬리질문',
          question: '장애가 나면 몇 분 안에 복구하나요?',
          answer: '최대한 빨리 복구하도록 하겠습니다.',
          verdict: '틀림',
          tags: ['근거 없음'],
          seconds: 9,
          good: '',
          improve: '복구 목표 시간을 숫자로 말해 보세요',
          betterAnswer: '대기 서버로 자동 전환해 30분 안에 복구합니다.',
          needsCheck: false,
          evidence: [{ source: '제안서', quote: '장애 발생 시 30분 이내 대기 서버로 전환' }],
          lens: '성능·안정성',
          mine: false,
          review: false,
          interruptKind: null,
        },
      ],
    },
    {
      n: 2,
      evaluator: 'security',
      status: '충분',
      followups: 1,
      interjections: 0,
      items: [
        {
          n: 3,
          kind: 'question',
          label: '질문',
          question: '개인정보 보호 인증은 갖고 있나요?',
          answer: '네, 보안 인증을 보유하고 있고 매년 심사를 받습니다.',
          verdict: '맞음',
          tags: [],
          seconds: 14,
          good: '결론부터 말했어요',
          improve: '',
          betterAnswer: '',
          needsCheck: false,
          evidence: [],
          lens: '인증·규정',
          mine: true,
          review: false,
          interruptKind: null,
        },
        {
          n: 4,
          kind: 'followup',
          label: '꼬리질문',
          question: '접속 기록은 얼마나 보관하나요?',
          answer: '1년 보관합니다.',
          verdict: '부분 맞음',
          tags: [],
          seconds: 6,
          good: '',
          improve: '보관 기간과 함께 위·변조 방지 방법도 말해 보세요',
          betterAnswer: '접속 기록은 1년 보관하고, 별도 저장소에 두어 고칠 수 없게 합니다.',
          needsCheck: false,
          evidence: [{ source: 'RFP', quote: '접속 기록 1년 이상 보관 및 위·변조 방지' }],
          lens: '인증·규정',
          mine: false,
          review: true,
          interruptKind: null,
        },
      ],
    },
    {
      n: 3,
      evaluator: 'price',
      status: '약함',
      followups: 0,
      interjections: 1,
      items: [
        {
          n: 5,
          kind: 'question',
          label: '질문',
          question: '유지보수 비용이 다른 곳보다 높은 이유는요?',
          answer: '음, 그건 저희가 인력을 더 많이 두기 때문인데요, 그러니까…',
          verdict: '모름',
          tags: ['결론 늦음'],
          seconds: 42,
          good: '',
          improve: '비용 차이의 근거를 먼저 한 문장으로 말해 보세요',
          betterAnswer: '상주 인력 2명을 포함해서이며, 장애 대응 시간이 절반으로 줄어듭니다.',
          needsCheck: true,
          evidence: [],
          lens: '비용 근거',
          mine: false,
          review: false,
          interruptKind: null,
        },
        {
          n: 6,
          kind: 'interjection',
          label: '끼어들기',
          question: '결론만 짧게 말씀해 주시겠어요?',
          answer: '상주 인력 비용이 포함되어 있습니다.',
          verdict: '부분 맞음',
          tags: [],
          seconds: 5,
          good: '짧게 다시 말했어요',
          improve: '',
          betterAnswer: '',
          needsCheck: false,
          evidence: [],
          lens: null,
          mine: false,
          review: false,
          interruptKind: 'long_answer',
        },
      ],
    },
  ],
  unanswered: [
    // '답 못함'(모름)도 옴 (#196)
    {
      question: '유지보수 비용이 다른 곳보다 높은 이유는요?',
      kind: 'question',
      reason: '답 못함',
      ref: '3',
      evaluator: 'price',
    },
    { question: '도입 뒤 교육은 몇 번 하나요?', kind: 'question', reason: '시간이 없어 묻지 못함' },
  ],
};

function comingBack(proposalId: number): QaComingBack {
  const mine = (added.get(proposalId) ?? []).map((question) => ({
    question,
    reason: '추가한 질문',
    fromPractice: REPORT.practice + 1,
    correct: 0,
    need: 2,
  }));
  return { next: [...BASE_NEXT, ...mine], later: [], done: [] };
}

// 제안 2는 끝난 연습 없음(NONE), 제안 3은 만들지 못함(FAILED) — 화면마다 볼 수 있게
export function mockGetQaReport(proposalId: number): Promise<QaReportResponse> {
  if (proposalId === 2) return delay({ status: 'NONE', report: null });
  if (proposalId === 3) return delay({ status: 'FAILED', report: null });
  const count = (calls.get(proposalId) ?? 0) + 1;
  calls.set(proposalId, count);
  if (count <= GRADING_CALLS) return delay({ status: 'GRADING', report: null });
  return delay({ status: 'READY', report: { ...REPORT, comingBack: comingBack(proposalId) } });
}

export function mockNextQaRound(
  proposalId: number,
  body: QaNextRoundRequest,
): Promise<QaComingBack> {
  const current = added.get(proposalId) ?? [];
  const kept = current.filter((question) => !body.remove.includes(question));
  const next = [...kept, ...body.add.filter((question) => !kept.includes(question))];
  added.set(proposalId, next);
  return delay(comingBack(proposalId));
}
