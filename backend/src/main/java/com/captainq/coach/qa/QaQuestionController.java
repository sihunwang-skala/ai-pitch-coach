package com.captainq.coach.qa;

import com.captainq.coach.qa.dto.QaQuestionResponse;
import com.captainq.coach.qa.dto.QaQuestionsUpdateRequest;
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

import java.util.List;

@Tag(name = "질의응답 질문")
@RestController
@RequestMapping("/api/proposals/{proposalId}/qa-questions")
@RequiredArgsConstructor
public class QaQuestionController {

    private final QaQuestionService qaQuestionService;

    @Operation(summary = "질의응답 연습 - 내가 추가한 질문 목록 (추가한 순서)")
    @GetMapping
    public List<QaQuestionResponse> getQuestions(@PathVariable Long proposalId) {
        return qaQuestionService.getQuestions(proposalId);
    }

    // 하나를 더하거나 고치거나 지울 때도 바뀐 목록 전체를 보냄. 빈 목록이면 모두 지움
    @Operation(summary = "질의응답 연습 - 내가 추가한 질문 목록 전체 바꾸기 (최대 20개, 한 질문 500자)")
    @PutMapping
    public List<QaQuestionResponse> updateQuestions(@PathVariable Long proposalId,
                                                    @Valid @RequestBody QaQuestionsUpdateRequest request) {
        return qaQuestionService.updateQuestions(proposalId, request);
    }
}
