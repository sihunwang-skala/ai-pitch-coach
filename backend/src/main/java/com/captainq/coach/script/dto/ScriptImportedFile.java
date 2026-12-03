package com.captainq.coach.script.dto;

import java.time.LocalDateTime;

// 마지막으로 올린 발표 대본 (ScriptView.importedFile). 파일은 저장하지 않아서 이름과 올린 때만 남김 (V13)
public record ScriptImportedFile(
        String fileName,         // 올린 파일 이름 그대로
        LocalDateTime importedAt // 올린 때 (한국 시간, 예 2026-12-04T14:20:00)
) {}
