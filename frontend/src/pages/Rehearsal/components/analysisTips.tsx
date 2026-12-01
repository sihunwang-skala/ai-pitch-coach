// pages/Rehearsal/components/analysisTips.tsx — 분석을 기다리는 동안 돌아가며 보여 줄 이용 팁 (피그마 aside.tip '이용 팁')
// 서비스를 어떻게 쓰면 좋은지. 한 줄에 한 문장씩, 꼭 볼 말만 굵게
import type { ReactNode } from 'react';

export interface AnalysisTip {
  id: string;
  lines: [ReactNode, ReactNode];
}

// 리포트를 기다리는 동안 질의응답 연습으로 이끎 — 질의응답을 열 수 있을 때만 보여 줌 (getAnalysisTips)
const QA_TIP: AnalysisTip = {
  id: 'qa',
  lines: [
    '리포트가 나오는 데 몇 분 걸려요.',
    <>
      기다리는 동안 <strong>질의응답 연습</strong>을 먼저 해 보세요.
    </>,
  ],
};

const COMMON_TIPS: AnalysisTip[] = [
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
  {
    id: 'seek',
    lines: [
      <>
        리포트에서 <strong>문제 구간</strong>을 누르면
      </>,
      '영상이 바로 그 장면부터 재생돼요.',
    ],
  },
];

// 보여 줄 팁. canPracticeQa = 분석이 끝난 회차가 있어 질의응답 연습을 열 수 있음
// 첫 리허설을 분석하는 동안에는 질의응답이 잠겨 있어서(isQaLocked) '질의응답 연습을 먼저' 팁을 뺌 (#174 승민 님)
export function getAnalysisTips(canPracticeQa: boolean): AnalysisTip[] {
  return canPracticeQa ? [QA_TIP, ...COMMON_TIPS] : COMMON_TIPS;
}
