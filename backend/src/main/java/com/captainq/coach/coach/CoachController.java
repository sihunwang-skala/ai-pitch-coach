package com.captainq.coach.coach;

import com.captainq.coach.coach.dto.CoachAnswerResponse;
import com.captainq.coach.coach.dto.CoachQuestionRequest;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

// 리포트처럼 제안 아래에 둠: 배포 인그레스가 /api/proposals/** 를 Spring으로 보냄 (엔진 /api/reports/** 와 안 겹치게)
@Tag(name = "AI 코치")
@RestController
@RequestMapping("/api/proposals/{proposalId}/attempts/{attemptId}/coach")
@RequiredArgsConstructor
public class CoachController {

    private final CoachService coachService;

    @Operation(summary = "AI 코치에게 묻기 (이 회차 리포트 근거, 질문 하나에 답 하나, 저장 안 함)")
    @PostMapping
    public CoachAnswerResponse ask(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                   @Valid @RequestBody CoachQuestionRequest request) {
        return coachService.ask(proposalId, attemptId, request.question());
    }
}
