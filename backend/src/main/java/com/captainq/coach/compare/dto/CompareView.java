package com.captainq.coach.compare.dto;

import com.captainq.coach.compare.BadgeLevel;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 회차 비교 화면을 통째로 채우는 응답 (GET /api/proposals/{proposalId}/compare).
 * 칸 이름·뜻은 프론트 types/api.ts의 CompareView와 반드시 같아야 한다 — 바꿀 땐 양쪽 같이.
 */
public record CompareView(
        List<CompareAttempt> attempts,  // 회차 번호 오름차순. 회차가 없으면 빈 리스트
        List<CompareMetric> metrics,
        List<String> coachingPoints     // 다음 회차 코칭 포인트. 없으면 빈 리스트
) {

    // 점수 추이 막대 하나
    public record CompareAttempt(
            Long attemptId,
            int attemptNo,          // 1부터 시작
            LocalDateTime date,     // 실제로 연습한 시각 (한국 시간). 예 "2026-11-09T11:45:00"
            Double score            // 발표 점수, 5점 만점 (예 3.9). 측정 못 했으면 null
    ) {}

    // 회차별 지표 표의 한 줄
    public record CompareMetric(
            String key,             // 예 "SPEED"
            String label,           // 예 "말 속도"
            List<String> values,    // 회차 순서대로, 단위까지 붙인 글자 (예 "55%"). attempts와 길이가 같아야 함
            String deltaText,       // 첫 회차 대비 변화 (예 "+13%p"). 회차가 1개면 null
            BadgeLevel deltaLevel   // 그 변화가 좋은지 나쁜지. 판단하지 않으면 null
    ) {}
}
