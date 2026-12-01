package com.captainq.coach.live.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.List;

// 리포트의 + 버튼: 다음 연습에 질문 넣기·빼기. 한도는 Q&A 서버와 같음 (각 20개, 질문 500자) — 서버까지 가기 전에 막으려고
// '내 질문'(매 연습 묻는 것)과 다름: 이건 다음 한 번만
public record QaNextRoundRequest(
        @Size(max = 20, message = "한 번에 20개까지 고를 수 있어요")
        List<@NotBlank @Size(max = 500, message = "질문은 500자까지예요") String> add,
        @Size(max = 20, message = "한 번에 20개까지 고를 수 있어요")
        List<@NotBlank @Size(max = 500, message = "질문은 500자까지예요") String> remove
) {

    public List<String> addOrEmpty() {
        return add == null ? List.of() : add;
    }

    public List<String> removeOrEmpty() {
        return remove == null ? List.of() : remove;
    }
}
