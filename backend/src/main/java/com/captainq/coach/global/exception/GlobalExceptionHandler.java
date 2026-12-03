package com.captainq.coach.global.exception;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.multipart.support.MissingServletRequestPartException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

@RestControllerAdvice //모든 컨트롤러에서 던진 예외 받음
@Slf4j
public class GlobalExceptionHandler {

    @ExceptionHandler(BusinessException.class)
    public ResponseEntity<ErrorResponse> handleBusiness(BusinessException e){
        ErrorCode code = e.getErrorCode();
        return ResponseEntity.status(code.getStatus()).body(new ErrorResponse(code.name(), e.getMessage()));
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

    // 없는 주소 (예: /api/nope, /favicon.ico) → 404
    @ExceptionHandler(NoResourceFoundException.class)
    public ResponseEntity<ErrorResponse> handleNoResource(NoResourceFoundException e){
        return toResponse(ErrorCode.NOT_FOUND);
    }

    // 잘못된 메서드 (예: DELETE /api/proposals) → 405
    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<ErrorResponse> handleMethodNotSupported(HttpRequestMethodNotSupportedException e){
        return toResponse(ErrorCode.METHOD_NOT_ALLOWED);
    }

    // 주소의 숫자 자리에 글자 (예: /api/proposals/abc) → 400
    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ErrorResponse> handleTypeMismatch(MethodArgumentTypeMismatchException e){
        return toResponse(ErrorCode.INVALID_INPUT);
    }

    // 꼭 보내야 하는 칸이 빠짐 (예: 문서 업로드에 file이나 type이 없음) → 400
    @ExceptionHandler({MissingServletRequestPartException.class, MissingServletRequestParameterException.class})
    public ResponseEntity<ErrorResponse> handleMissingInput(Exception e){
        return toResponse(ErrorCode.INVALID_INPUT);
    }

    // 올린 파일이 용량 제한을 넘음 (application.yaml의 multipart max-file-size, 50MB) → 413
    // 문서 올리기 한도(80MB·300MB)와 숫자가 달라서 문서 크기 오류가 아니라 MULTIPART_TOO_LARGE
    @ExceptionHandler(MaxUploadSizeExceededException.class)
    public ResponseEntity<ErrorResponse> handleMaxUploadSize(MaxUploadSizeExceededException e){
        return toResponse(ErrorCode.MULTIPART_TOO_LARGE);
    }

    // 그 외 Exception 전체 핸들러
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
