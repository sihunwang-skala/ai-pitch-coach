package com.captainq.coach.auth;

import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.time.Duration;
import java.util.Optional;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 운영(storage.s3.enabled=true)에서는 AUTH_DEMO_PASSWORD가 있을 때만, 그 비밀번호로 계정 5개를 만듦
class DemoAccountSeederTest {

    private static AuthProperties props(String demoPassword) {
        AuthProperties.Client off = new AuthProperties.Client("", "");
        return new AuthProperties("http://localhost:5173", "", Duration.ofDays(7), true, false, demoPassword,
                new AuthProperties.Cookie("captainq_auth", true),
                new AuthProperties.OAuth2("http://localhost:5173", off, off, off));
    }

    @Test
    void 운영에서_비밀번호가_없으면_안_만듦() {
        UserRepository users = mock(UserRepository.class);
        new DemoAccountSeeder(users, mock(ProposalRepository.class), mock(PasswordEncoder.class), props(""), true).run(null);
        verify(users, never()).saveAndFlush(any());
    }

    @Test
    void 운영에서는_AUTH_DEMO_PASSWORD로_만들고_개발용_비밀번호는_안_씀() {
        UserRepository users = mock(UserRepository.class);
        PasswordEncoder encoder = mock(PasswordEncoder.class);
        when(users.findByEmail(anyString())).thenReturn(Optional.empty());
        when(encoder.encode(anyString())).thenReturn("hash");
        new DemoAccountSeeder(users, mock(ProposalRepository.class), encoder, props("prod-Secret-9"), true).run(null);
        verify(encoder, times(5)).encode("prod-Secret-9");
        verify(encoder, never()).encode("captainq1!");
        verify(users, times(5)).saveAndFlush(any());
    }

    @Test
    void 로컬은_개발용_비밀번호로_없는_계정만() {
        UserRepository users = mock(UserRepository.class);
        PasswordEncoder encoder = mock(PasswordEncoder.class);
        when(users.findByEmail(anyString())).thenReturn(Optional.empty());
        when(users.findByEmail("user1@captainq.dev")).thenReturn(Optional.of(User.withPassword("user1@captainq.dev", "사용자1", "h")));
        when(encoder.encode(anyString())).thenReturn("hash");
        new DemoAccountSeeder(users, mock(ProposalRepository.class), encoder, props(""), false).run(null);
        verify(encoder, never()).encode("captainq1!");
        verify(encoder).encode("captainq2!");
        verify(users, times(4)).saveAndFlush(any());
    }
}
