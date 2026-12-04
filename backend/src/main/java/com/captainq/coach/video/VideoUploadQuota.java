package com.captainq.coach.video;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.StorageProperties;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;

/** Counts new URLs across an account, including ones whose attempt was already canceled. */
@Component
@RequiredArgsConstructor
class VideoUploadQuota {
    private static final int MAX_RESERVATIONS = 4;
    private static final long MAX_BYTES = 3 * VideoService.MAX_SIZE_BYTES;

    private final JdbcTemplate jdbc;
    private final StorageProperties storageProperties;

    private record Usage(long count, long bytes) {}

    @Transactional(propagation = Propagation.MANDATORY)
    void reserve(long ownerId, long size, LocalDateTime now, LocalDateTime cutoff) {
        jdbc.queryForObject("select 1 from pg_advisory_xact_lock(hashtextextended('video-upload:' || cast(? as text), 0))",
                Integer.class, ownerId);
        Usage usage = jdbc.queryForObject("""
                select count(*), coalesce(sum(size_bytes), 0)
                from video_upload_reservation
                where owner_id = ? and reserved_at > ?
                """, (row, ignored) -> new Usage(row.getLong(1), row.getLong(2)), ownerId, cutoff);
        if (usage.count() >= MAX_RESERVATIONS || usage.bytes() > MAX_BYTES - size) {
            throw new BusinessException(ErrorCode.VIDEO_UPLOAD_LIMIT);
        }
        jdbc.update("insert into video_upload_reservation(owner_id, size_bytes, reserved_at) values (?, ?, ?)",
                ownerId, size, now);
    }

    @Scheduled(fixedDelay = 43_200_000, initialDelay = 120_000)
    void removeOldReservations() {
        jdbc.update("delete from video_upload_reservation where reserved_at < ?",
                LocalDateTime.now().minus(storageProperties.uploadUrlTtl()).minusDays(1));
    }
}
