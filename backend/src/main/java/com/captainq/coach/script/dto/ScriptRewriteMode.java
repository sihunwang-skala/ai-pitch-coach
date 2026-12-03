package com.captainq.coach.script.dto;

// AI로 고치기 방법 (프론트 types/api.ts의 ScriptRewriteMode). 이름을 엔진 mode에 그대로 보냄
public enum ScriptRewriteMode {
    REWRITE, // 이 장 다시 쓰기 (글이 비어 있으면 장표 글을 보고 새로 씀)
    SHORTER, // 더 짧게
    TONE     // 말투 바꾸기 (읽는 글투 → 말하는 말투, 존댓말 유지)
}
