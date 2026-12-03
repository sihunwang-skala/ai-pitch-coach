package com.captainq.coach.video;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.global.storage.LocalObjectStorage;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import com.captainq.coach.global.storage.StorageProperties;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.stream.IntStream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyIterable;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 지운 회차의 영상 폴더 대조·수거 (#290 지원 님·승민 님 리뷰). 로컬 저장소(임시 폴더)로 실제 파일을 만들고 지워 봄
 */
class OrphanVideoSweeperTest {

    private static final Duration GRACE = Duration.ofHours(6);
    private static final Instant NOW = Instant.parse("2026-12-04T19:30:00Z");

    @TempDir
    Path tempDir;

    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);

    private LocalObjectStorage storage() {
        return new LocalObjectStorage(new StorageProperties(
                new StorageProperties.S3(false, "bucket", "ap-northeast-2"),
                tempDir.toString(), Duration.ofMinutes(15), Duration.ofHours(1)));
    }

    private OrphanVideoSweeper sweeper(ObjectStorage storage, Instant now) {
        return new OrphanVideoSweeper(storage, attemptRepository, GRACE, 50, 0.5, Clock.fixed(now, ZoneOffset.UTC),
                "0 30 4 * * *");
    }

    // 회차 id 중 livingIds만 DB에 있다고 답함. DB 전체 회차 수는 1 이상 (다른 회차가 있는 평소 DB)
    private void living(Long... livingIds) {
        when(attemptRepository.count()).thenReturn(100L);
        when(attemptRepository.findAllById(anyIterable())).thenAnswer(invocation -> {
            Iterable<Long> asked = invocation.getArgument(0);
            List<Long> alive = List.of(livingIds);
            return ((Collection<Long>) asked).stream().filter(alive::contains).map(id -> {
                Attempt attempt = mock(Attempt.class);
                when(attempt.getId()).thenReturn(id);
                return attempt;
            }).toList();
        });
    }

    private Path write(String key, Instant modified) throws Exception {
        Path file = tempDir.resolve(key);
        Files.createDirectories(file.getParent());
        Files.write(file, new byte[]{1});
        Files.setLastModifiedTime(file, FileTime.from(modified));
        return file;
    }

    @Test
    void DB에_없는_회차의_오래된_폴더만_지우고_살아_있는_회차는_그대로() throws Exception {
        Path orphan = write("videos/3/12/original.mp4", NOW.minus(Duration.ofDays(1)));
        Path alive = write("videos/4/13/original.mp4", NOW.minus(Duration.ofDays(1)));
        living(4L);

        assertThat(sweeper(storage(), NOW).sweep()).isEqualTo(1);

        assertThat(orphan).doesNotExist();
        assertThat(tempDir.resolve("videos/3")).doesNotExist();
        assertThat(alive).exists();
    }

    @Test
    void 제안을_지운_뒤_늦게_도착한_영상도_grace가_지나면_다음_번에_지움() throws Exception {
        // 지원 님 두 경우: 마지막 정리 뒤 도착 · 완료된 영상에 같은 주소로 다시 PUT — 둘 다 "회차가 없는 폴더에 늦게 쓰인 파일"
        write("videos/3/12/original.mp4", NOW.minus(Duration.ofDays(1)));
        Path late = write("videos/3/12/original.mp4", NOW.minus(Duration.ofHours(1))); // 다시 PUT 해서 시각이 새로 됨
        write("videos/4/13/original.mp4", NOW.minus(Duration.ofDays(1))); // 살아 있는 회차 (전체 불일치가 아니게)
        living(4L);

        assertThat(sweeper(storage(), NOW).sweep()).isZero(); // 막 도착 — 이번엔 둠
        assertThat(late).exists();

        assertThat(sweeper(storage(), NOW.plus(Duration.ofDays(1))).sweep()).isEqualTo(1); // 다음 날
        assertThat(late).doesNotExist();
    }

    @Test
    void 숫자가_아닌_폴더는_회차_폴더가_아니라서_건드리지_않음() throws Exception {
        Path archive = write("videos/engine-archive/7/report.json", NOW.minus(Duration.ofDays(30)));
        living();

        assertThat(sweeper(storage(), NOW).sweep()).isZero();

        assertThat(archive).exists();
    }

    @Test
    void 한_폴더를_못_지워도_나머지는_지움() {
        ObjectStorage storage = mock(ObjectStorage.class);
        when(storage.listFolders("videos/")).thenReturn(List.of("3", "5", "7"));
        when(storage.latestModified("videos/3/")).thenReturn(Optional.of(NOW.minus(Duration.ofDays(1))));
        when(storage.latestModified("videos/5/")).thenReturn(Optional.of(NOW.minus(Duration.ofDays(1))));
        doThrow(new StorageDeleteException("DeleteObjects:partial:AccessDenied")).when(storage).deleteAll("videos/3/");
        living(7L); // 살아 있는 회차 하나 (전체 불일치가 아니게)

        assertThat(sweeper(storage, NOW).sweep()).isEqualTo(1);

        verify(storage).deleteAll("videos/5/");
    }

    @Test
    void 회차_폴더_이름은_양의_숫자만() {
        assertThat(OrphanVideoSweeper.attemptIdOf("12")).contains(12L);
        assertThat(OrphanVideoSweeper.attemptIdOf("engine-archive")).isEmpty();
        assertThat(OrphanVideoSweeper.attemptIdOf("0")).isEmpty();
        assertThat(OrphanVideoSweeper.attemptIdOf("")).isEmpty();
        assertThat(OrphanVideoSweeper.attemptIdOf("99999999999999999999")).isEmpty();
    }

    // ── 안전장치 (#290 승민 님·지원 님 재리뷰) ──

    @Test
    void DB에_회차가_하나도_없으면_목록도_안_받고_아무것도_안_지움() {
        ObjectStorage storage = mock(ObjectStorage.class);
        when(attemptRepository.count()).thenReturn(0L);

        assertThat(sweeper(storage, NOW).sweep()).isZero();

        verify(storage, never()).listFolders(anyString());
        verify(storage, never()).deleteAll(anyString());
    }

    @Test
    void 후보가_max_delete를_넘으면_하나도_안_지움() {
        ObjectStorage storage = mock(ObjectStorage.class);
        List<String> folders = IntStream.rangeClosed(1, 51).mapToObj(String::valueOf).toList();
        when(storage.listFolders("videos/")).thenReturn(folders);
        living(); // 51개 모두 DB에 없음

        assertThat(sweeper(storage, NOW).sweep()).isZero();

        verify(storage, never()).deleteAll(anyString());
    }

    @Test
    void 폴더가_10개_이상이고_후보가_절반을_넘으면_하나도_안_지움() {
        ObjectStorage storage = mock(ObjectStorage.class);
        when(storage.listFolders("videos/")).thenReturn(
                List.of("1", "2", "3", "4", "5", "6", "7", "8", "9", "10"));
        living(1L, 2L, 3L, 4L); // 6개가 후보 → 60%

        assertThat(sweeper(storage, NOW).sweep()).isZero();

        verify(storage, never()).deleteAll(anyString());
    }

    @Test
    void 폴더가_적으면_비율은_안_보고_지움() throws Exception {
        write("videos/3/12/original.mp4", NOW.minus(Duration.ofDays(1)));
        write("videos/4/13/original.mp4", NOW.minus(Duration.ofDays(1)));
        write("videos/5/14/original.mp4", NOW.minus(Duration.ofDays(1)));
        living(5L); // 폴더 3개 중 후보 2개 = 67%지만 폴더가 적어서 비율 상한은 안 봄

        assertThat(sweeper(storage(), NOW).sweep()).isEqualTo(2);
    }

    @Test
    void 폴더가_적어도_전부_DB와_어긋나면_하나도_안_지움() {
        // #290 지원 님 재리뷰: 잘못 연결한(비어 있지 않은) DB와 폴더 9개가 전부 어긋나는 경우
        ObjectStorage storage = mock(ObjectStorage.class);
        when(storage.listFolders("videos/")).thenReturn(
                List.of("1", "2", "3", "4", "5", "6", "7", "8", "9"));
        living(); // DB에는 다른 회차만 있음 (count > 0)

        assertThat(sweeper(storage, NOW).sweep()).isZero();

        verify(storage, never()).deleteAll(anyString());
        verify(storage, never()).latestModified(anyString());
    }

    @Test
    void 상한_판정() {
        OrphanVideoSweeper sweeper = sweeper(mock(ObjectStorage.class), NOW);
        assertThat(sweeper.exceedsLimit(50, 1000)).isFalse();
        assertThat(sweeper.exceedsLimit(51, 1000)).isTrue();
        assertThat(sweeper.exceedsLimit(5, 10)).isFalse(); // 딱 절반은 괜찮음
        assertThat(sweeper.exceedsLimit(6, 10)).isTrue();
        assertThat(sweeper.exceedsLimit(5, 9)).isFalse(); // 폴더 10개 미만은 비율 안 봄
        assertThat(sweeper.exceedsLimit(9, 9)).isTrue(); // 전부 어긋나면 폴더 수와 상관없이 멈춤
        assertThat(sweeper.exceedsLimit(1, 1)).isTrue();
        assertThat(sweeper.exceedsLimit(0, 0)).isFalse();
    }

    @Test
    void max_delete가_0이면_보기만_하고_안_지움() throws Exception {
        Path orphan = write("videos/3/12/original.mp4", NOW.minus(Duration.ofDays(1)));
        write("videos/4/13/original.mp4", NOW.minus(Duration.ofDays(1)));
        living(4L);
        OrphanVideoSweeper dryRun = new OrphanVideoSweeper(storage(), attemptRepository, GRACE, 0, 0.5,
                Clock.fixed(NOW, ZoneOffset.UTC), "0 30 4 * * *");

        assertThat(dryRun.sweep()).isZero();

        assertThat(orphan).exists();
    }
}
