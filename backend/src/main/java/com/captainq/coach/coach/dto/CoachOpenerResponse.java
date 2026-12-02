package com.captainq.coach.coach.dto;

import com.captainq.coach.engine.dto.EngineCoachOpener;

// AI 코치 창을 열 때 코치가 먼저 거는 한 줄 (엔진이 회차들의 메시지 연속 빠짐으로 만듦, LLM 없음 → 하루 한도 안 씀)
public record CoachOpenerResponse(
        String text,            // 예 "2회차까지 '…' 메시지를 한 번도 말하지 않았어요"
        String messageText,     // 빠뜨린 메시지 글 (화면이 "이 문장 넣을 곳 추천해 줘" 같은 질문을 만들 때)
        Integer missedInARow    // 몇 회차 연속 빠뜨렸나
) {

    public static CoachOpenerResponse from(EngineCoachOpener opener) {
        return new CoachOpenerResponse(opener.text(), opener.messageText(), opener.missedInARow());
    }
}
