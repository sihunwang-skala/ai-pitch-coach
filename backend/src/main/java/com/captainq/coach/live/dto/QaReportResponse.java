package com.captainq.coach.live.dto;

/**
 * 질의응답 리포트 탭 응답.
 * status: READY(report 있음) · GRADING(마지막 연습을 채점 중 — 1~2초 뒤 다시 부르기) · FAILED(마지막 연습 리포트를 만들지 못함)
 *         · NONE(끝난 연습이 아직 없음)
 */
public record QaReportResponse(Status status, QaReportView report) {

    public enum Status { READY, GRADING, FAILED, NONE }

    public static QaReportResponse ready(QaReportView report) {
        return new QaReportResponse(Status.READY, report);
    }

    public static QaReportResponse of(Status status) {
        return new QaReportResponse(status, null);
    }
}
