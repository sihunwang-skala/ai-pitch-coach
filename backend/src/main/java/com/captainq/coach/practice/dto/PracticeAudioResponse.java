package com.captainq.coach.practice.dto;

// 이번 녹음 다시 듣기 200 { url } (받기 주소, 기존 유효 시간). 주소는 로그·DB에 남기지 않음
public record PracticeAudioResponse(String url) {
}
