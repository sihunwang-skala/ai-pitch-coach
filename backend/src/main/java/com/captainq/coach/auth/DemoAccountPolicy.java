package com.captainq.coach.auth;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.List;

/** 운영에서는 시연 주소를 신규 가입에 사용할 수 없고, 시연 계정의 로그인은 운영 전환 설정에 따른다. */
@Component
public record DemoAccountPolicy(boolean deployed, boolean retireSharedAccounts) {
    static final List<String> EMAILS = List.of("user1@captainq.dev", "user2@captainq.dev",
            "user3@captainq.dev", "user4@captainq.dev", "user5@captainq.dev");

    public DemoAccountPolicy(
            @Value("${auth.production:${storage.s3.enabled:false}}") boolean deployed,
            @Value("${auth.retire-shared-demo-accounts:false}") boolean retireSharedAccounts) {
        this.deployed = deployed;
        this.retireSharedAccounts = retireSharedAccounts;
    }

    boolean reserved(String email) {
        return deployed && EMAILS.contains(email);
    }
}
