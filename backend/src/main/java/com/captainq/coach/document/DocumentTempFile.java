package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.extern.slf4j.Slf4j;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.Semaphore;
import java.util.concurrent.atomic.AtomicBoolean;

/** A private file and, for downloaded documents, its reservation until the last consumer closes it. */
@Slf4j
public final class DocumentTempFile implements AutoCloseable {
    private static final Semaphore DOWNLOADS = new Semaphore(2);
    private final Path path;
    private final boolean reserved;
    private final AtomicBoolean closed = new AtomicBoolean();

    public DocumentTempFile(Path path) {
        this(path, false);
    }

    private DocumentTempFile(Path path, boolean reserved) {
        this.path = path;
        this.reserved = reserved;
    }

    public Path path() {
        return path;
    }

    static DocumentTempFile download(String extension) {
        if (!DOWNLOADS.tryAcquire()) {
            throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        }
        try {
            return new DocumentTempFile(Files.createTempFile("document-", extension.isEmpty() ? ".tmp" : extension), true);
        } catch (IOException | SecurityException e) {
            DOWNLOADS.release();
            throw new BusinessException(ErrorCode.DOCUMENT_READ_FAILED);
        } catch (RuntimeException | Error e) {
            DOWNLOADS.release();
            throw e;
        }
    }

    @Override
    public void close() {
        if (closed.compareAndSet(false, true)) {
            try {
                deleteQuietly(path);
            } finally {
                if (reserved) DOWNLOADS.release();
            }
        }
    }

    static void deleteQuietly(Path path) {
        try {
            Files.deleteIfExists(path);
        } catch (IOException e) {
            log.warn("문서 임시 파일을 지우지 못함");
        }
    }
}
