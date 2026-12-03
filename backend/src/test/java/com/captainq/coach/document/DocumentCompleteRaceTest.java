package com.captainq.coach.document;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.document.dto.DocumentCompleteRequest;
import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.document.dto.DocumentUploadRequest;
import com.captainq.coach.script.ScriptImporter;
import com.captainq.coach.script.ScriptLoader;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import org.springframework.mock.web.MockMultipartFile;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 같은 첫 업로드의 완료 요청이 동시에 두 번 와도 (#175 지원 님 P1, 임시 PostgreSQL)
 * - 둘 다 같은 문서·버전 1을 돌려줌 (한쪽이 유일 제약에 걸려 500이 나지 않음)
 * - 기록된 원본이 지워지지 않고 계속 읽힘 (예전에는 뒤 요청이 같은 키를 '이전 파일'로 보고 커밋 뒤 지웠음)
 * Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class DocumentCompleteRaceTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    @TempDir
    static Path dir;

    // PDFBox가 여는 가장 작은 PDF (2쪽)
    private static final byte[] PDF = ("%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            + "2 0 obj << /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >> endobj\n"
            + "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
            + "4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
            + "trailer << /Root 1 0 R >>\n%%EOF").getBytes(StandardCharsets.US_ASCII);

    private static ConfigurableApplicationContext app;
    private static ProposalRepository proposalRepository;
    private static DocumentRepository documentRepository;
    private static DocumentUploader documentUploader;
    private static DocumentStorage documentStorage;
    private static ObjectStorage objectStorage;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--storage.local-dir=" + dir.resolve("objects"),
                        "--document.storage-dir=" + dir.resolve("legacy"),
                        "--analysis.poll-interval-ms=3600000");
        proposalRepository = app.getBean(ProposalRepository.class);
        documentRepository = app.getBean(DocumentRepository.class);
        documentUploader = app.getBean(DocumentUploader.class);
        documentStorage = app.getBean(DocumentStorage.class);
        objectStorage = app.getBean(ObjectStorage.class);
    }

    @Test
    void independentBackendSessionsExcludeTheSameUploadAndReleaseOnClose() {
        var properties = app.getBean(org.springframework.boot.jdbc.autoconfigure.JdbcConnectionDetails.class);
        var first = new DocumentCompletionLock(properties);
        var second = new DocumentCompletionLock(properties);
        try (var held = first.acquire("shared-upload")) {
            org.assertj.core.api.Assertions.assertThatThrownBy(() -> second.acquire("shared-upload"))
                    .isInstanceOf(com.captainq.coach.global.exception.BusinessException.class);
            try (var other = second.acquire("another-upload")) {
                assertThat(other).isNotNull();
            }
        }
        try (var retried = second.acquire("shared-upload")) {
            assertThat(retried).isNotNull();
        }
    }

    @Test
    void 다른_서버가_완료하는_자료는_잠금이_풀리면_같은_문서를_반환한다() {
        Long id = proposalRepository.save(Proposal.builder().title("완료 재시도").build()).getId();
        String key = documentStorage.newUploadKey(id, DocumentType.RFP, "자료.pdf");
        objectStorage.put(key, PDF, "application/pdf");
        var request = new DocumentCompleteRequest(DocumentType.RFP, "자료.pdf", key);
        var lock = app.getBean(DocumentCompletionLock.class);
        try (var held = lock.acquire(documentStorage.verifiedKeyOf(key))) {
            org.assertj.core.api.Assertions.assertThatThrownBy(() -> documentUploader.completeUpload(id, request))
                    .isInstanceOfSatisfying(com.captainq.coach.global.exception.BusinessException.class, e ->
                            assertThat(e.getErrorCode()).isEqualTo(com.captainq.coach.global.exception.ErrorCode.DOCUMENT_PROCESSING_BUSY));
        }
        var saved = documentUploader.completeUpload(id, request);
        assertThat(documentUploader.completeUpload(id, request).id()).isEqualTo(saved.id());
        assertThat(documentRepository.findAllByProposalId(id)).hasSize(1);
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @Test
    void 같은_첫_업로드의_완료가_동시에_두_번_와도_둘_다_버전_1이고_원본이_남음() throws Exception {
        for (int round = 0; round < 10; round++) { // 겹치는 순서가 매번 달라서 여러 번
            Long proposalId = proposalRepository.save(Proposal.builder().title("동시 완료 " + round).build()).getId();
            String uploadKey = documentStorage.newUploadKey(proposalId, DocumentType.RFP, "공고문.pdf");
            objectStorage.put(uploadKey, PDF, "application/pdf"); // 브라우저가 올린 것
            DocumentCompleteRequest request = new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", uploadKey);

            CyclicBarrier start = new CyclicBarrier(2);
            List<CompletableFuture<DocumentResponse>> calls = List.of(
                    CompletableFuture.supplyAsync(() -> completeTogether(start, proposalId, request)),
                    CompletableFuture.supplyAsync(() -> completeTogether(start, proposalId, request)));
            DocumentResponse first = calls.get(0).get(30, TimeUnit.SECONDS);
            DocumentResponse second = calls.get(1).get(30, TimeUnit.SECONDS);

            assertThat(first.id()).isEqualTo(second.id());
            assertThat(first.version()).isEqualTo(1);
            assertThat(second.version()).isEqualTo(1);
            assertThat(first.pageCount()).isEqualTo(2);

            Document saved = documentRepository.findByProposalIdAndType(proposalId, DocumentType.RFP).orElseThrow();
            assertThat(saved.getVersion()).isEqualTo(1);
            assertThat(saved.getStorageKey()).isEqualTo(documentStorage.verifiedKeyOf(uploadKey));
            try (DocumentTempFile file = documentStorage.readToTempFile(saved.getStorageKey())) {
                assertThat(file.path()).hasBinaryContent(PDF); // 커밋 뒤에도 원본이 읽힘
            }
        }
    }

    @Test
    void 제안요청서_제안서_발표자료_업로드후_대본이_두_장에_저장된다() {
        Long proposalId = proposalRepository.save(Proposal.builder().title("네 문서 흐름").build()).getId();
        for (DocumentType type : List.of(DocumentType.RFP, DocumentType.PROPOSAL_DOC, DocumentType.SLIDES)) {
            String name = type.name() + ".pdf";
            var upload = documentUploader.requestUpload(proposalId, new DocumentUploadRequest(type, name, (long) PDF.length));
            objectStorage.put(upload.uploadKey(), PDF, "application/pdf");
            var saved = documentUploader.completeUpload(proposalId, new DocumentCompleteRequest(type, name, upload.uploadKey()));
            assertThat(saved.pageCount()).isEqualTo(2);
        }
        var file = new MockMultipartFile("file", "발표대본.txt", "text/plain",
                "[1장] 첫 번째 설명\n[2장] 두 번째 설명".getBytes(StandardCharsets.UTF_8));
        var imported = app.getBean(ScriptImporter.class).importScript(proposalId, file);
        assertThat(imported.filledCount()).isEqualTo(2);
        var script = app.getBean(ScriptLoader.class).getScript(proposalId);
        assertThat(script.slides()).extracting(ScriptSlideResponse::text).containsExactly("첫 번째 설명", "두 번째 설명");
        assertThat(documentRepository.findAllByProposalId(proposalId)).hasSize(3);
    }

    private static DocumentResponse completeTogether(CyclicBarrier start, Long proposalId,
                                                     DocumentCompleteRequest request) {
        try {
            start.await(10, TimeUnit.SECONDS);
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
        return documentUploader.completeUpload(proposalId, request);
    }
}
