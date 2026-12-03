package com.captainq.coach.coachingplan;

/**
 * 메시지 하나의 지금 판본 재료 (CoachingContextReader가 DB에서 만듦).
 * slideNo: 그 메시지가 있는 장. 대본에 그 글이 있는 첫 장, 없으면 자동 추출 때 엔진이 준 장. 둘 다 없으면 null (추측하지 않음, C9)
 * revision: 메시지 ID·글·장 번호·그 장 대본·장표 글·자료 버전의 SHA-256 (하나라도 바뀌면 다른 값)
 */
public record CoachingContext(
        String messageText,
        Integer slideNo,
        String scriptText,   // 그 장 대본. 장이 없으면 null
        String sourceText,   // 그 장 장표 글. 없으면 null
        String revision
) {
}
