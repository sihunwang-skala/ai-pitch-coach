package com.captainq.coach.script.dto;

import java.util.List;

// 꼭 말해야 하는 키워드 하나와 그 키워드가 들어 있는 장 (프론트 types/api.ts의 ScriptKeyword)
public record ScriptKeywordResponse(
        Long id,
        String text,
        List<Integer> slideNos, // 어느 장에도 없으면 빈 리스트
        Integer coachingSlideNo, // 사전 코칭을 붙일 장 = 글이 있는 첫 장, 없으면 엔진이 메시지를 뽑을 때 정한 장(지금 대본에 있을 때만). 둘 다 아니면 null
        String messageId        // 엔진 메시지 고정 ID ("M3" 꼴, 리포트·사전 코칭과 같은 ID). 엔진에 아직 없거나 못 읽으면 null (#330)
) {}
