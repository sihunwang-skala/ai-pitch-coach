package com.captainq.coach.proposal;

import com.captainq.coach.document.DocumentStorage;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import com.captainq.coach.live.QaTalkClient;
import com.captainq.coach.live.QaTalkClient.QaResult;
import org.junit.jupiter.api.Test;
import org.springframework.data.domain.Pageable;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.transaction.PlatformTransactionManager;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 제안 삭제 뒤 정리 작업: 성공하면 줄을 지우고, 실패하면 횟수·오류 종류를 남겨 다시 시도 (#256 지원 님 리뷰).
 * 트랜잭션 밖(단위 시험)이라 schedule은 바로 실행됨 (AfterCommit 규칙)
 */
class ProposalCleanupTest {

    private final ProposalCleanupTaskRepository repository = mock(ProposalCleanupTaskRepository.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final DocumentStorage documentStorage = mock(DocumentStorage.class);
    private final QaTalkClient qaTalkClient = mock(QaTalkClient.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final ProposalCleanup cleanup = new ProposalCleanup(repository, objectStorage, documentStorage, qaTalkClient,
            engineClient, mock(PlatformTransactionManager.class));

    @Test
    void 목록_보기_권한이_없어_폴더를_못_지우면_작업이_남고_횟수와_오류_종류를_기록() {
        ProposalCleanupTask task = saved(1L, ProposalCleanupKind.OBJECT_FOLDER, "proposals/7/");
        doThrow(new StorageDeleteException("ListObjectsV2:AccessDenied")).when(objectStorage).deleteAll("proposals/7/");

        cleanup.schedule(List.of(task));

        verify(repository, never()).deleteById(anyLong());
        assertThat(task.getAttempts()).isEqualTo(1);
        assertThat(task.getLastError()).isEqualTo("ListObjectsV2:AccessDenied");
        assertThat(task.getNextAttemptAt()).isAfter(LocalDateTime.now().plusMinutes(4)); // 5분 뒤 다시
    }

    @Test
    void 일부만_지워져도_작업이_남음() { // DeleteObjects 응답의 errors
        ProposalCleanupTask task = saved(2L, ProposalCleanupKind.OBJECT_FOLDER, "slides/7/");
        doThrow(new StorageDeleteException("DeleteObjects:partial:AccessDenied")).when(objectStorage).deleteAll("slides/7/");

        cleanup.schedule(List.of(task));

        verify(repository, never()).deleteById(anyLong());
        assertThat(task.getLastError()).isEqualTo("DeleteObjects:partial:AccessDenied");
    }

    @Test
    void 지우면_작업_줄도_지움() {
        ProposalCleanupTask key = saved(3L, ProposalCleanupKind.OBJECT_KEY, "videos/3/12/original.mp4");
        ProposalCleanupTask document = saved(4L, ProposalCleanupKind.DOCUMENT_KEY, "proposals/7/RFP/v1.pdf");

        cleanup.schedule(List.of(key, document));

        verify(objectStorage).deleteOrThrow("videos/3/12/original.mp4");
        verify(documentStorage).deleteOrThrow("proposals/7/RFP/v1.pdf");
        verify(repository).deleteById(3L);
        verify(repository).deleteById(4L);
    }

    @Test
    void Q와A_연결이_실패하면_남기고_이미_없는_발표는_끝() {
        ProposalCleanupTask failed = saved(5L, ProposalCleanupKind.QA_TALK, "attempt-3");
        ProposalCleanupTask gone = saved(6L, ProposalCleanupKind.QA_TALK, "live-1");
        when(qaTalkClient.deleteTalk("attempt-3")).thenReturn(QaResult.FAILED);
        when(qaTalkClient.deleteTalk("live-1")).thenReturn(QaResult.OK); // unknown_talk도 OK로 옴

        cleanup.schedule(List.of(failed, gone));

        assertThat(failed.getLastError()).isEqualTo("QA:FAILED");
        verify(repository, never()).deleteById(5L);
        verify(repository).deleteById(6L);
    }

    @Test
    void Q와A가_토큰을_거절하면_대상과_오류를_남기고_고친_뒤_다시_하면_지움() { // #256 지원 님 P2 — 403도 완료가 아님
        ProposalCleanupTask task = saved(8L, ProposalCleanupKind.QA_TALK, "live-9");
        when(qaTalkClient.deleteTalk("live-9")).thenReturn(QaResult.REJECTED);

        cleanup.schedule(List.of(task));

        verify(repository, never()).deleteById(8L);
        assertThat(task.getTarget()).isEqualTo("live-9");
        assertThat(task.getAttempts()).isEqualTo(1);
        assertThat(task.getLastError()).isEqualTo("QA:REJECTED");

        when(qaTalkClient.deleteTalk("live-9")).thenReturn(QaResult.OK); // 토큰을 고침
        cleanup.run(8L);

        verify(repository).deleteById(8L);
    }

    @Test
    void Q와A_주소가_없는_서버면_보낼_곳이_없어_끝() {
        ProposalCleanupTask task = saved(9L, ProposalCleanupKind.QA_TALK, "live-1");
        when(qaTalkClient.deleteTalk("live-1")).thenReturn(QaResult.DISABLED);

        cleanup.schedule(List.of(task));

        verify(repository).deleteById(9L);
    }

    @Test
    void 엔진_받아쓰기_세션을_못_지우면_남고_다시_성공하면_지움() { // #256 지원 님 P2 — 엔진 #269
        ProposalCleanupTask task = saved(10L, ProposalCleanupKind.ENGINE_LIVE_SESSION, "abc123def456");
        when(engineClient.deleteLiveSession("abc123def456")).thenReturn(false);

        cleanup.schedule(List.of(task));

        verify(repository, never()).deleteById(10L);
        assertThat(task.getLastError()).isEqualTo("ENGINE:LIVE_SESSION_FAILED");

        when(engineClient.deleteLiveSession("abc123def456")).thenReturn(true);
        cleanup.run(10L);

        verify(repository).deleteById(10L);
    }

    @Test
    void 주기_작업은_때가_된_작업을_다시_해서_성공하면_지움() {
        ProposalCleanupTask task = saved(7L, ProposalCleanupKind.OBJECT_FOLDER, "proposals/7/");
        when(repository.findDueIds(anyInt(), any(LocalDateTime.class), any(Pageable.class))).thenReturn(List.of(7L));

        cleanup.retryDue();

        verify(objectStorage).deleteAll("proposals/7/");
        verify(repository).deleteById(7L);
        assertThat(task.getAttempts()).isZero();
    }

    @Test
    void 다시_시도_간격은_두_배씩_최대_6시간() {
        ProposalCleanupTask task = ProposalCleanupTask.of(7L, ProposalCleanupKind.OBJECT_KEY, "k");
        LocalDateTime now = LocalDateTime.of(2026, 12, 2, 12, 0);

        task.recordFailure("e", now);
        assertThat(task.getNextAttemptAt()).isEqualTo(now.plusMinutes(5));
        task.recordFailure("e", now);
        assertThat(task.getNextAttemptAt()).isEqualTo(now.plusMinutes(10));
        for (int i = 0; i < 8; i++) {
            task.recordFailure("e", now);
        }
        assertThat(task.getAttempts()).isEqualTo(ProposalCleanup.MAX_ATTEMPTS);
        assertThat(task.getNextAttemptAt()).isEqualTo(now.plusHours(6));
    }

    // 저장된 것처럼 id를 붙이고, 저장소 가짜가 그 줄을 돌려주게
    private ProposalCleanupTask saved(Long id, ProposalCleanupKind kind, String target) {
        ProposalCleanupTask task = ProposalCleanupTask.of(7L, kind, target);
        ReflectionTestUtils.setField(task, "id", id);
        when(repository.findById(id)).thenReturn(Optional.of(task));
        when(repository.saveAll(any())).thenAnswer(invocation -> invocation.getArgument(0));
        return task;
    }
}
