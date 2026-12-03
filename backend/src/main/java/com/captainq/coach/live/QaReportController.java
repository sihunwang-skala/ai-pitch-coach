package com.captainq.coach.live;

import com.captainq.coach.live.dto.QaNextRoundRequest;
import com.captainq.coach.live.dto.QaReportHistoryItem;
import com.captainq.coach.live.dto.QaReportResponse;
import com.captainq.coach.live.dto.QaReportView;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

// 질의응답 리포트 탭 (Q&A 서버 #188 중계). 접속권(/qa/ticket)과 같은 발표 = 마지막으로 분석이 끝난 회차의 발표
@Tag(name = "질의응답 음성")
@RestController
@RequestMapping("/api/proposals/{proposalId}/qa/report")
@RequiredArgsConstructor
public class QaReportController {

    private final QaReportService qaReportService;

    @Operation(summary = "질의응답 리포트 (마지막 연습). status가 GRADING이면 1~2초 뒤 다시 부르기")
    @GetMapping
    public QaReportResponse getLatest(@PathVariable Long proposalId) {
        return qaReportService.getLatest(proposalId);
    }

    @Operation(summary = "저장해 둔 연습 리포트 목록 (리포트 탭의 연습 고르기, 최근 것부터)")
    @GetMapping("/history")
    public List<QaReportHistoryItem> history(@PathVariable Long proposalId) {
        return qaReportService.history(proposalId);
    }

    @Operation(summary = "고른 지난 연습의 리포트 (저장해 둔 것). 다른 제안의 번호면 404")
    @GetMapping("/saved/{reportId}")
    public QaReportResponse getSaved(@PathVariable Long proposalId, @PathVariable Long reportId) {
        return qaReportService.getSaved(proposalId, reportId);
    }

    @Operation(summary = "종료한 특정 질의응답 연습의 리포트")
    @GetMapping("/talks/{talkId}/practices/{practice}")
    public QaReportResponse getPractice(@PathVariable Long proposalId, @PathVariable String talkId,
                                        @PathVariable int practice) {
        return qaReportService.getPractice(proposalId, talkId, practice);
    }

    @Operation(summary = "다음 연습에 질문 넣기·빼기 (리포트의 + 버튼, '내 질문'과 달리 다음 한 번만)")
    @PostMapping("/next-round")
    public QaReportView.ComingBack nextRound(@PathVariable Long proposalId,
                                             @Valid @RequestBody QaNextRoundRequest request) {
        return qaReportService.nextRound(proposalId, request);
    }
}
