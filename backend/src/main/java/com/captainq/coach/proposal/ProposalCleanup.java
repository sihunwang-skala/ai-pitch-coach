package com.captainq.coach.proposal;

import org.springframework.transaction.annotation.Transactional;
import com.captainq.coach.document.DocumentStorage;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageProperties;
import com.captainq.coach.global.storage.StorageDeleteException;
import com.captainq.coach.global.transaction.AfterCommit;
import com.captainq.coach.live.QaTalkClient;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoStatus;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.PageRequest;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * 제안 삭제 뒤 정리 작업 (보안 점검표 3번, #256 지원 님 리뷰).
 * 지울 파일 키·폴더와 Q&A 발표를 제안 삭제와 같은 트랜잭션에서 proposal_cleanup_task에 적고(schedule), 커밋 뒤 바로 한 번 지움.
 * 성공한 줄은 지우고, 실패하면(S3 목록 권한 없음, DeleteObjects 일부 실패, Q&A 연결 실패 등) 횟수·오류 종류를 남겨 주기 작업(retryDue)이 다시 함.
 * 반복 실패도 간격을 두고 재시도한다. 성공 영수증에는 파일 키나 외부 식별자를 저장하지 않는다.
 *
 * 커밋 뒤(afterCommit)에는 원래 트랜잭션이 끝나서 줄을 고치려면 새 트랜잭션(REQUIRES_NEW)이 필요함.
 * 바깥 요청(S3·Q&A)은 트랜잭션 밖에서 하고, 결과만 새 트랜잭션으로 저장. 같은 작업이 두 번 돌아도 지우기는 결과가 같아 괜찮음 (백엔드가 여러 개여도)
 */
@Slf4j
@Component
public class ProposalCleanup {

    static final int MAX_ATTEMPTS = 10;   // 5분부터 두 배씩, 최대 6시간 간격 → 대략 이틀 동안 다시 시도
    private static final int BATCH_SIZE = 100; // 주기 작업 한 번에 집는 줄 수
    // 업로드 주소가 끝난 뒤 이만큼 더 기다렸다가 늦게 온 영상을 지움. S3는 서명 만료를 요청을 시작할 때만 보므로,
    // 만료 직전에 시작한 PUT은 만료 뒤에 끝날 수 있음 → 전송 시간 여유. 보통의 업로드를 빨리 치우는 값일 뿐 끝을 보장하지 않음
    // (영상 한도 3GiB를 2시간 안에 올리려면 약 3.6Mbps가 필요하고, 1Mbps면 약 7시간). 이보다 늦게 끝난 전송·완료 뒤 같은 주소로 다시 올린 것은 하루 한 번 도는 OrphanVideoSweeper가 회수 (#290 리뷰)
    static final Duration LATE_UPLOAD_MARGIN = Duration.ofHours(2);

    private final ProposalCleanupTaskRepository repository;
    private final ObjectStorage objectStorage;
    private final DocumentStorage documentStorage;
    private final QaTalkClient qaTalkClient;
    private final EngineClient engineClient;
    private final boolean deployed;
    private final Duration uploadUrlTtl; // 업로드 주소(presigned PUT) 유효 시간 (storage.upload-url-ttl, 15분)
    private final TransactionTemplate newTransaction;

    public ProposalCleanup(ProposalCleanupTaskRepository repository, ObjectStorage objectStorage,
                           DocumentStorage documentStorage, QaTalkClient qaTalkClient, EngineClient engineClient,
                           StorageProperties storageProperties, PlatformTransactionManager transactionManager,
                           @Value("${auth.production:${storage.s3.enabled:false}}") boolean deployed) {
        this.repository = repository;
        this.objectStorage = objectStorage;
        this.documentStorage = documentStorage;
        this.qaTalkClient = qaTalkClient;
        this.engineClient = engineClient;
        this.deployed = deployed;
        this.uploadUrlTtl = storageProperties.uploadUrlTtl();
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

    public void scheduleVideoUploadCleanup(Long proposalId, String key, LocalDateTime expiresAt) {
        scheduleLater(List.of(ProposalCleanupTask.notBefore(proposalId, ProposalCleanupKind.OBJECT_KEY,
                key, expiresAt.plus(LATE_UPLOAD_MARGIN))));
    }

    /**
     * 제안을 지울 때 업로드 주소가 아직 살아 있을 수 있는 영상의 회차 폴더(videos/{회차}/)를 "늦게 한 번 더 지우기" 작업으로 (#256 지원 님 승인 코멘트).
     * 이미 보내는 중이던 영상은 첫 폴더 정리가 끝난 뒤에 도착할 수 있음. 첫 정리 작업과 따로 남김.
     * 대상: 완료 확인 전(PENDING) 영상, 또는 주소를 받은 지 유효 시간이 안 지난 영상(완료 뒤에도 같은 주소로 다시 PUT 할 수 있음).
     * 시각: 삭제 시각 + 유효 시간 + LATE_UPLOAD_MARGIN (주소는 삭제 전에만 받을 수 있음). 그 뒤로는 그 주소로 새 PUT을 시작할 수 없고(S3가 만료로 거절),
     * 만료 전에 시작한 PUT도 여유 안에 끝남. 제안이 지워져 새 주소도 못 받으니 그 뒤 한 번 지우면 끝
     */
    public List<ProposalCleanupTask> lateVideoFolderTasks(Long proposalId, List<Video> videos) {
        LocalDateTime now = LocalDateTime.now();
        Set<Long> attemptIds = new LinkedHashSet<>();
        for (Video video : videos) {
            LocalDateTime issuedAt = video.getCreatedAt(); // 영상 줄을 만든 트랜잭션에서 주소를 서명함 (VideoService.requestUpload)
            boolean urlMayBeLive = issuedAt == null || issuedAt.plus(uploadUrlTtl).isAfter(now);
            if (video.getStatus() == VideoStatus.PENDING || urlMayBeLive) {
                attemptIds.add(video.getAttempt().getId());
            }
        }
        // 주소는 늦어도 지금(삭제 시각)까지만 받을 수 있음 → 지금 + 유효 시간 + 여유면 어느 주소든 끝남 (주소를 일찍 받은 영상은 여유가 더 큼)
        LocalDateTime at = now.plus(uploadUrlTtl).plus(LATE_UPLOAD_MARGIN);
        return attemptIds.stream()
                .map(attemptId -> ProposalCleanupTask.notBefore(proposalId, ProposalCleanupKind.OBJECT_FOLDER,
                        "videos/" + attemptId + "/", at))
                .toList();
    }

    /**
     * 부분 연습 녹음 폴더(practices/{회차}/)도 영상과 같은 이유로 주소가 끝난 뒤 한 번 더 지움 (W-B5 C6).
     * 대상은 PracticeRepository.findAttemptIdsWithLiveUpload가 고른 회차 (아직 올리는 중이거나 주소를 받은 지 유효 시간이 안 지남)
     */
    public List<ProposalCleanupTask> latePracticeFolderTasks(Long proposalId, List<Long> attemptIds) {
        LocalDateTime at = LocalDateTime.now().plus(uploadUrlTtl).plus(LATE_UPLOAD_MARGIN);
        return attemptIds.stream()
                .map(attemptId -> ProposalCleanupTask.notBefore(proposalId, ProposalCleanupKind.OBJECT_FOLDER,
                        "practices/" + attemptId + "/", at))
                .toList();
    }

    // 이 시각보다 뒤에 주소를 받은 녹음은 아직 주소가 살아 있음 (지금 - 업로드 주소 유효 시간)
    public LocalDateTime uploadUrlLiveSince() {
        return LocalDateTime.now().minus(uploadUrlTtl);
    }

    // 정해 둔 시각 뒤에 할 작업을 같은 트랜잭션으로 저장만 함 (커밋 뒤 바로 하지 않음). 그 시각이 되면 주기 작업(retryDue)이 집음
    public void scheduleLater(List<ProposalCleanupTask> tasks) {
        if (!tasks.isEmpty()) {
            repository.saveAll(tasks);
        }
    }

    @Transactional
    public void engineReport(Long proposalId, String reportId) {
        schedule(List.of(ProposalCleanupTask.of(proposalId, ProposalCleanupKind.ENGINE_REPORT, reportId)));
    }

    @Transactional
    public void engineProject(Long proposalId, String projectId) {
        schedule(List.of(ProposalCleanupTask.of(proposalId, ProposalCleanupKind.ENGINE_PROJECT, projectId)));
    }

    public void scheduleStagingRecheck(Long proposalId) {
        LocalDateTime afterExpiry = LocalDateTime.now().plus(uploadUrlTtl).plus(LATE_UPLOAD_MARGIN);
        scheduleLater(List.of(ProposalCleanupTask.notBefore(proposalId, ProposalCleanupKind.OBJECT_FOLDER,
                "proposals/staging/" + proposalId + "/", afterExpiry)));
    }

    @Scheduled(initialDelay = 60000, fixedDelay = 900000)
    public void reportBacklog() {
        var backlog = repository.backlog(MAX_ATTEMPTS);
        if (backlog.getPending() > 0) {
            log.info("제안 정리 대기: pending={} repeatedFailures={} oldest={}",
                    backlog.getPending(), backlog.getRepeatedFailures(), backlog.getOldest());
        }
    }

    // 남은 작업 다시 하기 (커밋 뒤 바로 한 번 한 것이 실패했거나, 그 전에 서버가 꺼진 것)
    @Scheduled(initialDelayString = "${proposal-cleanup.retry-interval-ms}", fixedDelayString = "${proposal-cleanup.retry-interval-ms}")
    public void retryDue() {
        List<Long> ids = newTransaction.execute(status ->
                repository.findDueIds(LocalDateTime.now(), PageRequest.of(0, BATCH_SIZE)));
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
                repository.recordCompletion(id, LocalDateTime.now());
                repository.deleteById(id);
                return;
            }
            repository.findById(id).ifPresent(found -> {
                found.recordFailure(error, LocalDateTime.now());
                if (found.getAttempts() >= MAX_ATTEMPTS) {
                    log.warn("제안 정리 작업 반복 실패 (계속 재시도, 운영 확인 필요): taskId={} proposalId={} kind={} error={}",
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
                    QaResult result = qaTalkClient.deleteTalk(task.getTarget());
                    // 로컬 시연은 Q&A 서버 없이 쓸 수 있다. 배포에서는 주소 누락 시 삭제 확인을 보류한다.
                    boolean localDisabled = !deployed && result == QaResult.DISABLED;
                    if (result != QaResult.OK && !localDisabled) {
                        return "QA:" + result;
                    }
                }
                case ENGINE_REPORT -> {
                    if (!engineClient.deleteReport(task.getTarget())) return "ENGINE:REPORT_FAILED";
                }
                case ENGINE_PROJECT -> {
                    if (!engineClient.deleteProject(task.getTarget())) return "ENGINE:PROJECT_FAILED";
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
