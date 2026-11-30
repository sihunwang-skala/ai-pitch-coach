package com.captainq.coach.coach.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

// AI 코치에게 묻기. 500자는 엔진 한도(coach_chat.MAX_QUESTION)와 같음 — 엔진까지 가기 전에 막으려고
public record CoachQuestionRequest(
        @NotBlank(message = "질문을 적어 주세요")
        @Size(max = 500, message = "질문은 500자까지 쓸 수 있어요")
        String question
) {}
