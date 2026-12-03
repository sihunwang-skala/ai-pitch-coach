package com.captainq.coach.global.storage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.time.Duration;
import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class LocalObjectStorageTest {

    @TempDir
    Path tempDir;

    private LocalObjectStorage storage() {
        return new LocalObjectStorage(new StorageProperties(
                new StorageProperties.S3(false, "bucket", "ap-northeast-2"),
                tempDir.toString(), Duration.ofMinutes(15), Duration.ofHours(1)));
    }

    @Test
    void 저장한_파일을_크기와_내용으로_다시_읽음() {
        LocalObjectStorage storage = storage();
        byte[] timeline = "{\"fps\":10}".getBytes(StandardCharsets.UTF_8);

        storage.put("videos/3/12/timeline.json", timeline, "application/json");

        assertThat(storage.findSize("videos/3/12/timeline.json")).contains((long) timeline.length);
        assertThat(storage.get("videos/3/12/timeline.json")).isEqualTo(timeline);
    }

    @Test
    void 복사하면_원본을_나중에_덮어써도_복사본은_그대로이고_없는_원본은_false() { // 부분 연습 녹음 고정 (#350 지원 님)
        LocalObjectStorage storage = storage();
        storage.put("practices/5/12.webm", new byte[]{1, 2, 3}, "audio/webm");

        assertThat(storage.copy("practices/5/12.webm", "practices/5/12-a.webm")).isTrue();
        storage.put("practices/5/12.webm", new byte[]{9, 9, 9}, "audio/webm");

        assertThat(storage.get("practices/5/12-a.webm")).containsExactly(1, 2, 3);
        assertThat(storage.copy("practices/5/99.webm", "practices/5/99-a.webm")).isFalse();
        assertThat(storage.findSize("practices/5/99-a.webm")).isEmpty();
    }

    @Test
    void 없는_파일은_크기가_비어_있음() {
        assertThat(storage().findSize("videos/3/12/original.mp4")).isEmpty();
    }

    @Test
    void 업로드_주소는_우리_서버의_로컬_저장소를_가리킴() {
        PresignedUpload upload = storage().createUploadUrl("videos/3/12/original.mp4", "video/mp4", 100);

        assertThat(upload.url()).startsWith("/api/videos/local-storage?key=videos%2F3%2F12%2Foriginal.mp4");
        assertThat(upload.headers()).containsEntry("Content-Type", "video/mp4");
    }

    @Test
    void 없는_파일을_읽으면_404() {
        assertThatThrownBy(() -> storage().get("videos/3/12/timeline.json"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.STORAGE_OBJECT_NOT_FOUND);
    }

    @Test
    void 지우면_없어지고_없는_파일을_지워도_에러가_나지_않음() {
        LocalObjectStorage storage = storage();
        storage.put("videos/3/12/timeline.json", new byte[]{1}, "application/json");

        storage.delete("videos/3/12/timeline.json");
        storage.delete("videos/3/12/timeline.json");

        assertThat(storage.findSize("videos/3/12/timeline.json")).isEmpty();
    }

    @Test
    void 저장_폴더_밖을_가리키는_키는_거절() {
        assertThatThrownBy(() -> storage().put("../../etc/passwd", new byte[0], "text/plain"))
                .isInstanceOf(BusinessException.class);
    }

    @Test
    void 폴더째_지우면_그_제안_폴더만_없어짐() { // 제안 삭제 — proposals/7/을 지워도 proposals/70/은 그대로
        LocalObjectStorage storage = storage();
        storage.put("proposals/7/RFP/v1.pdf", new byte[]{1}, "application/pdf");
        storage.put("proposals/7/SLIDES/0f8c/original.pptx", new byte[]{2}, "application/octet-stream");
        storage.put("proposals/70/RFP/v1.pdf", new byte[]{3}, "application/pdf");

        storage.deleteAll("proposals/7/");
        storage.deleteAll("proposals/7/"); // 이미 없어도 에러 없음

        assertThat(storage.findSize("proposals/7/RFP/v1.pdf")).isEmpty();
        assertThat(storage.findSize("proposals/7/SLIDES/0f8c/original.pptx")).isEmpty();
        assertThat(tempDir.resolve("proposals/7")).doesNotExist();
        assertThat(storage.findSize("proposals/70/RFP/v1.pdf")).contains(1L);
    }

    @Test
    void 폴더_모양이_아니거나_저장_폴더_밖이면_폴더째_지우지_않음() { // 실수로 저장소 전체를 지우지 않게
        LocalObjectStorage storage = storage();
        storage.put("proposals/7/RFP/v1.pdf", new byte[]{1}, "application/pdf");

        for (String prefix : new String[]{"proposals/7", "", "/", "proposals/../", null}) { // "/"로 안 끝남, 비었음, 밖으로
            assertThatThrownBy(() -> storage.deleteAll(prefix))
                    .isInstanceOf(StorageDeleteException.class)
                    .hasMessage("BAD_PREFIX");
        }

        assertThat(storage.findSize("proposals/7/RFP/v1.pdf")).contains(1L);
    }

    @Test
    void 하위_폴더_이름과_가장_늦게_쓰인_시각() throws Exception {
        LocalObjectStorage storage = storage();
        storage.put("videos/3/12/original.mp4", new byte[]{1}, "video/mp4");
        storage.put("videos/3/12/timeline.json", new byte[]{1}, "application/json");
        storage.put("videos/engine-archive/a/b.json", new byte[]{1}, "application/json");
        storage.put("videos/loose.txt", new byte[]{1}, "text/plain"); // 폴더가 아닌 파일은 빠짐
        Instant late = Instant.parse("2026-12-02T00:00:00Z");
        Files.setLastModifiedTime(storage.resolve("videos/3/12/original.mp4"), FileTime.from(Instant.parse("2026-12-01T00:00:00Z")));
        Files.setLastModifiedTime(storage.resolve("videos/3/12/timeline.json"), FileTime.from(late));

        assertThat(storage.listFolders("videos/")).containsExactly("3", "engine-archive");
        assertThat(storage.latestModified("videos/3/")).contains(late);
        assertThat(storage.latestModified("videos/99/")).isEmpty();
        assertThat(storage.listFolders("nothing/")).isEmpty();
    }
}
