package com.captainq.coach.auth;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.List;

/** 운영 시연 계정은 소유권을 확인한 개별 사용자에게 자료를 이관할 때까지 격리한다. */
@Component
public record DemoAccountPolicy(boolean deployed) {
    static final List<String> EMAILS = List.of("user1@captainq.dev", "user2@captainq.dev",
            "user3@captainq.dev", "user4@captainq.dev", "user5@captainq.dev");

    public DemoAccountPolicy(@Value("${auth.production:${storage.s3.enabled:false}}") boolean deployed) {
        this.deployed = deployed;
    }

    boolean reserved(String email) {
        return deployed && EMAILS.contains(email);
    }

    boolean permits(User user) {
        return !deployed || (!user.isRetiredDemoAccount() && !reserved(user.getEmail()));
    }
}
