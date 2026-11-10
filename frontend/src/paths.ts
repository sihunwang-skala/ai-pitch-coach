// src/paths.ts — 화면 주소를 만드는 함수 모음 (화면·틀에서는 주소 문자열을 직접 쓰지 않고 이것만 사용)
export const paths = {
  proposals: () => '/presentations',
  overview: (presentationId: number) => `/presentations/${presentationId}`,
  report: (presentationId: number, attemptId: number) =>
    `/presentations/${presentationId}/attempts/${attemptId}/report`,
  compare: (presentationId: number) => `/presentations/${presentationId}/compare`,
};
