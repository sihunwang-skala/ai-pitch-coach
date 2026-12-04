package com.captainq.coach.auth;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.springframework.stereotype.Component;

@Component
final class LoginAttempts {
    private long window = -1;
    private int total;

    synchronized void admit() {
        long minute = System.nanoTime() / 60_000_000_000L;
        if (window != minute) {
            window = minute;
            total = 0;
        }
        if (total >= 120) throw new BusinessException(ErrorCode.LOGIN_RATE_LIMIT);
        total++;
    }
}
