package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

import java.util.List;

// 엔진 POST /api/projects/{id}/messages/auto 응답 (messages.extract). dropped(버린 후보)·model 등 나머지 칸은 안 씀
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineMessageSuggestions(List<Item> messages) {

    // 엔진 칸: text, slide, quote(근거 구절), why, source("자동 추출"), support
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Item(String text, String why, Integer slide) {}
}
