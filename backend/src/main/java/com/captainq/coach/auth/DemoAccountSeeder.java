package com.captainq.coach.auth;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import com.captainq.coach.proposal.ProposalRepository;

/**
 * 계정 5개(user1~5@captainq.dev)를 서버 켤 때 없으면 만듦. 이미 있으면 그대로 둠 (비밀번호도 안 바꿈)
 * - 로컬·시험(storage.s3.enabled=false): 프론트 개발용과 같은 비밀번호 captainqN!
 * - 운영: AUTH_DEMO_PASSWORD가 있을 때만 그 비밀번호로 (공개된 개발용 비밀번호로는 운영에 못 들어오게, #204 리뷰)
 * 그리고 주인 없는 제안(로그인 전에 만든 데모 데이터)은 모두 user1에게 줌 (12/2 인서 님). user1이 없으면 그대로 둠
 */
@Slf4j
@Component
public class DemoAccountSeeder implements ApplicationRunner {

    private static final int COUNT = 5;
    private static final String OWNER_OF_UNOWNED = "user1@captainq.dev";

    private final UserRepository userRepository;
    private final ProposalRepository proposalRepository;
    private final PasswordEncoder passwordEncoder;
    private final AuthProperties properties;
    private final boolean deployed;

    public DemoAccountSeeder(UserRepository userRepository, ProposalRepository proposalRepository,
                             PasswordEncoder passwordEncoder, AuthProperties properties,
                             @Value("${storage.s3.enabled:false}") boolean deployed) {
        this.userRepository = userRepository;
        this.proposalRepository = proposalRepository;
        this.passwordEncoder = passwordEncoder;
        this.properties = properties;
        this.deployed = deployed;
    }

    @Override
    public void run(ApplicationArguments args) {
        createAccounts();
        userRepository.findByEmail(OWNER_OF_UNOWNED).ifPresent(owner -> {
            int moved = proposalRepository.assignOwnerToUnowned(owner.getId());
            if (moved > 0) {
                log.info("주인 없는 제안 {}개를 {}에게 줬어요", moved, OWNER_OF_UNOWNED);
            }
        });
    }

    private void createAccounts() {
        String demoPassword = properties.demoPassword();
        boolean hasDemoPassword = demoPassword != null && !demoPassword.isBlank();
        if (deployed && !hasDemoPassword) {
            return;
        }
        for (int i = 1; i <= COUNT; i++) {
            String email = "user" + i + "@captainq.dev";
            if (userRepository.findByEmail(email).isPresent()) {
                continue;
            }
            String password = hasDemoPassword ? demoPassword : "captainq" + i + "!";
            try {
                userRepository.saveAndFlush(User.withPassword(email, "사용자" + i, passwordEncoder.encode(password)));
            } catch (DataIntegrityViolationException e) { // 서버 여러 대가 동시에 켜지며 먼저 만든 경우
                log.debug("계정 {}는 다른 서버가 먼저 만들었어요", email);
            }
        }
    }
}
