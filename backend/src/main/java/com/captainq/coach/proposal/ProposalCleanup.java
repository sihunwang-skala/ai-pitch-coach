package com.captainq.coach.proposal;

import com.captainq.coach.document.DocumentStorage;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import com.captainq.coach.global.transaction.AfterCommit;
import com.captainq.coach.live.QaTalkClient;
import com.captainq.coach.live.QaTalkClient.QaResult;
import lombok.extern.slf4j.Slf4j;
import org.springframework.data.domain.PageRequest;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 제안 삭제 뒤 정리 작업 (보안 점검표 3번, #256 지원 님 리뷰).
 * 지울 파일 키·폴더와 Q&A 발표를 제안 삭제와 같은 트랜잭션에서 proposal_cleanup_task에 적고(schedule), 커밋 뒤 바로 한 번 지움.
 * 성공한 줄은 지우고, 실패하면(S3 목록 권한 없음, DeleteObjects 일부 실패, Q&A 연결 실패 등) 횟수·오류 종류를 남겨 주기 작업(retryDue)이 다시 함.
 * MAX_ATTEMPTS번 실패한 줄은 표에 남겨 두고 더 집지 않음 (사람이 last_error를 보고 확인).
 * 엔진 받아쓰기 세션은 넣음(deleteLiveSession이 실패를 알려 줌). 엔진 리포트·발표 건은 아직 안 넣음 — deleteReport·deleteProject가 실패를 알려 주지 않음
 *
 * 커밋 뒤(afterCommit)에는 원래 트랜잭션이 끝나서 줄을 고치려면 새 트랜잭션(REQUIRES_NEW)이 필요함.
 * 바깥 요청(S3·Q&A)은 트랜잭션 밖에서 하고, 결과만 새 트랜잭션으로 저장. 같은 작업이 두 번 돌아도 지우기는 결과가 같아 괜찮음 (백엔드가 여러 개여도)
 */
@Slf4j
@Component
public class ProposalCleanup {

    static final int MAX_ATTEMPTS = 10;   // 5분부터 두 배씩, 최대 6시간 간격 → 대략 이틀 동안 다시 시도
    private static final int BATCH_SIZE = 100; // 주기 작업 한 번에 집는 줄 수

    private final ProposalCleanupTaskRepository repository;
    private final ObjectStorage objectStorage;
    private final DocumentStorage documentStorage;
    private final QaTalkClient qaTalkClient;
    private final EngineClient engineClient;
    private final TransactionTemplate newTransaction;

    public ProposalCleanup(ProposalCleanupTaskRepository repository, ObjectStorage objectStorage,
                           DocumentStorage documentStorage, QaTalkClient qaTalkClient, EngineClient engineClient,
                           PlatformTransactionManager transactionManager) {
        this.repository = repository;
        this.objectStorage = objectStorage;
        this.documentStorage = documentStorage;
        this.qaTalkClient = qaTalkClient;
        this.engineClient = engineClient;
        this.newTransaction = new TransactionTemplate(transactionManager);
        this.newTransaction.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRES_NEW);
    }

    // 제안 삭제 트랜잭션 안에서 부름: 작업을 같은 트랜잭션으로 저장 → 삭제가 롤백되면 작업도 없음. 커밋 뒤 바로 한 번 실행
    public void schedule(List<ProposalCleanupTask> tasks) {
        if (tasks.isEmpty()) {
            return;
        }
        List<Long> ids = repository.saveAll(tasks).stream().map(ProposalCleanupTask::getId).toList();
        AfterCommit.run(() -> ids.forEach(this::runSafely));
    }

    // 남은 작업 다시 하기 (커밋 뒤 바로 한 번 한 것이 실패했거나, 그 전에 서버가 꺼진 것)
    @Scheduled(initialDelayString = "${proposal-cleanup.retry-interval-ms}", fixedDelayString = "${proposal-cleanup.retry-interval-ms}")
    public void retryDue() {
        List<Long> ids = newTransaction.execute(status ->
                repository.findDueIds(MAX_ATTEMPTS, LocalDateTime.now(), PageRequest.of(0, BATCH_SIZE)));
        if (ids != null && !ids.isEmpty()) {
            log.info("남은 제안 정리 작업 다시 시도: count={}", ids.size());
            ids.forEach(this::runSafely);
        }
    }

    // 작업 하나. 커밋 뒤에 불려서 예외를 밖으로 내지 않음 (AfterCommit 규칙)
    private void runSafely(Long id) {
        try {
            run(id);
        } catch (RuntimeException e) { // 작업 줄 읽기·저장(DB) 실패 — 줄이 남아 있으면 주기 작업이 다시 함
            log.warn("제안 정리 작업을 처리하지 못함: taskId={} error={}", id, e.getClass().getSimpleName());
        }
    }

    void run(Long id) {
        ProposalCleanupTask task = newTransaction.execute(status -> repository.findById(id).orElse(null));
        if (task == null) { // 다른 쪽(주기 작업·다른 서버)이 이미 끝냄
            return;
        }
        String error = execute(task);
        newTransaction.executeWithoutResult(status -> {
            if (error == null) {
                repository.deleteById(id);
                return;
            }
            repository.findById(id).ifPresent(found -> {
                found.recordFailure(error, LocalDateTime.now());
                if (found.getAttempts() >= MAX_ATTEMPTS) {
                    log.warn("제안 정리 작업을 그만둠 (사람이 확인): taskId={} proposalId={} kind={} error={}",
                            id, found.getProposalId(), found.getKind(), error);
                } else {
                    log.warn("제안 정리 작업 실패, 나중에 다시: taskId={} kind={} attempts={} error={}",
                            id, found.getKind(), found.getAttempts(), error);
                }
            });
        });
    }

    // 실제로 지움. 성공이면 null, 실패면 오류 종류 (키·내용은 안 넣음)
    private String execute(ProposalCleanupTask task) {
        try {
            switch (task.getKind()) {
                case OBJECT_KEY -> objectStorage.deleteOrThrow(task.getTarget());
                case OBJECT_FOLDER -> objectStorage.deleteAll(task.getTarget());
                case DOCUMENT_KEY -> documentStorage.deleteOrThrow(task.getTarget());
                case QA_TALK -> {
                    // 끝: OK(지움·이미 없음 unknown_talk), DISABLED(Q&A 주소가 없는 서버 = 이 서버로 Q&A 발표를 만든 적 없음)
                    // 실패로 남김: FAILED(연결 실패·5xx), REJECTED(403 토큰 거절 등 — 고친 뒤 다시 하면 지워지게, #256 지원 님 리뷰)
                    QaResult result = qaTalkClient.deleteTalk(task.getTarget());
                    if (result != QaResult.OK && result != QaResult.DISABLED) {
                        return "QA:" + result;
                    }
                }
                case ENGINE_LIVE_SESSION -> {
                    if (!engineClient.deleteLiveSession(task.getTarget())) {
                        return "ENGINE:LIVE_SESSION_FAILED";
                    }
                }
            }
            return null;
        } catch (StorageDeleteException e) {
            return e.getReason();
        } catch (RuntimeException e) {
            return e.getClass().getSimpleName();
        }
    }
}
