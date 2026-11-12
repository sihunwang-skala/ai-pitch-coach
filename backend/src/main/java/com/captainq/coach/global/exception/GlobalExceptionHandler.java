package com.captainq.coach.global.exception;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice //모든 컨트롤러에서 던진 예외 받음
@Slf4j
public class GlobalExceptionHandler {

    @ExceptionHandler(BusinessException.class)
    public ResponseEntity<ErrorResponse> handleBusiness(BusinessException e){
        return toResponse(e.getErrorCode());
    }

    // @Valid 검사 실패 (예: title이 비었음) → 400 INVALID_INPUT, 메시지는 첫 번째 필드의 메시지
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ErrorResponse> handleValidation(MethodArgumentNotValidException e){
        String message = e.getBindingResult().getFieldErrors().isEmpty()
                ? ErrorCode.INVALID_INPUT.getMessage()
                : e.getBindingResult().getFieldErrors().get(0).getDefaultMessage();
        return ResponseEntity.badRequest().body(new ErrorResponse(ErrorCode.INVALID_INPUT.name(), message));
    }

    // JSON 자체가 깨짐 (예: 날짜에 2026-13-40) → 400 INVALID_INPUT
    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ErrorResponse> handleHttpMessageNotReadable(HttpMessageNotReadableException e){
        return toResponse(ErrorCode.INVALID_INPUT);
    }

    // 예상 못한 모든 오류 (예: DB 연결 끊김) → 500 Internal Server Error
    @ExceptionHandler(Exception.class)
    public ResponseEntity<ErrorResponse> handleInternalException(Exception e){
        log.error("unexpected error", e);
        return toResponse(ErrorCode.INTERNAL_ERROR);
    }

    // ErrorResponse로 변경 메서드
    private ResponseEntity<ErrorResponse> toResponse(ErrorCode code) {
        return ResponseEntity.status(code.getStatus()).body(ErrorResponse.of(code));
    }
}
