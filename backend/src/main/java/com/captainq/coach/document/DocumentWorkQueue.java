package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;

import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.function.Supplier;

/** One active conversion. Foreground requests wait FIFO before they allocate any private input file. */
final class DocumentWorkQueue {
    static final int MAX_WAITERS = 3;
    private static final int WAIT_SECONDS = 30;
    private final Semaphore slot = new Semaphore(1, true);
    private final Semaphore waiting = new Semaphore(MAX_WAITERS);
    private final ThreadLocal<Boolean> preview = new ThreadLocal<>();

    <T> T foreground(Supplier<T> action) {
        if (preview.get() != null) {
            yieldToForeground();
            return action.get();
        }
        try {
            // Timed tryAcquire honors existing waiters on a fair semaphore.
            if (!slot.tryAcquire(0, TimeUnit.SECONDS)) {
                if (!waiting.tryAcquire()) throw busy();
                try {
                    if (!slot.tryAcquire(WAIT_SECONDS, TimeUnit.SECONDS)) throw busy();
                } finally {
                    waiting.release();
                }
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw busy();
        }
        return run(false, action);
    }

    <T> T background(Supplier<T> action) {
        // Only the bounded preview executor waits here. A background waiter must never get ahead of an upload.
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(WAIT_SECONDS);
        while (System.nanoTime() < deadline) {
            try {
                if (waitingForeground() == 0 && slot.tryAcquire(0, TimeUnit.SECONDS)) {
                    return run(true, action);
                }
                TimeUnit.MILLISECONDS.sleep(100);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw busy();
            }
        }
        throw busy();
    }

    void yieldToForeground() {
        if (Boolean.TRUE.equals(preview.get()) && waitingForeground() > 0) throw busy();
    }

    int waitingForeground() {
        return MAX_WAITERS - waiting.availablePermits();
    }

    private <T> T run(boolean background, Supplier<T> action) {
        preview.set(background);
        try {
            yieldToForeground();
            return action.get();
        } finally {
            preview.remove();
            slot.release();
        }
    }

    private BusinessException busy() {
        return new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
    }
}
