package com.captainq.coach.global.transaction;

import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

/**
 * 커밋이 끝난 뒤에 할 일 (예: DB 줄을 지운 뒤 저장소 파일 지우기).
 * 파일 지우기처럼 되돌릴 수 없는 일을 커밋 전에 하면, 커밋이 실패했을 때 DB 줄은 남고 파일만 사라짐 → 커밋 뒤로 미룬다.
 * 트랜잭션 밖(단위 테스트 등)에서 부르면 바로 실행한다.
 * 넘기는 일은 예외를 던지지 않게 (커밋은 이미 끝났는데 요청이 실패로 보임). ObjectStorage·DocumentStorage의 delete는 로그만 남김
 */
public final class AfterCommit {

    private AfterCommit() {
    }

    public static void run(Runnable action) {
        if (!TransactionSynchronizationManager.isSynchronizationActive()) {
            action.run();
            return;
        }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCommit() {
                action.run();
            }
        });
    }
}
