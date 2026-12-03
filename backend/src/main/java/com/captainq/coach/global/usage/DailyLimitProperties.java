package com.captainq.coach.global.usage;

import org.springframework.boot.context.properties.ConfigurationProperties;

// application.yaml의 usage.daily-limit.* — 기능별 팀 전체 하루 한도. 사용량을 보고 지원 님이 조정
@ConfigurationProperties(prefix = "usage.daily-limit")
public record DailyLimitProperties(
        int analysis,        // 영상 분석 접수
        int keyMessageAuto,  // 메시지 자동 추출
        int coach,           // AI 코치 질문
        int scriptRewrite    // 스크립트 AI로 고치기
) {

    public int limitOf(UsageFeature feature) {
        return switch (feature) {
            case ANALYSIS -> analysis;
            case KEY_MESSAGE_AUTO -> keyMessageAuto;
            case COACH -> coach;
            case SCRIPT_REWRITE -> scriptRewrite;
        };
    }
}
