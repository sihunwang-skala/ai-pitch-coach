package com.captainq.coach.auth;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.List;

/** 운영에서는 시연 주소를 신규 가입에 사용할 수 없고, 기존 계정만 로그인한다. */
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
}
