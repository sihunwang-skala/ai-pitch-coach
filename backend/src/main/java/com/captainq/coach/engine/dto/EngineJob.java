package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

// 엔진 GET /api/jobs/{id} — 분석 진행 상태
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineJob(
        String status,  // running(분석 중) / done(끝남, 리포트 있음) / error(실패)
        String step,    // 지금 단계 문장. 실패면 이유 (화면·로그에는 쓰지 않음)
        String stage    // 화면용 단계 코드: running이면 QUEUED / TRANSCRIBING / MEASURING / REPORTING, done·error면 null
) {
    public boolean isRunning() {
        return "running".equals(status);
    }

    public boolean isDone() {
        return "done".equals(status);
    }
}
