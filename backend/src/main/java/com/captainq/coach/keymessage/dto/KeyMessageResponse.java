package com.captainq.coach.keymessage.dto;

import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageSource;

// 메시지 한 줄
public record KeyMessageResponse(
        Long id,
        String text,
        KeyMessageSource source,
        String why,     // 자동 추출 근거. 직접 적었으면 null
        Integer slide   // 근거가 있는 슬라이드 번호. 모르면 null
) {

    public static KeyMessageResponse from(KeyMessage message) {
        return new KeyMessageResponse(message.getId(), message.getText(), message.getSource(), message.getWhy(),
                message.getSlide());
    }
}
