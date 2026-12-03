package com.captainq.coach.compare.dto;

import com.captainq.coach.compare.BadgeLevel;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 회차 비교 화면을 통째로 채우는 응답 (GET /api/proposals/{proposalId}/compare).
 * 칸 이름·뜻은 프론트 types/api.ts의 CompareView와 반드시 같아야 한다 — 바꿀 땐 양쪽 같이.
 * attempts·metrics·coachingPoints는 예전 화면(표·막대)용, rounds·targets는 피그마 v4 화면용 (#221).
 * v4는 두 회차를 화면에서 고르므로 서버는 회차마다 숫자만 주고, 고른 두 회차의 차이·목표 판정은 화면이 계산한다.
 */
public record CompareView(
        List<CompareAttempt> attempts,  // 회차 번호 오름차순. 회차가 없으면 빈 리스트
        List<CompareMetric> metrics,
        List<String> coachingPoints,    // 다음 회차 코칭 포인트. 없으면 빈 리스트
        List<CompareRound> rounds,      // 회차 번호 오름차순, attempts와 같은 회차
        CompareTargets targets
) {

    // 점수 추이 막대 하나
    public record CompareAttempt(
            Long attemptId,
            int attemptNo,          // 1부터 시작
            LocalDateTime date,     // 실제로 연습한 시각 (한국 시간). 예 "2026-11-09T11:45:00"
            Double score            // 발표 점수 100점 (예 73, 발표 리포트의 total100과 같은 값). 측정 못 했으면 null
    ) {}

    // 회차별 지표 표의 한 줄
    public record CompareMetric(
            String key,             // 예 "SPEED"
            String label,           // 예 "말 속도"
            List<String> values,    // 회차 순서대로, 단위까지 붙인 글자 (예 "55%"). attempts와 길이가 같아야 함
            String deltaText,       // 첫 회차 대비 변화 (예 "+13%p"). 회차가 1개면 null
            BadgeLevel deltaLevel   // 그 변화가 좋은지 나쁜지. 판단하지 않으면 null
    ) {}

    // 회차 하나의 숫자 (v4). 엔진 리포트에 칸이 없으면 그 값은 null — 0과 "모름"을 나누려고
    public record CompareRound(
            Long attemptId,
            int attemptNo,
            LocalDateTime date,                 // attempts의 date와 같음
            Integer total100,                   // 발표 점수 100점 (발표 리포트의 total100과 같은 식). 총점이 없으면 null
            String rubricVersion,               // 점수를 비교할 수 있는 채점 조건. 모르면 null
            List<String> totalItems,            // 총점에 들어간 항목 id. 모르면 빈 목록
            List<CompareItemScore> items,       // 항목 점수, 회차마다 같은 순서 (발표 리포트와 같은 순서)
            Double durationSec,                 // 발표 시간(초)
            Integer fillerCount,                // 군말 횟수
            Boolean fillerInRange,              // 군말이 기준 안인지 (전달력의 filler_per_min 지표가 5점). 모르면 null
            List<FillerWord> fillerWords,       // 자주 나온 군말, 많은 것부터 최대 5개
            Double gazeRatio,                   // 화면(청중)을 본 비율 0~1
            List<CompareKeyword> keywords,      // 꼭 전달할 메시지마다 전달했는지. 메시지 없이 분석했으면 null
            CompareQa qa                        // 이 회차 발표로 한 질의응답 연습의 마지막 리포트. 없으면 null
    ) {}

    public record CompareItemScore(
            String key,             // 엔진 항목 이름, 예 "delivery"
            String label,           // 예 "전달력"
            Integer score100        // 100점. 측정 못 했으면 null
    ) {}

    public record FillerWord(String word, int count) {}

    public record CompareKeyword(String text, boolean delivered) {}

    // 질의응답 숫자 (비율은 화면이 계산)
    public record CompareQa(
            int questionCount,      // 물은 질문 수 (처음 질문 + 꼬리질문 + 끼어들기. 답이 없던 질문도 셈)
            int followupReceived,   // 받은 꼬리질문 수
            int followupHandled,    // 받아낸 꼬리질문 수 = 꼬리질문 중 판정이 "맞음"
            int unanswered          // 답 못한 답변 수 (답 못함 · 답변 없음 · 받아쓰기 실패. 시간이 없어 묻지 못한 질문은 뺌)
    ) {}

    // 목표 값 — 화면에 숫자를 박아 두지 않게 서버가 줌
    public record CompareTargets(
            Integer presentationMinutes,    // 제안의 발표 시간(분). 안 정했으면 null
            double gazeRatio,               // 시선 유지 목표 (이상)
            double followupHandledRatio,    // 꼬리질문 받아낸 비율 목표 (이상)
            double unansweredRatio          // 답 못한 비율 목표 (이하)
    ) {}
}
