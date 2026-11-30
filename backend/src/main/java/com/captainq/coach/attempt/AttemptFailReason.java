package com.captainq.coach.attempt;

// 분석 실패 이유 — 프론트 AttemptFailReason과 같은 값. 엔진의 원래 실패 코드(예 MediaUrlExpired)는 로그에만 남김
// 실패 화면은 이유만 보여 주고, "다시 올리기"는 실패한 회차를 지우고(DELETE) 새 회차를 만드는 길 하나 (따로 재분석 API 없음)
public enum AttemptFailReason {
    UPLOAD_INCOMPLETE,  // 영상이 끝까지 안 올라감 (지금은 완료 확인에서 409로 막고 다시 올리게 해서 예비용)
    VIDEO_URL_EXPIRED,  // 분석 대기가 길어 영상 주소가 만료됐고, 자동으로 다시 요청한 것도 실패
    VIDEO_TOO_LONG,     // 영상이 엔진 길이 상한(MAX_VIDEO_MIN, 기본 20분)을 넘음 — 같은 영상을 다시 올려도 같은 결과
    VIDEO_UNREADABLE,   // 엔진이 영상 길이를 재지 못함(깨진 파일·읽을 수 없는 형식) — mp4로 다시 올려야 함
    ANALYSIS_FAILED;    // 그 밖의 엔진 분석 실패 (엔진이 작업을 모름, 리포트를 못 읽음, 제한 시간 초과 포함)

    /**
     * 엔진 실패 코드(error.code = 엔진 예외 이름) → 화면에 보여 줄 이유.
     * 왜 나누나: 모두 ANALYSIS_FAILED면 "다시 올려 주세요"가 떠서, 너무 긴 영상을 그대로 다시 올리게 됨.
     * 영상 주소 만료(MediaUrlExpired)는 여기서 다루지 않음 — 다시 요청할지부터 정해야 해서 AttemptAnalysisService가 따로 봄
     */
    public static AttemptFailReason fromEngineCode(String code) {
        if ("VideoTooLong".equals(code)) {
            return VIDEO_TOO_LONG;
        }
        if ("VideoLengthUnknown".equals(code)) {
            return VIDEO_UNREADABLE;
        }
        return ANALYSIS_FAILED;
    }
}
