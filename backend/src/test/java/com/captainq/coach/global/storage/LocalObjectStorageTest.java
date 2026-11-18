package com.captainq.coach.global.storage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.Duration;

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
}
