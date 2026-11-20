package com.captainq.coach.video;

// 영상 올리기 상태 — 프론트 VideoStatus와 같은 값
public enum VideoStatus {
    PENDING,   // 업로드 주소만 받음 (아직 S3에 있는지 모름)
    UPLOADED   // 완료 확인에서 S3에 실제로 있고 크기도 맞는 것을 확인함
}
