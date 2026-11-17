package com.captainq.coach.attempt;

// 영상을 어떻게 얻었는지 — 파일 업로드 / 앱에서 바로 녹화 (실시간 촬영 대비)
public enum VideoSource {
    UPLOAD,     // 우리 앱에서 파일 업로드
    RECORDING,  // 우리 앱에서 바로 녹화
    ENGINE      // 엔진 화면에서 올리거나 녹화한 뒤 가져옴
}
