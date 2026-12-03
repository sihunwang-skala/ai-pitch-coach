package com.captainq.coach.global.storage;

import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.services.s3.model.S3Exception;

/**
 * 저장소에서 지우지 못함 (ObjectStorage.deleteOrThrow · deleteAll). 제안 삭제의 정리 작업이 이걸 보고 나중에 다시 시도함.
 * reason은 오류 종류만 (예 "ListObjectsV2:AccessDenied", "DeleteObjects:partial:AccessDenied") — 파일 키·내용은 넣지 않음
 */
public class StorageDeleteException extends RuntimeException {

    private static final int MAX_REASON = 100; // 정리 작업 표의 last_error 칸 길이

    private final String reason;

    public StorageDeleteException(String reason) {
        super(reason);
        this.reason = reason.length() <= MAX_REASON ? reason : reason.substring(0, MAX_REASON);
    }

    // S3 오류면 S3 오류 코드(AccessDenied 등), 아니면 예외 이름
    static StorageDeleteException of(String action, SdkException e) {
        String code = e instanceof S3Exception s3 && s3.awsErrorDetails() != null && s3.awsErrorDetails().errorCode() != null
                ? s3.awsErrorDetails().errorCode()
                : e.getClass().getSimpleName();
        return new StorageDeleteException(action + ":" + code);
    }

    public String getReason() {
        return reason;
    }
}
