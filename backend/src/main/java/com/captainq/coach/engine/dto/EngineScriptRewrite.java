package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 엔진 AI로 고치기 응답 (POST /api/projects/{id}/script/rewrite, analysis/script_rewrite.py).
 * retried·materials_trimmed·model은 안 씀
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineScriptRewrite(
        String text,                                                        // 고친 글
        @JsonProperty("unverified_numbers") List<Double> unverifiedNumbers  // 엔진이 한 번 다시 고친 뒤에도 근거에 없는 숫자. 없으면 빈 목록
) {}
