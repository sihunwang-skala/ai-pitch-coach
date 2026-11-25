// src/mocks/compare.ts — 회차 비교 응답 예시 (백엔드 compare API가 생기기 전까지 사용)
import type { CompareView } from '@/types/api';

// 회차가 3개인 경우 (피그마 예시 값. 발표 점수만 5점 만점으로 바꿈)
export const MOCK_COMPARE: CompareView = {
  attempts: [
    // 회차 id는 회차 목록 예시(mocks/attempts.ts의 1~3회차)와 같게 둠 — 막대를 누르면 같은 회차의 리포트로 감
    { attemptId: 1, attemptNo: 1, date: '2026-11-12T14:07:00', score: 3.3 },
    { attemptId: 2, attemptNo: 2, date: '2026-11-15T10:30:00', score: 3.6 },
    { attemptId: 3, attemptNo: 3, date: '2026-11-18T19:12:00', score: 3.9 },
  ],
  metrics: [
    {
      key: 'SPEED',
      label: '말 속도',
      values: ['362', '341', '328'],
      deltaText: '−34',
      deltaLevel: 'GOOD',
    },
    {
      key: 'GAZE',
      label: '시선 유지율',
      values: ['55%', '61%', '68%'],
      deltaText: '+13%p',
      deltaLevel: 'GOOD',
    },
    {
      key: 'FILLER',
      label: '군말',
      values: ['21회', '17회', '14회'],
      deltaText: '−7',
      deltaLevel: 'GOOD',
    },
    {
      key: 'OMISSION',
      label: '내용 누락',
      values: ['4곳', '3곳', '2곳'],
      deltaText: '−2',
      deltaLevel: 'GOOD',
    },
    {
      key: 'SCORE',
      label: '발표 점수',
      values: ['3.3', '3.6', '3.9'],
      deltaText: '+0.6',
      deltaLevel: 'GOOD',
    },
  ],
  coachingPoints: [
    '7번 슬라이드 수치 근거 설명 — 3회차까지 계속 누락',
    '도입부 1분 말 속도 — 줄었지만 아직 빨라요',
    '결론부 시선 처리 — 결론 3문장은 슬라이드를 보지 않고',
  ],
};

// 회차가 1개뿐인 경우 — 서버는 200으로 주고, 화면이 "2회차부터 비교할 수 있어요"를 보여 줌
export const MOCK_COMPARE_SINGLE: CompareView = {
  attempts: [{ attemptId: 21, attemptNo: 1, date: '2026-11-09T11:45:00', score: 3.3 }],
  metrics: [
    { key: 'SPEED', label: '말 속도', values: ['362'], deltaText: null, deltaLevel: null },
    { key: 'GAZE', label: '시선 유지율', values: ['55%'], deltaText: null, deltaLevel: null },
    { key: 'FILLER', label: '군말', values: ['21회'], deltaText: null, deltaLevel: null },
    { key: 'OMISSION', label: '내용 누락', values: ['4곳'], deltaText: null, deltaLevel: null },
    { key: 'SCORE', label: '발표 점수', values: ['3.3'], deltaText: null, deltaLevel: null },
  ],
  coachingPoints: [],
};

// 아직 연습한 회차가 없는 경우
export const MOCK_COMPARE_EMPTY: CompareView = { attempts: [], metrics: [], coachingPoints: [] };

// ---- 아래는 VITE_USE_MOCK=true일 때 api/compare.ts가 서버 대신 부르는 함수 ----
const MOCK_DELAY_MS = 400; // 로딩 화면을 볼 수 있을 만큼만 기다림

// 세 가지 경우를 주소만 바꿔서 볼 수 있게 제안 번호로 나눔: 1번 = 3회차, 2번 = 1회차, 그 밖 = 회차 없음
function pickCompare(proposalId: number): CompareView {
  if (proposalId === 1) return MOCK_COMPARE;
  if (proposalId === 2) return MOCK_COMPARE_SINGLE;
  return MOCK_COMPARE_EMPTY;
}

export function mockGetCompare(proposalId: number): Promise<CompareView> {
  return new Promise((resolve) =>
    setTimeout(() => resolve(pickCompare(proposalId)), MOCK_DELAY_MS),
  );
}
