package com.captainq.coach.document;

// 올린 문서를 열어 쪽·장 수를 셌는지. 값은 프론트 types/api.ts의 ExtractStatus와 같아야 함
// 새로 올린 파일은 올릴 때 바로 DONE (못 열면 업로드를 막음). PENDING·FAILED는 이 기능 전에 올린 파일에만 남음 (DocumentService.getDocuments)
public enum ExtractStatus {
    PENDING, DONE, FAILED
}
