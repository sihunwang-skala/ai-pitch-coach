package com.captainq.coach.live;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * application.yaml의 qa-talk.* — 꼬리질문(Q&A) 서버. baseUrl이 비어 있으면 보내지 않음(Q&A 서버가 없는 로컬·배포 전)
 * token: X-QA-Token 헤더 값 (환경 변수로만). llm·helper: /api/talk/start에 넘기는 Q&A 쪽 설정 (시훈 님이 정한 값, 비어 있으면 null)
 */
@ConfigurationProperties(prefix = "qa-talk")
public record QaTalkProperties(String baseUrl, String token, String llm, String helper) {

    public static final String TOKEN_HEADER = "X-QA-Token";
}
