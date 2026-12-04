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
    private final AuthProperties properties;
    private final DemoAccountPolicy demoAccounts;

    // 없는 이메일로 로그인해도 비밀번호 검사 시간을 똑같이 써서, 응답 시간으로 가입 여부를 알 수 없게 함
    private String dummyHash;

    @Transactional
    public User signup(SignupRequest request) {
        if (demoAccounts.deployed() || !signupOpen()) {
            throw new BusinessException(ErrorCode.SIGNUP_DISABLED);
        }
        String email = normalizeEmail(request.email());
        if (demoAccounts.reserved(email) || userRepository.findByEmail(email).isPresent()) {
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
        Optional<User> user = userRepository.findByEmail(normalizeEmail(request.email())).filter(this::permits);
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
        return userRepository.findById(userId).filter(this::permits);
    }

    private boolean permits(User user) {
        return canUseSession(user.getId());
    }

    public boolean canUseSession(long userId) {
        return !demoAccounts.deployed()
                || userRepository.canAccessProduction(userId, DemoAccountPolicy.EMAILS, demoAccounts.retireSharedAccounts());
    }

    /**
     * 간편 로그인. 이미 연결된 서비스 계정이면 그 사용자, 처음이면
     * - 같은 이메일 계정이 있으면, 그 계정과 이번 서비스 둘 다 이메일을 확인했을 때만 연결 (#204 리뷰).
     *   이메일로 가입한 계정(확인 절차 없음)과 같으면 연결하지 않고 실패 → 처음 가입한 방법으로 로그인
     * - 없으면 새로 만듦 (= 간편 회원가입). 가입이 닫혀 있으면(signupOpen) 실패
     */
    @Transactional
    public User loginWithSocial(SocialProfile profile) {
        if (profile.providerId() == null) {
            throw new SocialLoginException("서비스가 회원 번호를 주지 않았어요");
        }
        Optional<UserSocialAccount> linked =
                socialAccountRepository.findByProviderAndProviderId(profile.provider(), profile.providerId());
        if (linked.isPresent()) {
            User user = linked.get().getUser();
            if (!permits(user)) {
                throw new SocialLoginException("사용할 수 없는 계정이에요");
            }
            return user;
        }
        if (profile.email() == null) { // 서비스가 이메일을 주지 않음
            throw new SocialLoginException("서비스가 이메일을 주지 않았어요");
        }
        String email = normalizeEmail(profile.email());
        Optional<User> sameEmail = userRepository.findByEmail(email);
        if (demoAccounts.reserved(email) || sameEmail.filter(user -> !permits(user)).isPresent()) {
            throw new SocialLoginException("사용할 수 없는 계정이에요");
        }
        if (sameEmail.isPresent() && !(sameEmail.get().isEmailVerified() && profile.emailVerified())) {
            throw new SocialLoginException("같은 이메일 계정이 있지만 양쪽 다 확인된 이메일이 아니라 연결하지 않아요");
        }
        if (sameEmail.isEmpty() && demoAccounts.deployed()
                && (profile.provider() != AuthProvider.GOOGLE || !profile.emailVerified())) {
            throw new SocialLoginException("구글에서 확인한 이메일이 필요해요");
        }
        if (sameEmail.isEmpty() && !signupOpen()) {
            throw new SocialLoginException("새 가입이 꺼져 있어요");
        }
        User user = sameEmail.orElseGet(() -> userRepository.save(
                User.social(email, displayName(profile.name(), email), profile.emailVerified())));
        socialAccountRepository.saveAndFlush(new UserSocialAccount(user, profile.provider(), profile.providerId()));
        return user;
    }

    /**
     * 새 계정을 만들 수 있는지 = 가입 스위치(auth.signup-enabled)가 켜져 있고 로그인 강제(auth.required)도 켜져 있을 때만.
     * 로그인 강제 전에는 로그인 없이 보낸 요청이 모든 제안을 봐서(ProposalAccess), 그때 가입을 열면 새 사람이 남의 제안을 볼 수 있음 (#204 리뷰)
     * 기존 계정 로그인은 언제나 됨
     */
    boolean signupOpen() {
        return properties.signupEnabled() && properties.required();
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
