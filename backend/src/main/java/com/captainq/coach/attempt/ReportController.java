package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportView;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

// 배포 인그레스가 /api/proposals/** 를 Spring으로 보내서 리포트도 제안 아래에 둠 (/api/reports/** 는 엔진 리포트라 엔진으로 감)
@Tag(name = "발표 리포트")
@RestController
@RequestMapping("/api/proposals/{proposalId}/attempts/{attemptId}")
@RequiredArgsConstructor
public class ReportController {

    private final AttemptService attemptService;

    @Operation(summary = "발표 리포트 (헤더·지표 카드·항목 점수·구간별 피드백)")
    @GetMapping("/report")
    public ReportView getReport(@PathVariable Long proposalId, @PathVariable Long attemptId) {
        return attemptService.getReport(proposalId, attemptId);
    }
}
