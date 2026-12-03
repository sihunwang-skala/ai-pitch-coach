package com.captainq.coach.coachingplan;

import com.captainq.coach.coachingplan.dto.CoachingPlanUpdateRequest;
import com.captainq.coach.coachingplan.dto.CoachingPlanView;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

// 문장별 사전 코칭 (W3 C9). messageId는 엔진 메시지 고정 ID ("M3") — 스크립트 키워드의 messageId
@Tag(name = "사전 코칭")
@RestController
@RequestMapping("/api/proposals/{proposalId}/messages/{messageId}/coaching-plan")
@RequiredArgsConstructor
public class CoachingPlanController {

    private final CoachingPlanService coachingPlanService;

    @Operation(summary = "메시지 하나의 추천 행동 후보와 고른 것 (근거가 없으면 후보 [])")
    @GetMapping
    public CoachingPlanView get(@PathVariable Long proposalId, @PathVariable String messageId) {
        return coachingPlanService.get(proposalId, messageId);
    }

    @Operation(summary = "추천 행동 고르기 (kind=null이면 해제). 자료·대본이 바뀌었으면 409 COACHING_PLAN_STALE")
    @PutMapping
    public CoachingPlanView update(@PathVariable Long proposalId, @PathVariable String messageId,
                                   @Valid @RequestBody CoachingPlanUpdateRequest request) {
        return coachingPlanService.update(proposalId, messageId, request);
    }
}
