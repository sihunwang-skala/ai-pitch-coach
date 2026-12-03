package com.captainq.coach.engine.dto;

import java.util.List;

// 엔진 GET /api/projects/{pid}에서 메시지 칸만 (없으면 null)
public record EngineProjectMessages(List<EngineMessage> messages) {
}
