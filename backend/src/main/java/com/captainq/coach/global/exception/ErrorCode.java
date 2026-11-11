package com.captainq.coach.global.exception;

import lombok.Getter;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;

@Getter
@RequiredArgsConstructor
public enum ErrorCode {
    PROPOSAL_NOT_FOUND(HttpStatus.NOT_FOUND, "제안을 찾을 수 없어요"),
    INVALID_INPUT(HttpStatus.BAD_REQUEST, "입력값을 확인해 주세요");

    private final HttpStatus status;
    private final String message;
}
