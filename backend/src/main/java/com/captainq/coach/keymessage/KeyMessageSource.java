package com.captainq.coach.keymessage;

// 메시지를 누가 적었는지. 엔진에는 글자로 보냄 (engineLabel)
public enum KeyMessageSource {
    USER("직접 입력"),   // 사용자가 직접 적음
    AUTO("자동 추출");   // 엔진이 발표 자료·스크립트에서 뽑은 것을 사용자가 골라 저장

    private final String engineLabel; // 엔진 발표 건 messages[].source에 넣는 글자 (엔진 기본값 "직접 입력", 자동 추출은 "자동 추출")

    KeyMessageSource(String engineLabel) {
        this.engineLabel = engineLabel;
    }

    public String engineLabel() {
        return engineLabel;
    }
}
