package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 엔진 AI로 고치기 응답 (POST /api/projects/{id}/script/rewrite, analysis/script_rewrite.py).
 * retried·materials_trimmed·model은 안 씀. 칸 이름은 엔진 #266과 같음
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineScriptRewrite(
        String text,                                                    // 고친 글
        // 아래 셋은 엔진이 한 번 다시 고친 뒤에도 남은 것 (#266 리뷰)
        @JsonProperty("unverified_numbers") List<String> unverifiedNumbers, // 근거에 없는 숫자 조각 (예 "삼백 통"). 없으면 빈 목록
        @JsonProperty("missing_marks") List<String> missingMarks,           // 빠진 [동작]·끊어 읽기 표시. 없으면 빈 목록
        @JsonProperty("shortened_ratio") Double shortenedRatio,             // 더 짧게: 고친 글 ÷ 지금 글 길이. 그 밖 mode는 null
        // W3 C7: 자동 수정 1회 뒤에도 뜻이 바뀐 조건 조각 (예 "기준 → 달성"). 없으면 빈 목록, 엔진 W-E2 전 응답에는 칸이 없어 null
        @JsonProperty("changed_conditions") List<String> changedConditions
) {}
