package com.captainq.coach.auth;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.springframework.stereotype.Component;
import java.util.HashMap;
import java.util.Map;

@Component
final class LoginAttempts {
    private long window = -1;
    private int total;
    private final Map<String, Integer> accounts = new HashMap<>();

    synchronized void admit(String email) {
        long minute = System.nanoTime() / 60_000_000_000L;
        if (window != minute) {
            window = minute;
            total = 0;
            accounts.clear();
        }
        int count = accounts.getOrDefault(email, 0);
        if (total >= 120 || count >= 15) throw new BusinessException(ErrorCode.LOGIN_RATE_LIMIT);
        total++;
        accounts.put(email, count + 1);
    }
}
