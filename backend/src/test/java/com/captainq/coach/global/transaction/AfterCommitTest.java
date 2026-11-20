package com.captainq.coach.global.transaction;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

// 커밋 뒤에 할 일이 커밋 전에는 안 돌고, 커밋 뒤에만 도는지
class AfterCommitTest {

    private final List<String> done = new ArrayList<>();

    @AfterEach
    void tearDown() {
        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }

    @Test
    void 트랜잭션_밖이면_바로_실행() {
        AfterCommit.run(() -> done.add("지움"));

        assertThat(done).containsExactly("지움");
    }

    @Test
    void 트랜잭션_안이면_커밋_뒤에_실행() {
        TransactionSynchronizationManager.initSynchronization(); // @Transactional 안에 있는 것처럼

        AfterCommit.run(() -> done.add("지움"));
        assertThat(done).isEmpty(); // 아직 커밋 전

        TransactionSynchronizationManager.getSynchronizations().forEach(TransactionSynchronization::afterCommit);
        assertThat(done).containsExactly("지움");
    }
}
