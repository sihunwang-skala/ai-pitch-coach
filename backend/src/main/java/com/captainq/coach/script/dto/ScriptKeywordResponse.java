package com.captainq.coach.script.dto;

import java.util.List;

// 꼭 말해야 하는 키워드 하나와 그 키워드가 들어 있는 장 (프론트 types/api.ts의 ScriptKeyword)
public record ScriptKeywordResponse(
        Long id,
        String text,
        List<Integer> slideNos // 어느 장에도 없으면 빈 리스트
) {}
