package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

// 엔진 GET /api/projects/{id}/coach_opener 응답 (coach_chat.opener, 엔진 #189). 빠진 메시지가 없으면 엔진이 null을 보냄
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineCoachOpener(
        String text,                                            // 예 "2회차까지 '…' 메시지를 한 번도 말하지 않았어요"
        @JsonProperty("message_text") String messageText,       // 빠뜨린 메시지 글
        @JsonProperty("missed_in_a_row") Integer missedInARow   // 몇 회차 연속 빠뜨렸나
) {}
