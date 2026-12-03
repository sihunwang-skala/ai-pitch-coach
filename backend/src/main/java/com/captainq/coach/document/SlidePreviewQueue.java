package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.LinkedHashSet;
import com.captainq.coach.global.storage.ObjectStorage;
import jakarta.annotation.PreDestroy;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 장표 그림 만들기를 뒤에서 한 번에 하나씩 돌림 (12/1 승민 님·지원 님: 올리기 응답은 그대로 빠르게, Pod당 한 건씩).
 * 순서: 파일 읽기 → 장마다 그림을 만들어 ObjectStorage에 올림 → Document.previewPages 저장 (버전이 그대로일 때만).
 * 실패(LibreOffice 없음·시간 초과·못 여는 파일·저장소 장애)면 올린 그림을 지우고 previewPages는 null 그대로 → 화면은 제목만.
 * "준비 중" 상태는 따로 없음: 그림 수가 null이면 준비 중이거나 실패.
 * 같은 파일은 이 서버가 떠 있는 동안 한 번만 시도 — 실패한 파일을 스크립트 화면을 열 때마다 다시 돌리지 않게.
 * (서버가 다시 뜨면 스크립트 화면을 열 때 한 번 더 시도함 → 이 기능 전에 올린 자료, 바꾸는 도중에 꺼진 경우를 덮음)
 */
@Slf4j
@Component
public class SlidePreviewQueue {

    private final DocumentService documentService;
    private final DocumentStorage documentStorage;
    private final ObjectStorage objectStorage;
    private final SlidePreviewRenderer renderer;
    private final Set<String> pending = ConcurrentHashMap.newKeySet();
    private final LinkedHashSet<String> recent = new LinkedHashSet<>();

    // 실행기 하나 = 한 번에 하나. 서버가 꺼질 때 붙잡지 않게 데몬 스레드
    Executor executor = new ThreadPoolExecutor(1, 1, 0, TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(8), runnable -> {
        Thread thread = new Thread(runnable, "slide-preview");
        thread.setDaemon(true);
        return thread;
    }); // 시험에서는 바로 실행으로 바꿈

    public SlidePreviewQueue(DocumentService documentService, DocumentStorage documentStorage,
                             ObjectStorage objectStorage, SlidePreviewRenderer renderer) {
        this.documentService = documentService;
        this.documentStorage = documentStorage;
        this.objectStorage = objectStorage;
        this.renderer = renderer;
    }

    @PreDestroy
    void stop() {
        if (!(executor instanceof ExecutorService worker)) return;
        worker.shutdownNow();
        try {
            if (!worker.awaitTermination(10, TimeUnit.SECONDS)) {
                log.warn("서버 종료 전 장표 미리보기 정리를 완료하지 못함");
            }
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        }
    }

    /**
     * 그 제안의 발표 자료에 그림이 아직 없으면 만들기를 줄 세움. 바로 돌아옴 (부른 요청을 붙잡지 않음).
     * 발표 자료를 올린 직후(DocumentUploader)와 스크립트 화면을 열 때(ScriptLoader) 부름. 어떤 오류도 밖으로 던지지 않음
     */
    public void request(Long proposalId) {
        try {
            Optional<SlidePreviewSource> source = documentService.findSlidePreviewSource(proposalId);
            if (source.isEmpty() || source.get().preview().pages() != null) {
                return;
            }
            SlidePreview preview = source.get().preview();
            String key = preview.documentId() + "-" + preview.version();
            synchronized (recent) {
                if (recent.contains(key) || !pending.add(key)) return;
            }
            try {
                executor.execute(() -> process(key, source.get()));
            } catch (RejectedExecutionException full) {
                pending.remove(key);
            }
        } catch (RuntimeException e) {
            log.warn("장표 그림 만들기를 줄 세우지 못함: proposalId={}", proposalId, e);
        }
    }

    private void process(String key, SlidePreviewSource source) {
        try {
            for (int attempt = 0; attempt < 2; attempt++) {
                AtomicInteger uploaded = new AtomicInteger();
                boolean saved = false;
                try {
                    saved = DocumentWorker.QUEUE.background(() -> build(source, uploaded));
                    synchronized (recent) {
                        recent.add(key);
                        if (recent.size() > 256) recent.removeFirst();
                    }
                    return;
                } catch (BusinessException e) {
                    if (e.getErrorCode() != ErrorCode.DOCUMENT_PROCESSING_BUSY) throw e;
                    if (Thread.currentThread().isInterrupted()) return;
                    // Retry once here, then allow a later request.
                } finally {
                    // The conversion slot and private input file have been released before any S3 cleanup.
                    if (!saved && uploaded.get() > 0) {
                        // Allow the storage client to delete partial pages even when shutdown interrupted rendering.
                        boolean interrupted = Thread.interrupted();
                        try {
                            deleteImages(source.preview(), uploaded.get());
                        } finally {
                            if (interrupted) Thread.currentThread().interrupt();
                        }
                    }
                }
            }
        } finally {
            pending.remove(key);
        }
    }

    private boolean build(SlidePreviewSource source, AtomicInteger uploaded) {
        SlidePreview preview = source.preview();
        try (DocumentTempFile content = documentStorage.readToTempFile(source.storageKey())) { // 300MB까지라 임시 파일로
            int pages = renderer.render(source.fileName(), content.path(), source.pageCount(), (pageNo, jpeg) -> {
                objectStorage.put(preview.key(pageNo), jpeg, SlidePreview.CONTENT_TYPE);
                uploaded.set(pageNo);
            });
            // 바꾸는 사이에 자료를 다시 올렸거나 지웠으면 저장하지 않음 → 이 그림은 주인이 없으니 지움
            if (!documentService.saveSlidePreview(preview.documentId(), preview.version(), pages)) {
                return false;
            }
            log.info("장표 그림을 만듦: documentId={} version={} pages={}", preview.documentId(), preview.version(), pages);
            return true;
        } catch (RuntimeException e) {
            if (e instanceof BusinessException failure && failure.getErrorCode() == ErrorCode.DOCUMENT_PROCESSING_BUSY) {
                throw failure;
            }
            // 그림은 덤이라 실패해도 경고만. 파일 이름·내용은 로그에 남기지 않음
            log.warn("장표 그림을 만들지 못함 (화면은 제목만 보여 줌): documentId={} version={} 이유={}",
                    preview.documentId(), preview.version(), e.getMessage());
            return false;
        }
    }

    // 1..pages번 그림을 지움. ObjectStorage.delete는 못 지워도 던지지 않음
    private void deleteImages(SlidePreview preview, int pages) {
        for (int pageNo = 1; pageNo <= pages; pageNo++) {
            objectStorage.delete(preview.key(pageNo));
        }
    }
}
