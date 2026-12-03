package com.captainq.coach.qa.dto;

import com.captainq.coach.qa.QaQuestion;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.List;

/**
 * 질문 목록 전체를 이 목록으로 바꿈 (PUT). 보낸 순서가 화면 순서, 빈 목록이면 모두 지움.
 * 질문 하나를 더하거나 고치거나 지울 때도 프론트가 바뀐 목록 전체를 보냄
 */
public record QaQuestionsUpdateRequest(
        @NotNull(message = "최신 질문 목록을 다시 불러와 주세요")
        @Size(max = 20)
        List<@NotNull Long> expectedIds,
        @NotNull(message = "질문 목록이 없어요")
        @Size(max = 20, message = "질문은 20개까지 추가할 수 있어요")
        List<@NotNull(message = "빈 질문이 섞여 있어요") @Valid Item> questions
) {
    public record Item(
            @NotBlank(message = "질문을 입력해 주세요")
            @Size(max = QaQuestion.MAX_TEXT_LENGTH, message = "질문은 500자까지 쓸 수 있어요")
            String text
    ) {}
}
