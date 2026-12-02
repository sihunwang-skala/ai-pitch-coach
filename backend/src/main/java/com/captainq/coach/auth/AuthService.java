package com.captainq.coach.auth;

import com.captainq.coach.auth.dto.LoginRequest;
import com.captainq.coach.auth.dto.SignupRequest;
import com.captainq.coach.auth.oauth2.SocialProfile;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Locale;
import java.util.Optional;

@Service
@RequiredArgsConstructor
public class AuthService {

    private final UserRepository userRepository;
    private final UserSocialAccountRepository socialAccountRepository;
    private final PasswordEncoder passwordEncoder;

    // 없는 이메일로 로그인해도 비밀번호 검사 시간을 똑같이 써서, 응답 시간으로 가입 여부를 알 수 없게 함
    private String dummyHash;

    @Transactional
    public User signup(SignupRequest request) {
        String email = normalizeEmail(request.email());
        if (userRepository.findByEmail(email).isPresent()) {
            throw new BusinessException(ErrorCode.EMAIL_ALREADY_EXISTS);
        }
        try {
            return userRepository.saveAndFlush(
                    User.withPassword(email, request.name().trim(), passwordEncoder.encode(request.password())));
        } catch (DataIntegrityViolationException e) { // 같은 이메일로 동시에 가입
            throw new BusinessException(ErrorCode.EMAIL_ALREADY_EXISTS);
        }
    }

    @Transactional(readOnly = true)
    public User login(LoginRequest request) {
        Optional<User> user = userRepository.findByEmail(normalizeEmail(request.email()));
        String hash = user.map(User::getPasswordHash).orElse(null);
        if (hash == null) { // 없는 이메일이거나 간편 로그인으로만 가입한 계정
            passwordEncoder.matches(request.password(), dummyHash());
            throw new BusinessException(ErrorCode.INVALID_CREDENTIALS);
        }
        if (!passwordEncoder.matches(request.password(), hash)) {
            throw new BusinessException(ErrorCode.INVALID_CREDENTIALS);
        }
        return user.get();
    }

    @Transactional(readOnly = true)
    public Optional<User> find(long userId) {
        return userRepository.findById(userId);
    }

    /**
     * 간편 로그인. 이미 연결된 서비스 계정이면 그 사용자, 처음이면
     * - 같은 이메일 계정이 있고 서비스가 이메일을 확인했으면 그 계정에 연결 (12/2 인서 님: 같은 이메일 = 같은 계정)
     * - 없으면 새로 만듦 (= 간편 회원가입)
     */
    @Transactional
    public User loginWithSocial(SocialProfile profile) {
        if (profile.providerId() == null) {
            throw new SocialLoginException("서비스가 회원 번호를 주지 않았어요");
        }
        Optional<UserSocialAccount> linked =
                socialAccountRepository.findByProviderAndProviderId(profile.provider(), profile.providerId());
        if (linked.isPresent()) {
            return linked.get().getUser();
        }
        if (profile.email() == null) { // 카카오·네이버에서 이메일 제공에 동의하지 않음
            throw new SocialLoginException("서비스가 이메일을 주지 않았어요");
        }
        String email = normalizeEmail(profile.email());
        Optional<User> sameEmail = userRepository.findByEmail(email);
        if (sameEmail.isPresent() && !profile.emailVerified()) {
            throw new SocialLoginException("확인되지 않은 이메일이라 기존 계정에 연결하지 않아요");
        }
        User user = sameEmail.orElseGet(() -> userRepository.save(User.social(email, displayName(profile.name(), email))));
        socialAccountRepository.saveAndFlush(new UserSocialAccount(user, profile.provider(), profile.providerId()));
        return user;
    }

    static String normalizeEmail(String email) {
        return email.trim().toLowerCase(Locale.ROOT);
    }

    private static String displayName(String name, String email) {
        String value = (name == null || name.isBlank()) ? email.substring(0, email.indexOf('@')) : name.trim();
        return value.length() > 100 ? value.substring(0, 100) : value;
    }

    private String dummyHash() {
        if (dummyHash == null) {
            dummyHash = passwordEncoder.encode("dummy-password-for-timing");
        }
        return dummyHash;
    }

    // 간편 로그인 실패 → 화면은 /login?error=oauth (이유는 서버 로그에만)
    public static class SocialLoginException extends RuntimeException {
        public SocialLoginException(String message) {
            super(message);
        }
    }
}
