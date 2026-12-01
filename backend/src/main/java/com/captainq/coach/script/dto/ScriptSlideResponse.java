package com.captainq.coach.script.dto;

// 스크립트 한 장 (프론트 types/api.ts의 ScriptSlide)
public record ScriptSlideResponse(
        int slideNo,            // 1부터
        String title,           // 장 제목. 읽지 못했으면 null
        String sourceText,      // 장표에 적힌 글. 없으면 null
        String text,            // 스크립트 본문. 아직 안 썼으면 빈 글
        boolean aiDraft,        // AI가 쓴 초안 그대로면 true
        int estimatedSec,       // 이 장을 말하는 데 걸리는 예상 시간(초)
        Integer recommendedSec, // 권장 시간(초). 발표 시간을 정하지 않았으면 null
        int keywordCount        // 이 장의 글에 들어 있는 키워드 수
) {}
