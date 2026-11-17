// src/mocks/proposalHome.ts — 제안 홈 화면의 예시 값 (피그마 v4 예시 그대로)
// 제안 홈 API(GET /api/proposals/{id}/home)의 모양이 정해지면 types/api.ts로 옮기고 이 파일은 가짜 서버용으로만 씀
export interface HomeStep {
  label: string;
  note: string; // 단계 이름 옆 한 줄
  state: 'done' | 'current' | 'todo';
}

export interface HomeMetric {
  label: string;
  value: string;
  badgeText: string;
  badgeLevel: 'GOOD' | 'WARN' | 'BAD';
  trend: number[] | null; // 회차별 값 (막대 높이 비율 0~1). 없으면 null
  trendLabel: string;
}

export interface HomeTodo {
  title: string;
  text: string;
  action: string;
  target: 'script' | 'rehearsal' | 'qa';
}

export interface HomeAttemptTime {
  label: string; // '1회차'
  time: string; // '18:40'
  ratio: number; // 막대 높이 비율 0~1
}

export const MOCK_PROPOSAL_HOME = {
  summary: '세 번 연습했어요. 아래 순서대로 한 번만 더 다듬어 보세요.',
  steps: [
    { label: '자료 올리기', note: 'PPT 18장 · 키워드 6개', state: 'done' },
    { label: '발표 스크립트', note: '선택 · 키워드 5 / 6 반영', state: 'done' },
    { label: '발표 리허설', note: '3회차 분석 완료', state: 'current' },
    { label: '질의응답 연습', note: '약한 질문 3개', state: 'todo' },
  ] satisfies HomeStep[],
  metrics: [
    {
      label: '핵심 키워드',
      value: '5 / 6',
      badgeText: '빠짐 1',
      badgeLevel: 'BAD',
      trend: [0.5, 0.67, 0.83],
      trendLabel: '1 – 3회차',
    },
    {
      label: '발표 시간',
      value: '16:20',
      badgeText: '1분 20초 초과',
      badgeLevel: 'BAD',
      trend: [1, 0.92, 0.88],
      trendLabel: '1 – 3회차',
    },
    {
      label: '채움말',
      value: '14회',
      badgeText: '범위 밖',
      badgeLevel: 'WARN',
      trend: [1, 0.7, 0.45],
      trendLabel: '1 – 3회차',
    },
    {
      label: '질의응답',
      value: '7 / 8',
      badgeText: '약한 질문 3개',
      badgeLevel: 'WARN',
      trend: null,
      trendLabel: '1회 연습',
    },
  ] satisfies HomeMetric[],
  todos: [
    {
      title: '스크립트 11장에 ‘보안 인증(ISMS-P)’ 넣기',
      text: '세 번의 리허설에서 모두 빠진 키워드예요.',
      action: '스크립트 열기',
      target: 'script',
    },
    {
      title: '4회차 리허설 영상 올리기',
      text: '이번 목표는 15분 안에 끝내기예요.',
      action: '영상 올리기',
      target: 'rehearsal',
    },
    {
      title: '약한 질문 3개 다시 연습',
      text: '답변마다 근거를 한 문장씩 붙여 보세요.',
      action: '연습 시작',
      target: 'qa',
    },
  ] satisfies HomeTodo[],
  timeLimit: '15:00',
  attemptTimes: [
    { label: '1회차', time: '18:40', ratio: 1 },
    { label: '2회차', time: '17:05', ratio: 0.91 },
    { label: '3회차', time: '16:20', ratio: 0.87 },
  ] satisfies HomeAttemptTime[],
  timeNote: '회차마다 줄고 있어요. 3회차는 제한보다 1분 20초 길었어요.',
};
