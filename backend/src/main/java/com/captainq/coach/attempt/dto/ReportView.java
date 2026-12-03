package com.captainq.coach.attempt.dto;

import com.fasterxml.jackson.annotation.JsonInclude;
import tools.jackson.databind.JsonNode;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 발표 리포트 화면을 통째로 채우는 응답 (GET /api/proposals/{proposalId}/attempts/{attemptId}/report). 노션 명세 4절.
 * 1차 범위: 헤더, 지표 카드, 항목 점수, 구간별 피드백.
 * 2차에 추가: 카드 배지, 슬라이드 타임라인, 개선 우선순위, 내용 누락 목록, 영상.
 * 12/3 추가 (작업 문서 W3 C5, W-B4): 상황(context), 장면(scenes), 구성 항목의 확인 항목(items[].checks).
 */
public record ReportView(
        Header header,
        Score score,        // 점수 영역: 이번 발표 점수(100점) · 회차별 종합 점수 (피그마 v5 div.score-summary)
        List<Card> cards,   // 지표 카드 5개, 순서 고정 (말 속도, 시선, 긴 멈춤, 군말, 내용 누락)
        List<Item> items,   // 항목 점수 (발화 속도, 전달력, 시선·안정감, 톤앤매너 …), 엔진 순서 그대로
        MetricRange metricRange, // 지표 기준 범위 — 요약 카드 "범위 밖 지표 n개", 전달 지표 표
        List<Alert> alerts, // 구간별 피드백, 시간순. 없으면 빈 리스트
        ReportEvidence evidence, // 근거 카드 셋: 빠뜨린 메시지 · 숫자 대조 · 내 말버릇 (항목별 점수를 펼친 아래)
        SlideTimeline slideTimeline, // 장별 시간 · 말 빠르기 막대 (영상 다시 보기 아래). 장 구분이 없으면 null
        List<String> context,   // 그 회차에 쓴 상황 (엔진 report.context, 예 ["request"]). 옛 리포트면 []
        ReportScenes scenes     // 장면 카드·전달 단서·촬영 점검·사전 코칭 결과. 장면 칸이 없는 옛 리포트면 null
) {

    public record Header(
            Long attemptId,
            int attemptNo,
            String proposalTitle,
            LocalDateTime rehearsedAt,  // 실제로 연습한 시각 (한국 시간)
            Double durationSec,         // 영상 길이(초)
            Double totalScore,          // 5점 만점
            String rubricVersion,
            Integer presentationMinutes, // 제한 시간(분) = 제안에 정한 발표 시간. "발표 시간 vs 제한" 카드용, 안 정했으면 null
            Long videoId,               // 다시 보기 영상 (/api/videos/{videoId}/download). 가져온 회차는 우리 저장소에 영상이 없어 null
            Double overSec,             // 엔진 time.over_sec: 녹화 앞 점검 대화를 뺀 발표 길이가 제한을 넘은 초 (안 넘었으면 0 이하). 제한이 없거나 옛 리포트면 null
            String scoreHoldMessage     // 엔진 score_hold.message: 발표 말소리가 30초보다 짧아 총점을 보류했을 때의 문구. 보류가 아니면 null
    ) {}

    // 지표 카드 하나. 측정 못 한 값은 value·valueText가 null (0이 아님)
    public record Card(
            String key,         // speechRate / gaze / midPause / filler / missing
            String label,
            String valueText,   // 단위까지 붙인 글자 (예 "313음절/분")
            Double value,
            Double delta,       // 직전 회차와의 차이. 2차에서 채움 (지금은 항상 null)
            String deltaText
    ) {}

    public record Item(
            String key,             // 엔진 항목 이름 그대로 (예 "speech_rate")
            String label,           // 예 "발화 속도"
            Double score,           // 5점 만점. 측정 못 했으면 null
            boolean inTotal,        // 총점에 들어가는 항목인지 (false면 "시험 중: 총점 제외")
            List<String> evidence,  // 점수 근거 문장
            int improveCount,       // 이 항목의 고칠 구간 수 (alerts 중 type이 improve인 것)
            Integer score100,       // 100점으로 바꾼 항목 점수 (엔진 score_100, 없으면 score로 같은 식 계산). 측정 못 했으면 null
            Focus focus,            // 이 항목에서 가장 고칠 지표. 없으면 null
            List<RangeMetric> metrics, // 이 항목에서 잰 지표 전부 (총점 제외 항목도 포함). 항목 카드의 지표 줄
            List<String> unmeasured, // 이 항목에서 못 잰 지표 이름 (예 ["몸 흔들림"]). 다 쟀으면 빈 목록
            String comment,         // AI 코치 한마디 (엔진 LLM). 꺼져 있거나 못 만들었으면 null
            String tip,             // AI 코치 다음 연습 팁. 없으면 null
            List<Check> checks      // 확인 항목 (엔진 items.structure.checks). structure 항목만 채우고 나머지·옛 리포트는 null
    ) {}

    /**
     * 구성 항목의 확인 항목 하나 (설득형 R1·R2, 청중 참여형 P1·P2, 공통 S1~). pass가 null이면 판단 보류 (P2 등).
     * waitAfterSec: P1만 — 질문 끝 → 발표자의 다음 말까지 초. 바로 이어 말했으면 0, 못 쟀으면 null.
     * 엔진이 그 칸을 안 준 항목(P1이 아닌 것)은 응답에서 칸을 아예 뺌 → 프론트는 undefined(칸 없음)와 null(못 잼)을 구분
     */
    public record Check(
            String id,
            String label,
            Boolean pass,
            String quote,
            String rejected,
            @JsonInclude(JsonInclude.Include.NON_NULL) JsonNode waitAfterSec, // 칸 없음 = Java null(응답에서 뺌), 못 잼 = JSON null
            Integer delivered,      // S1(메시지 전달)만: 전달한 메시지 수. 없으면 null
            Integer total           // S1만: 메시지 수. 없으면 null
    ) {}

    // 점수 영역. 100점 = (5점 총점 − 1) ÷ 4 × 100, 반올림 (엔진 scoring.total_100과 같은 식, #96)
    public record Score(
            Integer total100,           // 이번 회차 100점. 총점이 없으면 null
            Integer basisUsed,          // 총점에 들어간 항목 수 → "측정한 3개 항목 평균"
            Integer basisOf,            // 총점에 넣을 수 있는 항목 수 (엔진 형식 1.4부터). 그 전 리포트면 null
            List<ScorePoint> history    // 이번 회차와 같은 기준으로 비교할 수 있는 회차들, 회차 순 (이번 회차 포함)
    ) {}

    // 회차별 종합 점수 꺾은선의 점 하나. "▲4점 2회차보다"·"처음보다 +9점"은 프론트가 이 목록으로 계산
    public record ScorePoint(Long attemptId, int attemptNo, Integer total100) {}

    public record Focus(String metric, String label, String valueText, String target, Double score) {}

    // 지표 기준 범위. 엔진 지표 점수 5점 = 기준 안, 5점 미만 = 기준 밖 (엔진이 "가장 고칠 지표"를 고르는 규칙과 같음)
    public record MetricRange(
            int measuredCount,          // 잰 지표 수 (기준 안 + 밖). 0이면 화면은 "측정 불가"
            List<RangeMetric> outside,  // 기준 밖 지표, 점수가 낮은 것(기준에서 먼 것)부터. 없으면 빈 리스트 (요약 카드)
            List<RangeMetric> metrics   // 잰 지표 전부, 항목 순서(발화 속도 → 전달력 → 시선·안정감 → 톤앤매너) 그대로 (전달 지표 표)
    ) {}

    public record RangeMetric(
            String metric,      // 엔진 지표 이름 (예 "gaze_front_ratio")
            String item,        // 어느 항목의 지표인지 (Item.key와 같은 값)
            String label,       // 예 "정면 시선"
            String valueText,   // 예 "68%"
            String target,      // 예 "80% 이상이면 만점"
            Double score,       // 5점 만점
            boolean inRange     // 기준 안(5점)이면 true → 표의 "범위 안 / 범위 밖"
    ) {}

    // 구간별 피드백 하나
    public record Alert(
            String code,        // 예 "FAST_SPEECH". 옛 리포트엔 없음(null) → 프론트는 기본 아이콘
            String type,        // improve(고칠 점) / good(잘한 점) / hold(판단 보류)
            String item,        // 어느 항목의 피드백인지 (Item.key와 같은 값)
            Integer slide,      // 슬라이드 번호. 모르면 null
            Double startSec,
            Double endSec,
            String text,
            String tip          // 없으면 null
    ) {}
}
