package com.captainq.coach.live.dto;

import java.time.LocalDateTime;

/**
 * 질의응답 리포트 탭의 연습 고르기 한 줄 (GET /qa/report/history). 저장해 둔 연습 리포트마다 하나, 최근 것부터.
 * practicedAt: 연습이 끝난 시각 (한국 시간). 리포트에 끝난 시각이 없는 옛 리포트는 저장한 시각으로 대신함
 * round: 이 제안에서 몇 번째 연습인지 (1부터, 끝난 순서). 화면은 발표 리포트처럼 'N회차'로 보여 줌 (12/3 피드백)
 * talkId: 그 연습의 발표 번호 — 종료 직후 연 리포트(talkId·practice)가 목록의 어느 줄인지 화면이 찾음
 */
public record QaReportHistoryItem(
        Long reportId,          // 저장한 리포트 번호 — GET /qa/report/saved/{reportId}로 그 연습 리포트를 받음
        int practice,           // Q&A 서버의 연습 번호 (발표가 바뀌면 1부터 다시일 수 있어 화면에는 날짜를 보여 줌)
        LocalDateTime practicedAt,
        int round,
        String talkId
) {}
