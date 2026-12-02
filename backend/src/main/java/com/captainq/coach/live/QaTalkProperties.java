package com.captainq.coach.live;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * application.yaml의 qa-talk.* — 꼬리질문(Q&A) 서버. baseUrl이 비어 있으면 보내지 않음(Q&A 서버가 없는 로컬·배포 전)
 * token: X-QA-Token 헤더 값 (환경 변수로만, 16자 이상·Q&A와 같은 값). llm·helper: /api/talk/start의 모델 선택 — 비어 있으면 안 보내서
 * Q&A 기본값(openai:gpt-6-luna, same)을 씀. 값 목록은 ai/qa-lab/docs/QA_SERVICE_API.md
 */
@ConfigurationProperties(prefix = "qa-talk")
public record QaTalkProperties(String baseUrl, String token, String llm, String helper) {

    public static final String TOKEN_HEADER = "X-QA-Token";
}
