package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import java.sql.Timestamp;
import java.time.Instant;

@Component
@RequiredArgsConstructor
public class DocumentUploadReservations {
    private final JdbcTemplate jdbc;
    private final ObjectStorage storage;

    @Transactional
    public void reserve(long proposalId, String key, long bytes, Instant expires) {
        // Serialize all proposals of an owner; ownerless legacy proposals share one budget.
        Long owner = jdbc.queryForObject("SELECT coalesce(owner_id, 0) FROM proposal WHERE id = ?", Long.class, proposalId);
        jdbc.queryForList("SELECT pg_advisory_xact_lock(?, hashint8(?::bigint))", 73401, owner);
        boolean allowed = Boolean.TRUE.equals(jdbc.queryForObject("""
                SELECT count(*) < 12 AND coalesce(sum(bytes), 0) + ? <= 1258291200
                FROM document_upload_reservation WHERE owner_id = ?
                """, Boolean.class, bytes, owner));
        if (!allowed) throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_LIMIT);
        // Keep the reservation even after completion: a signed PUT remains valid until expiry.
        jdbc.update("INSERT INTO document_upload_reservation VALUES (?, ?, ?, ?)", key, owner, bytes,
                Timestamp.from(expires.plusSeconds(300)));
    }

    @Scheduled(fixedDelay = 60000)
    @Transactional
    public void cleanup() {
        var keys = jdbc.queryForList("""
                SELECT object_key FROM document_upload_reservation WHERE cleanup_at < now()
                ORDER BY cleanup_at LIMIT 32 FOR UPDATE SKIP LOCKED
                """, String.class);
        for (String key : keys) {
            try {
                storage.deleteOrThrow(key);
                jdbc.update("DELETE FROM document_upload_reservation WHERE object_key = ?", key);
            } catch (StorageDeleteException e) {
                jdbc.update("UPDATE document_upload_reservation SET cleanup_at = now() + interval '5 minutes' WHERE object_key = ?", key);
            }
        }
    }
}
