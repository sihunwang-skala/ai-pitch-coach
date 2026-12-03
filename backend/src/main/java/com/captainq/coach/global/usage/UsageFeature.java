package com.captainq.coach.global.usage;

import com.captainq.coach.global.exception.ErrorCode;

// 하루 한도를 세는 기능 (팀 전체, 11/30 지원 님과 정함). 이름이 daily_usage.feature 칸에 그대로 들어감
// limitError: 오늘 한도를 다 썼을 때 오류. 화면이 "잠시 뒤 다시"(ANALYSIS_QUEUE_FULL 등)와 구분할 수 있게 기능마다 나눔
public enum UsageFeature {
    ANALYSIS(ErrorCode.ANALYSIS_DAILY_LIMIT),           // 영상 분석 (새로 접수한 것만)
    KEY_MESSAGE_AUTO(ErrorCode.KEY_MESSAGE_DAILY_LIMIT), // 메시지 자동 추출
    COACH(ErrorCode.COACH_DAILY_LIMIT),                  // AI 코치 질문
    SCRIPT_REWRITE(ErrorCode.SCRIPT_REWRITE_DAILY_LIMIT); // 스크립트 AI로 고치기 (버튼 한 번 = 1회, 코치처럼 엔진 실패면 돌려줌)

    private final ErrorCode limitError;

    UsageFeature(ErrorCode limitError) {
        this.limitError = limitError;
    }

    public ErrorCode limitError() {
        return limitError;
    }
}
