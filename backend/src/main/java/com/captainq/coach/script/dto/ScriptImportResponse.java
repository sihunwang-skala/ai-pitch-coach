package com.captainq.coach.script.dto;

import java.util.List;

/**
 * 발표 대본 올리기 결과 (POST /api/proposals/{proposalId}/script/import).
 * 화면은 이걸로 "12장 중 10장에 넣었어요" 같은 문구를 보여 주고, 스크립트를 다시 받음
 */
public record ScriptImportResponse(
        int slideCount,          // 발표 자료 장 수
        int filledCount,         // 대본 글을 넣은 장 수
        String splitBy,          // MARKER = 대본의 장 표시로 나눔 / ORDER = 표시가 없어 문단을 차례대로 나눔
        List<Integer> ignoredSlideNos, // 대본에는 있는데 발표 자료에 없는 장 번호
        int truncatedCount       // 5000자를 넘어 잘린 장 수
) {
}
