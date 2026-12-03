package com.captainq.coach.proposal;

/**
 * 제안 전략 (발표 종류). 새 제안 만들기·제안 정보 수정 창에서 고름. 안 골랐으면 null (예전에 만든 제안도 null).
 * 분석 요청 때 엔진 timeline.context로 바꿔 보냄 (W-B2, AttemptAnalysisService.engineContext): 설득형 request · 청중 참여형 engagement ·
 * 기업 발표(예전 값, 드롭다운에서 뺌 #322)·안 고름은 빈 목록.
 * 값은 프론트 types/api.ts의 PresentationStrategy와 같아야 함.
 * 칸과 허용 값 CHECK는 db/migration/V7이 만듦 (V6부터 ddl-auto: validate). 값을 더하면 그 제약을 바꾸는 마이그레이션을 새로 추가
 */
public enum PresentationStrategy {
    PERSUASIVE,  // 공격적·설득형 발표 (투자 피칭, 경쟁 PT, 수주 발표)
    ENGAGEMENT,  // 청중 참여형 발표 (강의, 워크숍, 교육)
    CORPORATE    // 기업 발표 (실적 발표, 경영진 보고, 사업 설명)
}
