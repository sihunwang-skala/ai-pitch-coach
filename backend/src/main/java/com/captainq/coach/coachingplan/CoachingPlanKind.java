package com.captainq.coach.coachingplan;

/**
 * 사전 코칭 행동 종류 (작업 문서 W3 C9). 모두 영상·음성에서 잴 수 있는 행동만.
 * PAUSE 두 의미 단위 사이 쉼(초) · VOLUME 주변 대비 음량(dB) · PITCH 높낮이 폭(반음) · SLOWER 평소 대비 속도 · GESTURE 그 대사 동안 손 움직임.
 * 12/4 첫 시연은 PAUSE 하나부터 (후보는 엔진이 정함). 값은 프론트 types/api.ts의 CoachingPlanKind, V9 CHECK와 같아야 함
 */
public enum CoachingPlanKind {
    PAUSE, VOLUME, PITCH, SLOWER, GESTURE
}
