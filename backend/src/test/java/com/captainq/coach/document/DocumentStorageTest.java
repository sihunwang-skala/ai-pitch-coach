package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.LocalObjectStorage;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageProperties;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.web.MockMultipartFile;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class DocumentStorageTest {

    @TempDir
    Path tempDir;

    // 저장소(ObjectStorage)는 로컬 폴더 구현으로, 예전 폴더는 그 옆의 다른 폴더로
    private Path objectsDir() {
        return tempDir.resolve("objects");
    }

    private Path legacyDir() {
        return tempDir.resolve("uploads");
    }

    private DocumentStorage storage() {
        LocalObjectStorage objectStorage = new LocalObjectStorage(new StorageProperties(
                new StorageProperties.S3(false, "bucket", "ap-northeast-2"),
                objectsDir().toString(), Duration.ofMinutes(15), Duration.ofHours(1)));
        return new DocumentStorage(objectStorage, legacyDir().toString());
    }

    @Test
    void 저장하면_제안_종류_버전으로_된_키로_저장소에_넣음() throws Exception {
        DocumentStorage storage = storage();
        MockMultipartFile file = new MockMultipartFile("file", "제안요청서.PDF", "application/pdf", "내용".getBytes());

        String storageKey = storage.save(7L, DocumentType.RFP, 2, file);

        assertThat(storageKey).isEqualTo("proposals/7/RFP/v2.pdf"); // 원래 파일 이름은 키에 들어가지 않음
        assertThat(Files.readString(objectsDir().resolve(storageKey))).isEqualTo("내용");
        assertThat(legacyDir().resolve(storageKey)).doesNotExist(); // 예전 서버 폴더에는 쓰지 않음 (배포에서 권한이 없어 500이던 곳)
    }

    @Test
    void 저장소에_파일_종류를_확장자로_붙임() {
        ObjectStorage objectStorage = mock(ObjectStorage.class);
        DocumentStorage storage = new DocumentStorage(objectStorage, legacyDir().toString());

        storage.save(7L, DocumentType.PROPOSAL_DOC, 1,
                new MockMultipartFile("file", "제안서.docx", "", new byte[]{1}));
        storage.save(7L, DocumentType.SLIDES, 1, new MockMultipartFile("file", "발표.pptx", "", new byte[]{1}));
        storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "이상한이름", "", new byte[]{1}));

        verify(objectStorage).put(eq("proposals/7/PROPOSAL_DOC/v1.docx"), any(),
                eq("application/vnd.openxmlformats-officedocument.wordprocessingml.document"));
        verify(objectStorage).put(eq("proposals/7/SLIDES/v1.pptx"), any(),
                eq("application/vnd.openxmlformats-officedocument.presentationml.presentation"));
        verify(objectStorage).put(eq("proposals/7/RFP/v1"), any(), eq("application/octet-stream"));
    }

    @Test
    void 저장소에_못_쓰면_DOCUMENT_UPLOAD_FAILED() {
        ObjectStorage objectStorage = mock(ObjectStorage.class);
        doThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE))
                .when(objectStorage).put(anyString(), any(), anyString());
        DocumentStorage storage = new DocumentStorage(objectStorage, legacyDir().toString());

        assertThatThrownBy(() -> storage.save(7L, DocumentType.RFP, 1,
                new MockMultipartFile("file", "a.pdf", "application/pdf", new byte[]{1})))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_UPLOAD_FAILED);
    }

    @Test
    void 업로드_키는_제안_종류_아래_무작위_이름과_확장자이고_그_모양만_인정() {
        DocumentStorage storage = storage();

        String key = storage.newUploadKey(7L, DocumentType.RFP, "공고문.HWPX");

        assertThat(key).matches("proposals/staging/7/RFP/[0-9a-f-]{36}\\.hwpx");
        assertThat(storage.newUploadKey(7L, DocumentType.RFP, "공고문.HWPX")).isNotEqualTo(key); // 두 번 올려도 겹치지 않음
        assertThat(storage.isUploadKey(7L, DocumentType.RFP, "공고문.HWPX", key)).isTrue();
        assertThat(storage.isUploadKey(8L, DocumentType.RFP, "공고문.HWPX", key)).isFalse(); // 다른 제안
        assertThat(storage.isUploadKey(7L, DocumentType.SLIDES, "공고문.HWPX", key)).isFalse(); // 다른 종류
        assertThat(storage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", key)).isFalse(); // 다른 확장자
        assertThat(storage.isUploadKey(7L, DocumentType.RFP, "a.pdf", "proposals/7/RFP/v1.pdf")).isFalse(); // 기존 파일 키
        assertThat(storage.isUploadKey(7L, DocumentType.RFP, "a.pdf",
                "proposals/7/RFP/../../8/RFP/0f8c1a2b-0000-4000-8000-000000000001.pdf")).isFalse();
    }

    @Test
    void 최종_키는_업로드용_키와_다르고_업로드_키_모양이_아님() {
        DocumentStorage storage = storage();
        String key = storage.newUploadKey(7L, DocumentType.RFP, "공고문.pdf");

        String verified = storage.verifiedKeyOf(key);

        assertThat(verified).isEqualTo(key.replace("proposals/staging/", "proposals/").replace(".pdf", "/original.pdf"));
        assertThat(storage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", verified)).isFalse(); // 완료에 최종 키를 보내도 안 받음
    }

    @Test
    void 업로드_주소는_확장자로_정한_파일_종류로_서명() {
        ObjectStorage objectStorage = mock(ObjectStorage.class);
        DocumentStorage storage = new DocumentStorage(objectStorage, legacyDir().toString());

        storage.createUploadUrl("proposals/7/RFP/x.pdf", 10L);
        storage.createUploadUrl("proposals/7/RFP/x.hwp", 10L);

        verify(objectStorage).createUploadUrl("proposals/7/RFP/x.pdf", "application/pdf", 10L);
        verify(objectStorage).createUploadUrl("proposals/7/RFP/x.hwp", "application/octet-stream", 10L);
    }

    @Test
    void 같은_키로_다시_저장하면_덮어씀() throws Exception {
        DocumentStorage storage = storage();

        storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "a.pdf", "application/pdf", "처음".getBytes()));
        String storageKey = storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "b.pdf", "application/pdf", "다시".getBytes()));

        assertThat(Files.readString(objectsDir().resolve(storageKey))).isEqualTo("다시");
    }

    @Test
    void 원래_이름에_경로가_섞여도_제안_폴더_밖으로_나가지_않음() {
        DocumentStorage storage = storage();
        MockMultipartFile file = new MockMultipartFile("file", "a.pdf/../../../evil", "application/pdf", new byte[]{1});

        String storageKey = storage.save(7L, DocumentType.RFP, 1, file);

        assertThat(storageKey).isEqualTo("proposals/7/RFP/v1"); // 이상한 확장자는 버림
        assertThat(objectsDir().resolve(storageKey)).exists();
    }

    @Test
    void 지우면_파일이_없어지고_없는_키는_조용히_넘어감() {
        DocumentStorage storage = storage();
        String storageKey = storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "a.pdf", "application/pdf", new byte[]{1}));

        storage.delete(storageKey);
        storage.delete(storageKey); // 이미 없어도 예외 없음

        assertThat(objectsDir().resolve(storageKey)).doesNotExist();
    }

    @Test
    void 지우기_예전_폴더에_남은_파일도_지움() throws Exception {
        DocumentStorage storage = storage();
        Path old = legacyDir().resolve("proposals/7/RFP/v1.pdf");
        Files.createDirectories(old.getParent());
        Files.write(old, new byte[]{1});

        storage.delete("proposals/7/RFP/v1.pdf");

        assertThat(old).doesNotExist();
    }

    @Test
    void 저장_폴더_밖을_가리키는_키는_지우지_않음() throws Exception {
        DocumentStorage storage = storage();
        Path outside = Files.writeString(tempDir.resolve("outside.txt"), "지우면 안 됨");

        storage.delete("../outside.txt");

        assertThat(outside).exists();
    }

    // ── 읽기 (엔진 발표 건에 발표 자료를 보낼 때, 장표 그림·쪽 수 셀 때) ──

    @Test
    void 읽기_저장한_파일을_그대로_읽어_옴() {
        DocumentStorage storage = storage();
        String storageKey = storage.save(7L, DocumentType.SLIDES, 1,
                new MockMultipartFile("file", "발표자료.pptx", "application/octet-stream", "슬라이드".getBytes()));

        try (DocumentTempFile file = storage.readToTempFile(storageKey)) {
            assertThat(file.path()).hasBinaryContent("슬라이드".getBytes());
        }
    }

    @Test
    void 읽기_임시_파일에_받고_close하면_지워짐() throws Exception { // 300MB까지라 메모리 대신 임시 파일로 받음
        DocumentStorage storage = storage();
        String storageKey = storage.save(7L, DocumentType.SLIDES, 1,
                new MockMultipartFile("file", "발표자료.pptx", "application/octet-stream", "슬라이드".getBytes()));

        Path path;
        try (DocumentTempFile file = storage.readToTempFile(storageKey)) {
            path = file.path();
            assertThat(path.getFileName().toString()).endsWith(".pptx"); // LibreOffice가 확장자로 형식을 알아보게
        }
        assertThat(path).doesNotExist();
    }

    @Test
    void 확인한_내용은_임시_파일에서_최종_키로_한_번만_저장() throws Exception {
        DocumentStorage storage = storage();
        Path first = Files.writeString(tempDir.resolve("first.pdf"), "처음");
        Path second = Files.writeString(tempDir.resolve("second.pdf"), "나중");

        assertThat(storage.putVerified("proposals/7/RFP/a/original.pdf", first)).isTrue();
        assertThat(storage.putVerified("proposals/7/RFP/a/original.pdf", second)).isFalse(); // 처음 것이 남음

        assertThat(objectsDir().resolve("proposals/7/RFP/a/original.pdf")).hasContent("처음");
        assertThat(first).exists(); // 보낸 쪽 임시 파일은 부르는 쪽이 지움
    }

    @Test
    void 읽기_저장소에_없으면_예전_폴더에서_찾음() throws Exception {
        DocumentStorage storage = storage();
        Path old = legacyDir().resolve("proposals/7/SLIDES/v1.pptx"); // 로컬에서 예전에 올린 파일
        Files.createDirectories(old.getParent());
        Files.writeString(old, "예전 파일");

        try (DocumentTempFile file = storage.readToTempFile("proposals/7/SLIDES/v1.pptx")) {
            assertThat(file.path()).hasContent("예전 파일");
        }
    }

    @Test
    void 읽기_어디에도_없으면_DOCUMENT_NOT_FOUND() {
        DocumentStorage storage = storage();

        assertThatThrownBy(() -> storage.readToTempFile("proposals/7/SLIDES/v9.pptx"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_NOT_FOUND);
    }

    @Test
    void 읽기_저장소가_안_되면_DOCUMENT_READ_FAILED() {
        ObjectStorage objectStorage = mock(ObjectStorage.class);
        doThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE))
                .when(objectStorage).download(eq("proposals/7/RFP/v1.pdf"), any(), eq(DocumentStorage.MAX_SLIDES_BYTES));
        DocumentStorage storage = new DocumentStorage(objectStorage, legacyDir().toString());

        assertThatThrownBy(() -> storage.readToTempFile("proposals/7/RFP/v1.pdf"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_READ_FAILED);
    }

    @Test
    void 읽기_저장_폴더_밖을_가리키는_키는_읽지_않음() throws Exception {
        DocumentStorage storage = storage();
        Files.writeString(tempDir.resolve("secret.txt"), "읽으면 안 됨"); // 두 폴더(objects · uploads) 밖의 파일

        assertThatThrownBy(() -> storage.readToTempFile("../secret.txt"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_NOT_FOUND);
    }
}
