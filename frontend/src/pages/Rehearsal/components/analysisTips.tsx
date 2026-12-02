// pages/Rehearsal/components/analysisTips.tsx — 분석을 기다리는 동안 돌아가며 보여 줄 이용 팁 (피그마 aside.tip '이용 팁')
// 서비스를 어떻게 쓰면 좋은지. 한 줄에 한 문장씩, 꼭 볼 말만 굵게
// 팁마다 실제로 있는 기능만 적음 — 기능이 바뀌면 여기 글도 같이 고치기 (어디 기능인지는 팁 위 주석)
import type { ReactNode } from 'react';

export interface AnalysisTip {
  id: string;
  lines: [ReactNode, ReactNode];
}

// 질의응답 연습을 지금 열 수 있는지
// open: 분석이 끝난 회차가 있음 / locked: 아직 없음 (isQaLocked) / unknown: 회차 목록을 아직 못 받음
export type QaAccess = 'open' | 'locked' | 'unknown';

// 맨 처음 팁 — 리포트를 기다리는 동안 질의응답(꼬리질문) 연습으로 이끎. 질의응답을 열 수 있을 때만
const QA_NOW_TIP: AnalysisTip = {
  id: 'qa-now',
  lines: [
    '리포트가 나오는 데 몇 분 걸려요.',
    <>
      기다리는 동안 <strong>질의응답 연습</strong>에서 꼬리질문을 받아 보세요.
    </>,
  ],
};

// 질의응답이 잠겼을 때의 맨 처음 팁 — 첫 리허설을 분석하는 중. 메뉴 안내 '발표 리허설을 1번 끝내면 열려요'와 같은 규칙 (qaLock)
const QA_UNLOCK_TIP: AnalysisTip = {
  id: 'qa-unlock',
  lines: [
    <>
      이 분석이 끝나면 <strong>질의응답 연습</strong>이 열려요.
    </>,
    <>
      AI 평가위원의 <strong>꼬리질문</strong>에 답해 보세요.
    </>,
  ],
};

// 맨 처음 팁 다음부터 이 순서로 돌아감
const REST_TIPS: AnalysisTip[] = [
  {
    // 질의응답 화면에 들어오면 마이크 확인 창(QaMicDialog) → 진행 방법 1단계 '연습 시작하기' (QaStartPage STEPS)
    id: 'qa-start',
    lines: [
      <>
        질의응답 연습은 <strong>마이크 확인</strong> 뒤
      </>,
      <>
        <strong>연습 시작하기</strong>를 누르면 첫 질문이 나와요.
      </>,
    ],
  },
  {
    // 진행 방법 3단계 '다 말하면 답변 끝내기' — 꼬리질문이나 다음 질문으로 넘어감 (QaStartPage STEPS)
    id: 'qa-answer',
    lines: [
      <>
        다 답했으면 <strong>답변 끝내기</strong>를 눌러요.
      </>,
      <>
        답에 따라 평가위원이 <strong>꼬리질문</strong>을 이어 가요.
      </>,
    ],
  },
  {
    // 연습 중 알아 둘 것 (QaPage QaTip)
    id: 'qa-repeat',
    lines: [
      '질문을 못 들었으면',
      <>
        <strong>“다시 말씀해 주세요”</strong>라고 말하면 돼요.
      </>,
    ],
  },
  {
    // 질의응답 시작 화면의 '질문 추가' (QaStartPage, myQuestionList)
    id: 'qa-my-question',
    lines: [
      <>
        꼭 받고 싶은 질문은 <strong>질문 추가</strong>로
      </>,
      '미리 넣어 두면 연습 중에 물어봐요.',
    ],
  },
  {
    // 화면 오른쪽 아래 AI 코치 (CoachChat) — 분석이 끝난 회차 리포트와 올린 자료를 근거로 답함 (coachRules)
    id: 'coach',
    lines: [
      <>
        오른쪽 아래 <strong>AI 코치</strong>에게 물어보면
      </>,
      <>
        <strong>리포트와 올린 자료</strong>를 근거로 답해요.
      </>,
    ],
  },
  {
    // AI 코치 답의 [스크립트에 넣기] 칩 (CoachChat)
    id: 'coach-insert',
    lines: [
      'AI 코치가 추천한 문장은',
      <>
        <strong>스크립트에 넣기</strong>로 그 장에 바로 넣어요.
      </>,
    ],
  },
  {
    // 리포트의 문제 구간을 누르면 그 시각부터 재생 (Report VideoReview)
    id: 'seek',
    lines: [
      <>
        리포트에서 <strong>문제 구간</strong>을 누르면
      </>,
      '영상이 바로 그 장면부터 재생돼요.',
    ],
  },
  {
    // 처음 쓰는 사람을 위한 흐름 — 상단 메뉴 순서 그대로 (ProposalLayout)
    id: 'first-time',
    lines: [
      <>
        처음이라면 <strong>자료 올리기 → 스크립트 → 리허설</strong>
      </>,
      <>
        순서로 준비하고 <strong>리포트</strong>로 확인해요.
      </>,
    ],
  },
  {
    // 제안서는 질의응답에 꼭 필요함 — 없으면 접속권 API가 409 QA_NEEDS_PROPOSAL (#157). 선택처럼 읽히지 않게 (#174 승민 님)
    id: 'proposal',
    lines: [
      <>
        자료 올리기에 <strong>제안서를 올려야</strong>
      </>,
      '질의응답 연습을 할 수 있어요.',
    ],
  },
];

// 보여 줄 팁 (보여 줄 순서대로)
// 맨 처음은 늘 질의응답(꼬리질문) 연습을 권하는 팁 — 열 수 있으면 '지금 해 보세요', 잠겼으면 '끝나면 열려요'
// 회차 목록을 아직 못 받았으면 어느 쪽인지 몰라서 맨 처음 팁을 빼 둠 (받으면 맨 앞에 들어옴)
export function getAnalysisTips(qaAccess: QaAccess): AnalysisTip[] {
  if (qaAccess === 'open') return [QA_NOW_TIP, ...REST_TIPS];
  if (qaAccess === 'locked') return [QA_UNLOCK_TIP, ...REST_TIPS];
  return REST_TIPS;
}
