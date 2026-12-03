package com.captainq.coach.global.exception;

import lombok.Getter;

@Getter
public class BusinessException extends RuntimeException{
    private final ErrorCode errorCode;

    public BusinessException(ErrorCode errorCode){
        super(errorCode.getMessage());
        this.errorCode = errorCode;
    }

    // 코드(화면이 어떻게 다룰지)는 그대로 두고 안내 문장만 바꿀 때. 예: 사용자별 분석 한도도 화면이 이미 아는 ANALYSIS_QUEUE_FULL로
    public BusinessException(ErrorCode errorCode, String message){
        super(message);
        this.errorCode = errorCode;
    }
}
