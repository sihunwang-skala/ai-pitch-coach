package com.captainq.coach.keymessage.dto;

// 자동 추출 후보 하나 (저장 안 됨). 사용자가 고르고 고친 뒤 PUT으로 저장
public record KeyMessageSuggestionResponse(
        String text,    // 메시지 문장
        String why,     // 왜 꼭 전달할 메시지인지 (엔진 AI가 쓴 근거)
        Integer slide   // 근거가 있는 슬라이드 번호. 모르면 null
) {}
