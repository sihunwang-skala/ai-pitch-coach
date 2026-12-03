package com.captainq.coach.practice;

/**
 * 분석 접수 전에 트랜잭션 밖에서 복사해 둔 녹음 (key)과 그 실제 크기 (size).
 * PracticeStore.claim이 처음 접수일 때만 이 키를 고정하고, 쓰지 않으면 PracticeService가 지움
 */
record FrozenAudio(String key, long size) {
}
