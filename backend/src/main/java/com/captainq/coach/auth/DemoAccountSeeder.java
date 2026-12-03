package com.captainq.coach.auth;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

@Slf4j
@Component
@RequiredArgsConstructor
public class DemoAccountSeeder implements ApplicationRunner {
    private final UserRepository users;
    private final PasswordEncoder encoder;
    private final DemoAccountPolicy policy;

    @Override
    public void run(ApplicationArguments args) {
        if (policy.deployed()) {
            return;
        }
        for (int i = 0; i < DemoAccountPolicy.EMAILS.size(); i++) {
            String email = DemoAccountPolicy.EMAILS.get(i);
            if (users.findByEmail(email).isPresent()) {
                continue;
            }
            int number = i + 1;
            try {
                users.saveAndFlush(User.withPassword(email, "사용자" + number,
                        encoder.encode("captainq" + number + "!")));
            } catch (DataIntegrityViolationException e) {
                if (users.findByEmail(email).isEmpty()) {
                    throw e;
                }
                log.debug("로컬 시연 계정이 이미 생성됐어요");
            }
        }
    }
}
