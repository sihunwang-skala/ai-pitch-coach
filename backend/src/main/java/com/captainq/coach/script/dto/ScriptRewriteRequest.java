package com.captainq.coach.script.dto;

import jakarta.validation.constraints.NotNull;

// AI로 한 장 고치기 (POST). 고칠 글은 보내지 않음 — 서버에 저장된 그 장 글을 고침 (화면이 쓰던 글을 먼저 저장하고 부름)
public record ScriptRewriteRequest(
        @NotNull(message = "고치는 방법(mode)을 골라 주세요")
        ScriptRewriteMode mode
) {}
