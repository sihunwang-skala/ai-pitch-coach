package com.captainq.coach.auth.dto;

// DELETE /api/auth/me — 회원 탈퇴. 비밀번호가 있는 계정(이메일 가입)은 password를 꼭 보냄. 구글로만 가입한 계정은 비워도 됨 (본문 없이도 됨)
public record WithdrawRequest(String password) {
}
