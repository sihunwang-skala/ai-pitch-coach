package com.captainq.coach.home.dto;

import com.captainq.coach.home.HomeTodoTarget;

import java.util.List;

/**
 * 제안 홈 화면 (GET /api/proposals/{proposalId}/home, 피그마 v3 "제안 홈").
 * 숫자만 보내고 카드 문구·배지·막대 높이는 프론트가 계산 (리포트 화면과 같은 나눔)
 */
public record ProposalHomeView(
        Integer presentationMinutes,    // 제한 시간(분). 안 정했으면 null
        Integer slidePageCount,         // 올린 발표 자료의 장 수. 안 올렸거나 장 수를 모르면 null (올렸는지는 slidesUploaded)
        boolean slidesUploaded,         // 발표 자료를 올렸는지 (단계 ① 완료)
        boolean scriptImported,         // 발표 대본을 올렸는지 (단계 ② 완료). 대본을 지웠으면 false
        boolean analyzing,              // 분석 중인 회차가 있는지 (단계 ③ "분석 중")
        boolean qaPracticed,            // 질의응답 연습을 한 번이라도 했는지 = 저장된 질의응답 리포트가 있음 (단계 ④ 완료, 할 일에서 뺌)
        List<HomeAttempt> attempts,     // 분석이 끝난 회차들, 회차 순 (카드 막대 · 회차별 발표 시간)
        List<HomeTodo> todos            // 이어서 할 일, 최대 3개, 위가 먼저
) {

    // 끝난 회차 하나. 칸 뜻은 attempt.ReportDigest와 같음
    public record HomeAttempt(
            Long attemptId,
            int attemptNo,
            Double durationSec,
            Integer messagesDelivered,
            Integer messagesTotal,
            Integer fillerCount,
            Boolean fillerInRange
    ) {}

    public record HomeTodo(
            String title,       // 예 "‘보안 인증 확보’ 꼭 말하기"
            String text,        // 예 "지난 리허설에서 빠뜨린 메시지예요."
            String action,      // 버튼 글자, 예 "리허설 시작"
            HomeTodoTarget target
    ) {}
}
