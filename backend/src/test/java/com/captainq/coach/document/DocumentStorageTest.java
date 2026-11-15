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
    void 저장하면_제안_폴더_아래_상대경로를_돌려줌() throws Exception {
        DocumentStorage storage = new DocumentStorage(baseDir.toString());
        MockMultipartFile file = new MockMultipartFile("file", "제안요청서.PDF", "application/pdf", "내용".getBytes());

        String storedPath = storage.save(7L, DocumentType.RFP, file);

        assertThat(Path.of(storedPath)).isRelative().startsWithRaw(Path.of("7")); // Raw: 실제 파일을 찾지 않고 글자만 비교
        assertThat(storedPath).endsWith(".pdf").doesNotContain("제안요청서");
        assertThat(Files.readString(baseDir.resolve(storedPath))).isEqualTo("내용");
    }

    @Test
    void 원래_이름에_경로가_섞여도_제안_폴더_밖으로_나가지_않음() {
        DocumentStorage storage = new DocumentStorage(baseDir.toString());
        MockMultipartFile file = new MockMultipartFile("file", "a.pdf/../../../evil", "application/pdf", new byte[]{1});

        String storedPath = storage.save(7L, DocumentType.RFP, file);

        assertThat(baseDir.resolve(storedPath).normalize()).startsWith(baseDir.resolve("7"));
    }
}
