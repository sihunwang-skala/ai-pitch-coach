package com.captainq.coach.coach;

import com.captainq.coach.coach.dto.CoachAnswerResponse;
import com.captainq.coach.coach.dto.CoachOpenerResponse;
import com.captainq.coach.coach.dto.ProposalCoachRequest;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

// 제안 안 어느 화면에서나 쓰는 AI 코치 (회차를 몰라도 됨). 회차 리포트 근거로 물을 때는 attemptId를 같이 보냄
// (옛 /attempts/{attemptId}/coach 주소는 화면이 안 써서 지움)
@Tag(name = "AI 코치")
@RestController
@RequestMapping("/api/proposals/{proposalId}/coach")
@RequiredArgsConstructor
public class ProposalCoachController {

    private final CoachService coachService;

    @Operation(summary = "AI 코치에게 묻기 (attemptId가 있으면 그 회차 리포트, 없으면 발표 건 자료 근거. 저장 안 함)")
    @PostMapping
    public CoachAnswerResponse ask(@PathVariable Long proposalId, @Valid @RequestBody ProposalCoachRequest request) {
        return coachService.ask(proposalId, request.attemptId(), request.question());
    }

    @Operation(summary = "AI 코치 첫 말 (창을 열 때, LLM 없음 — 하루 한도 안 씀). 할 말이 없으면 204")
    @GetMapping("/opener")
    public ResponseEntity<CoachOpenerResponse> opener(@PathVariable Long proposalId,
                                                      @RequestParam(required = false) Long attemptId) {
        return coachService.opener(proposalId, attemptId)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.noContent().build());
    }
}
