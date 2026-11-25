package com.captainq.coach.qa.dto;

import com.captainq.coach.qa.QaQuestion;

// 질문 한 줄 (프론트 lib/myQuestions.ts의 { id, text }와 같은 모양)
public record QaQuestionResponse(Long id, String text) {

    public static QaQuestionResponse from(QaQuestion question) {
        return new QaQuestionResponse(question.getId(), question.getText());
    }
}
