package com.captainq.coach.engine.dto;

// 엔진 발표 건에 저장된 꼭 전달할 메시지 하나 (GET /api/projects/{pid}의 messages[]).
// id는 엔진이 정한 고정 ID ("M3" 꼴, W-E1) — 리포트 message_id·부분 연습·사전 코칭과 같은 ID
public record EngineMessage(String id, String text) {
}
