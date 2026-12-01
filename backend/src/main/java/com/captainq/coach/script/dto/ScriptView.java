package com.captainq.coach.script.dto;

import java.util.List;

// 발표 스크립트 화면 전체 (프론트 types/api.ts의 ScriptView)
public record ScriptView(
        List<ScriptSlideResponse> slides,     // 장 번호 순서. 발표 자료를 올리기 전이면 빈 리스트
        List<ScriptKeywordResponse> keywords, // 자료 올리기에서 정한 핵심 키워드
        int estimatedTotalSec,                // 모든 장의 예상 시간을 더한 값
        Integer limitSec                      // 발표 제한 시간(초). 정하지 않았으면 null
) {}
