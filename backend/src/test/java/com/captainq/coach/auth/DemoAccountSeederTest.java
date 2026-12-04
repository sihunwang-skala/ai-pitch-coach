package com.captainq.coach.auth;

import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.password.PasswordEncoder;

import static org.mockito.Mockito.*;

class DemoAccountSeederTest {
    private final UserRepository users = mock(UserRepository.class);
    private final PasswordEncoder encoder = mock(PasswordEncoder.class);

    @Test
    void deployedStartupNeverSeedsUsers() {
        new DemoAccountSeeder(users, encoder, new DemoAccountPolicy(true, false)).run(null);
        verifyNoInteractions(users, encoder);
    }

    @Test
    void localDemoKeepsSeparateDevelopmentPasswords() {
        new DemoAccountSeeder(users, encoder, new DemoAccountPolicy(false, false)).run(null);
        verify(encoder).encode("captainq1!");
        verify(encoder).encode("captainq5!");
        verify(users, times(5)).saveAndFlush(any());
    }
}
