package com.captainq.coach.practice;

// 부분 연습 상태 (C6 상태 표). UPLOADING에서 녹음을 올리고, ANALYZING은 임대(180초) 동안만 유효
public enum PracticeStatus {
    UPLOADING,
    ANALYZING,
    DONE,
    FAILED
}
