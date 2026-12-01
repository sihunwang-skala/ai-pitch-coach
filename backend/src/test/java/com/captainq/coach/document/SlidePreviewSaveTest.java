package com.captainq.coach.document;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 장표 그림 수 저장을 임시 PostgreSQL에서 확인 (#171 지원 님).
 * 자료를 다시 올린 뒤 늦게 끝난 옛 버전 작업이 새 파일의 정보(이름·위치·버전·쪽 수)와 그림 상태를 건드리지 않는지,
 * 다시 올리기와 겹쳤을 때 차례가 서는지. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class SlidePreviewSaveTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    private static ConfigurableApplicationContext app;
    private static ProposalRepository proposalRepository;
    private static DocumentRepository documentRepository;
    private static DocumentService documentService;
    private static TransactionTemplate tx;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000"); // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
        proposalRepository = app.getBean(ProposalRepository.class);
        documentRepository = app.getBean(DocumentRepository.class);
        documentService = app.getBean(DocumentService.class);
        tx = new TransactionTemplate(app.getBean(PlatformTransactionManager.class));
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @Test
    void 다시_올린_뒤_늦게_끝난_옛_버전_작업은_새_파일_정보와_그림_상태를_건드리지_않음() {
        Long id = slidesV1();
        replaceWithV2(id);

        assertThat(documentService.saveSlidePreview(id, 1, 5)).isFalse(); // v1 작업이 이제야 끝남 → 저장 안 됨

        assertV2Untouched(id, null);

        // v2 작업이 끝나면 그 그림 수만 들어가고 파일 정보는 그대로
        assertThat(documentService.saveSlidePreview(id, 2, 7)).isTrue();
        assertV2Untouched(id, 7);
    }

    /**
     * 지원 님이 짚은 순서: v1 작업이 문서를 읽은 뒤(같은 트랜잭션) → v2 올리기가 커밋 → v1 작업이 저장.
     * 예전(읽어서 고치기)에는 읽어 둔 v1 값으로 모든 칸을 다시 써서 v2의 이름·위치·버전이 v1로 돌아갔음
     */
    @Test
    void 옛_버전을_읽어_둔_트랜잭션에서_저장해도_그_사이에_올라온_새_파일을_덮지_않음() {
        Long id = slidesV1();

        Boolean saved = tx.execute(status -> {
            assertThat(documentRepository.findById(id).orElseThrow().getVersion()).isEqualTo(1); // v1을 읽어 둠
            replaceInOtherThread(id); // 그 사이에 v2 올리기가 커밋됨
            return documentService.saveSlidePreview(id, 1, 5);
        });

        assertThat(saved).isFalse();
        assertV2Untouched(id, null);
    }

    @Test
    void 다시_올리기가_줄을_잡고_있으면_그림_수_저장은_기다렸다가_버전이_바뀐_것을_보고_그만둠() throws Exception {
        Long id = slidesV1();
        CountDownLatch locked = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);

        // 다시 올리기: 줄을 잠그고 v2로 바꾼 채 커밋을 미룸
        CompletableFuture<Void> upload = CompletableFuture.runAsync(() -> tx.executeWithoutResult(status -> {
            Document document = documentRepository.findByIdForUpdate(id).orElseThrow();
            document.replaceFile("새 발표.pptx", "proposals/1/SLIDES/v2.pptx");
            document.markExtracted(7);
            documentRepository.flush();
            locked.countDown();
            await(release);
        }));
        assertThat(locked.await(10, TimeUnit.SECONDS)).isTrue();

        // 그 사이에 v1 작업이 끝나 저장하려 함 → 줄이 잠겨 있어 기다림
        CompletableFuture<Boolean> save = CompletableFuture.supplyAsync(() -> documentService.saveSlidePreview(id, 1, 5));
        assertThatThrownBy(() -> save.get(700, TimeUnit.MILLISECONDS))
                .isInstanceOf(java.util.concurrent.TimeoutException.class);

        release.countDown();
        upload.get(10, TimeUnit.SECONDS);

        assertThat(save.get(10, TimeUnit.SECONDS)).isFalse(); // 커밋된 v2를 보고 저장하지 않음 → 큐가 v1 그림을 지움
        assertV2Untouched(id, null);
    }

    @Test
    void 그림_수가_먼저_저장됐으면_다시_올릴_때_그_값을_읽음() { // 그래야 올리기가 옛 그림을 지울 수 있음
        Long id = slidesV1();
        assertThat(documentService.saveSlidePreview(id, 1, 5)).isTrue();

        Integer previous = tx.execute(status ->
                documentRepository.findByIdForUpdate(id).orElseThrow().getPreviewPages());

        assertThat(previous).isEqualTo(5);
    }

    @Test
    void 지워진_문서의_그림_수는_저장하지_않음() {
        Long id = slidesV1();
        tx.executeWithoutResult(status -> documentRepository.deleteById(id));

        assertThat(documentService.saveSlidePreview(id, 1, 5)).isFalse();
    }

    // 발표 자료 v1 (5장, 그림 없음)
    private static Long slidesV1() {
        return tx.execute(status -> {
            Proposal proposal = proposalRepository.save(Proposal.builder().title("그림 시험").build());
            Document document = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/1/SLIDES/v1.pptx");
            document.markExtracted(5);
            return documentRepository.save(document).getId();
        });
    }

    // 다시 올림: v2 (7장)
    private static void replaceWithV2(Long id) {
        tx.executeWithoutResult(status -> {
            Document document = documentRepository.findByIdForUpdate(id).orElseThrow();
            document.replaceFile("새 발표.pptx", "proposals/1/SLIDES/v2.pptx");
            document.markExtracted(7);
        });
    }

    private static void replaceInOtherThread(Long id) {
        try {
            CompletableFuture.runAsync(() -> replaceWithV2(id)).get(10, TimeUnit.SECONDS);
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    private static void await(CountDownLatch latch) {
        try {
            if (!latch.await(10, TimeUnit.SECONDS)) {
                throw new IllegalStateException("시간 초과");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(e);
        }
    }

    // v2의 파일 정보가 그대로인지와 그림 수
    private static void assertV2Untouched(Long id, Integer previewPages) {
        Document document = documentRepository.findById(id).orElseThrow();
        assertThat(document.getVersion()).isEqualTo(2);
        assertThat(document.getFileName()).isEqualTo("새 발표.pptx");
        assertThat(document.getStorageKey()).isEqualTo("proposals/1/SLIDES/v2.pptx");
        assertThat(document.getPageCount()).isEqualTo(7);
        assertThat(document.getExtractStatus()).isEqualTo(ExtractStatus.DONE);
        assertThat(document.getPreviewPages()).isEqualTo(previewPages);
    }
}
