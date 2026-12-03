package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.jdbc.autoconfigure.JdbcConnectionDetails;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.stereotype.Component;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.concurrent.Semaphore;

@Slf4j
@Component
class DocumentCompletionLock {
    // Dedicated physical sessions: holding a lock cannot starve the application's transaction pool.
    private final DataSource sessions;
    private final Semaphore slots = new Semaphore(4);

    DocumentCompletionLock(JdbcConnectionDetails details) {
        sessions = new DriverManagerDataSource(details.getJdbcUrl(), details.getUsername(), details.getPassword());
    }

    interface Lease extends AutoCloseable {
        @Override void close();
    }

    Lease acquire(String key) {
        if (!slots.tryAcquire()) throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        Connection connection = null;
        boolean acquired = false;
        try {
            connection = sessions.getConnection();
            try (var query = connection.prepareStatement("select pg_try_advisory_lock(hashtextextended(?, 19337))")) {
                query.setString(1, key);
                try (var result = query.executeQuery()) {
                    if (!result.next() || !result.getBoolean(1)) {
                        throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
                    }
                }
            }
            Connection held = connection;
            acquired = true;
            return () -> release(held);
        } catch (SQLException e) {
            throw new IllegalStateException("문서 처리 잠금을 얻지 못했습니다", e);
        } finally {
            if (!acquired) release(connection);
        }
    }

    private void release(Connection connection) {
        try {
            if (connection != null) connection.close(); // PostgreSQL releases session locks on disconnect.
        } catch (SQLException e) {
            log.warn("문서 처리 전용 DB 연결을 닫지 못했습니다: SQLState={}", e.getSQLState());
        } finally {
            slots.release();
        }
    }
}
