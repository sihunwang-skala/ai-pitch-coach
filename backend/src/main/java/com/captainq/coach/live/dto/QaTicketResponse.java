package com.captainq.coach.live.dto;

// 음성 문답 일회용 접속권. 화면은 wss …/qa/ws/voice에 연결한 직후 10초 안에 {"cmd":"AUTH","ticket": ticket}을 보냄.
// expiresIn초(보통 120) 안에 한 번만 쓸 수 있어서 다시 연결할 때는 새로 받음
public record QaTicketResponse(String ticket, Integer expiresIn) {
}
