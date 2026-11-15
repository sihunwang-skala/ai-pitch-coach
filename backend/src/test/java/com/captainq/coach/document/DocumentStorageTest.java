package com.captainq.coach.document;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.web.MockMultipartFile;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;

class DocumentStorageTest {

    @TempDir
    Path baseDir;

    @Test
    void 저장하면_제안_종류_버전으로_된_키를_돌려줌() throws Exception {
        DocumentStorage storage = new DocumentStorage(baseDir.toString());
        MockMultipartFile file = new MockMultipartFile("file", "제안요청서.PDF", "application/pdf", "내용".getBytes());

        String storageKey = storage.save(7L, DocumentType.RFP, 2, file);

        assertThat(storageKey).isEqualTo("proposals/7/RFP/v2.pdf"); // 원래 파일 이름은 키에 들어가지 않음
        assertThat(Files.readString(baseDir.resolve(storageKey))).isEqualTo("내용");
    }

    @Test
    void 같은_키로_다시_저장하면_덮어씀() throws Exception {
        DocumentStorage storage = new DocumentStorage(baseDir.toString());

        storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "a.pdf", "application/pdf", "처음".getBytes()));
        String storageKey = storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "b.pdf", "application/pdf", "다시".getBytes()));

        assertThat(Files.readString(baseDir.resolve(storageKey))).isEqualTo("다시");
    }

    @Test
    void 원래_이름에_경로가_섞여도_제안_폴더_밖으로_나가지_않음() {
        DocumentStorage storage = new DocumentStorage(baseDir.toString());
        MockMultipartFile file = new MockMultipartFile("file", "a.pdf/../../../evil", "application/pdf", new byte[]{1});

        String storageKey = storage.save(7L, DocumentType.RFP, 1, file);

        assertThat(storageKey).isEqualTo("proposals/7/RFP/v1"); // 이상한 확장자는 버림
        assertThat(baseDir.resolve(storageKey)).exists();
    }

    @Test
    void 지우면_파일이_없어지고_없는_키는_조용히_넘어감() {
        DocumentStorage storage = new DocumentStorage(baseDir.toString());
        String storageKey = storage.save(7L, DocumentType.RFP, 1, new MockMultipartFile("file", "a.pdf", "application/pdf", new byte[]{1}));

        storage.delete(storageKey);
        storage.delete(storageKey); // 이미 없어도 예외 없음

        assertThat(baseDir.resolve(storageKey)).doesNotExist();
    }

    @Test
    void 저장_폴더_밖을_가리키는_키는_지우지_않음() throws Exception {
        DocumentStorage storage = new DocumentStorage(baseDir.resolve("uploads").toString());
        Path outside = Files.writeString(baseDir.resolve("outside.txt"), "지우면 안 됨");

        storage.delete("../outside.txt");

        assertThat(outside).exists();
    }
}
