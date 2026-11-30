package com.captainq.coach.home;

import com.captainq.coach.home.dto.ProposalHomeView;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@Tag(name = "제안 홈")
@RestController
@RequestMapping("/api/proposals/{proposalId}/home")
@RequiredArgsConstructor
public class ProposalHomeController {

    private final ProposalHomeService proposalHomeService;

    @Operation(summary = "제안 홈 — 준비 단계 · 끝난 회차 숫자 · 이어서 할 일")
    @GetMapping
    public ProposalHomeView getHome(@PathVariable Long proposalId) {
        return proposalHomeService.getHome(proposalId);
    }
}
