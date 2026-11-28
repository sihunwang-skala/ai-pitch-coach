package com.captainq.coach.keymessage.dto;

import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageSource;

// 메시지 한 줄
public record KeyMessageResponse(Long id, String text, KeyMessageSource source, String why) {

    public static KeyMessageResponse from(KeyMessage message) {
        return new KeyMessageResponse(message.getId(), message.getText(), message.getSource(), message.getWhy());
    }
}
