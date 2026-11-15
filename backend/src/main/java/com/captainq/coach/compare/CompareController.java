package com.captainq.coach.compare;

import com.captainq.coach.compare.dto.CompareView;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@Tag(name = "회차 비교")
@RestController
@RequestMapping("/api/proposals/{proposalId}/compare")
@RequiredArgsConstructor
public class CompareController {

    private final CompareService compareService;

    @Operation(summary = "회차 비교 (점수 추이·지표·코칭 포인트)")
    @GetMapping
    public CompareView getCompare(@PathVariable Long proposalId) {
        return compareService.getCompare(proposalId);
    }
}
