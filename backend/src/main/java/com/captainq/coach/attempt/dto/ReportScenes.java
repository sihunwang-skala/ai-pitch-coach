package com.captainq.coach.attempt.dto;

import tools.jackson.databind.JsonNode;

import java.util.List;

/**
 * 리포트 장면 (ReportView.scenes, 작업 문서 W3 C5·C9). 엔진 report.json 1.9의 장면 칸을 camelCase로 옮긴 것.
 * 엔진 칸 설명은 ai/analysis-engine/docs/report_json_형식_1.0.md, 엔진 코드는 analysis/scenes.py.
 * 장면 칸이 하나도 없는 옛 리포트면 ReportView.scenes 자체가 null. 장면 칸은 있는데 1.9 새 칸이 없으면 그 칸만 null(labels는 []).
 * 프론트 타입은 frontend/src/types/api.ts의 ReportScenes와 같아야 함.
 */
public record ReportScenes(
        List<CoachingOutcome> coachingOutcomes, // 엔진 coaching_outcomes: 고른 사전 코칭 목표의 결과, 메시지마다 하나. 옛 리포트는 []
        List<SceneCard> cards,           // 엔진 scene_cards: 겹치지 않는 장면 최대 3장
        List<Emphasis> emphasis,         // 엔진 emphasis: 메시지·숫자 문장마다 전달 단서
        CaptureCheck captureCheck,       // 엔진 capture_check: 촬영 상태 점검. 없으면 null
        List<Resolved> resolved          // 엔진 resolved_cards: 지난 회차 장면이 이번에 고쳐졌는지
) {

    // C9 사전 코칭에서 고른 행동. kind: PAUSE · VOLUME · PITCH · SLOWER · GESTURE
    public record Plan(String kind, String instruction, String anchorText) {}

    // 고른 행동의 관측. status: OBSERVED · NOT_OBSERVED · UNAVAILABLE. value는 숫자 또는 참·거짓이라 JSON 그대로
    public record Observation(String status, JsonNode value, String unit, String reason) {}

    // 고른 목표 하나의 결과. 메시지 정렬에 실패해도 남고, 그때는 시각만 null
    public record CoachingOutcome(String messageId, Plan selectedPlan, Observation planObservation,
                                  Double t0, Double t1) {}

    // 장면 카드 하나. basis는 카드 종류마다 모양이 달라 JSON 그대로
    public record SceneCard(String id, String messageId, Double t0, Double t1, String observation,
                            String nextAction, JsonNode basis, String evidenceLevel, String confidenceBadge) {}

    // 단서별 관측: true 관측됨 · false 안 보임 · null 잴 수 없음
    public record Cues(Boolean loud, Boolean pauseAfter, Boolean pitch, Boolean gesture) {}

    /**
     * 문장 하나의 전달 단서. 숫자만 있고 메시지와 맞지 않는 문장은 messageId·messageText가 null.
     * cuesExpected·cuesMeasurable·cuesObserved는 내부 진단용 — 화면에 보이지 않음 (C5)
     */
    public record Emphasis(
            String messageId,
            String messageText,      // 그 회차 messages.checks의 메시지 원문 (1.9)
            Double t0,
            Double t1,
            Cues cues,
            Plan selectedPlan,       // 고른 사전 코칭 행동. 안 골랐거나 옛 회차면 null
            Observation planObservation,
            Integer cuesExpected,    // 늘 4. 옛 리포트는 cues가 있을 때만 cues로 다시 셈
            Integer cuesMeasurable,  // null이 아닌 단서 수
            Integer cuesObserved,    // true인 단서 수
            String observed,         // 관측만 적은 한 줄
            Double loudDbDelta,
            Double pauseAfter,       // 문장 뒤 쉼(초)
            Double pitchDelta,
            int fillersBefore,       // 문장 직전 2초 안 군말 수
            Double rateRatio,        // 그 문장 말 빠르기 ÷ 본인 평소 (1.9). 못 쟀으면 null
            Double pauseBefore,      // 문장 앞 쉼(초) (1.9)
            List<String> labels      // 수치 전달 · 요청 · 도입 · 마무리 (1.9). 없으면 []
    ) {}

    public record CaptureCheck(String badge, List<CaptureItem> items) {}

    // 점검 항목 하나. informational이면 참고값이라 배지 판정에 안 씀
    public record CaptureItem(String kind, Boolean ok, JsonNode value, String message, boolean informational) {}

    public record Resolved(String id, String messageId, boolean resolved) {}
}
