package com.captainq.coach.live;

import org.springframework.boot.context.properties.ConfigurationProperties;

// application.yaml의 qa-talk.* — 꼬리질문(Q&A) 서버. baseUrl이 비어 있으면 보내지 않음(Q&A 서버가 없는 로컬·배포 전)
// token: Q&A 서버가 인증을 쓰면 넣는 비밀 값(환경 변수로만). 비어 있으면 안 붙임
@ConfigurationProperties(prefix = "qa-talk")
public record QaTalkProperties(String baseUrl, String token) {

    public static final String TOKEN_HEADER = "X-Qa-Token";
}
