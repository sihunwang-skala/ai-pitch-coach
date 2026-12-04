package com.captainq.coach.auth;

import com.captainq.coach.auth.dto.AuthUserResponse;
import com.captainq.coach.auth.dto.ChangePasswordRequest;
import com.captainq.coach.auth.dto.LoginRequest;
import com.captainq.coach.auth.dto.SignupRequest;
import com.captainq.coach.auth.dto.UpdateNameRequest;
import com.captainq.coach.auth.dto.WithdrawRequest;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.function.Supplier;

// 로그인·회원가입. 로그인 유지는 HttpOnly 쿠키(AuthTokenService). 간편 로그인 시작·콜백은 Spring Security가 처리 (SecurityConfig)
@RestController
@RequestMapping("/api/auth")
@RequiredArgsConstructor
public class AuthController {

    private final LoginAttempts loginAttempts;
    private final AuthService authService;
    private final AccountService accountService;
    private final AuthTokenService tokenService;
    private final AuthProperties properties;
    private final SessionControls sessionControls;

    // 가입하면 바로 로그인된 상태. 이메일 중복 409 EMAIL_ALREADY_EXISTS
    @PostMapping("/signup")
    public ResponseEntity<AuthUserResponse> signup(@Valid @RequestBody SignupRequest request, HttpServletResponse response) {
        User user = authService.signup(request);
        tokenService.writeCookie(response, user, AuthProvider.EMAIL);
        return ResponseEntity.status(HttpStatus.CREATED).body(AuthUserResponse.of(user, AuthProvider.EMAIL));
    }

    // 틀리면 401 INVALID_CREDENTIALS (없는 이메일·틀린 비밀번호·간편 로그인 전용 계정 모두 같은 답)
    @PostMapping("/login")
    public AuthUserResponse login(@Valid @RequestBody LoginRequest request, HttpServletResponse response) {
        loginAttempts.admit();
        sessionControls.beforePasswordAttempt(request.email());
        User user = authService.login(request);
        sessionControls.passwordAccepted(request.email());
        tokenService.writeCookie(response, user, AuthProvider.EMAIL);
        return AuthUserResponse.of(user, AuthProvider.EMAIL);
    }

    @PostMapping("/logout")
    public ResponseEntity<Void> logout(HttpServletRequest request, HttpServletResponse response) {
        tokenService.readCookie(request).ifPresent(token ->
                tokenService.parse(token).ifPresent(session -> sessionControls.revoke(token, session.expiresAt())));
        tokenService.clearCookie(response);
        return ResponseEntity.noContent().build();
    }

    // 로그인 안 했으면 SecurityConfig가 401. 쿠키는 맞는데 계정이 지워졌으면 쿠키를 지우고 401
    @GetMapping("/me")
    public AuthUserResponse me(@AuthenticationPrincipal AuthPrincipal principal, HttpServletResponse response) {
        return authService.find(principal.userId())
                .map(user -> AuthUserResponse.of(user, principal.provider()))
                .orElseThrow(() -> {
                    tokenService.clearCookie(response);
                    return new BusinessException(ErrorCode.UNAUTHORIZED);
                });
    }

    // ── 계정 설정 (QA 피드백 16번) ── 없는 계정이면 /me처럼 쿠키를 지우고 401 UNAUTHORIZED

    // 이름 바꾸기. 바뀐 사용자를 /me와 같은 모양으로 돌려줌. 빈 이름·50자 넘음은 400 INVALID_INPUT
    @PatchMapping("/me")
    public AuthUserResponse updateMe(@AuthenticationPrincipal AuthPrincipal principal,
                                     @Valid @RequestBody UpdateNameRequest request, HttpServletResponse response) {
        User user = clearCookieIfGone(response, () -> accountService.updateName(principal.userId(), request.name()));
        return AuthUserResponse.of(user, principal.provider());
    }

    // 비밀번호 바꾸기 (이메일로 가입한 계정만). 지금 비밀번호가 틀리면 400 PASSWORD_MISMATCH,
    // 비밀번호가 없는 계정(구글)은 409 PASSWORD_NOT_SET, 새 비밀번호 규칙(가입과 같음)에 안 맞으면 400 INVALID_INPUT
    // 바꾸면 다른 기기의 로그인은 끝나고(쿠키 판 +1), 이 기기에는 새 판으로 쿠키를 다시 줘서 로그인이 이어짐 (#371 리뷰)
    @PutMapping("/me/password")
    public ResponseEntity<Void> changePassword(@AuthenticationPrincipal AuthPrincipal principal,
                                               @Valid @RequestBody ChangePasswordRequest request,
                                               HttpServletResponse response) {
        User user = clearCookieIfGone(response, () ->
                accountService.changePassword(principal.userId(), request.currentPassword(), request.newPassword()));
        tokenService.writeCookie(response, user, principal.provider());
        return ResponseEntity.noContent().build();
    }

    // 회원 탈퇴. 내 제안과 딸린 자료를 모두 지우고 계정을 지운 뒤 쿠키를 지움 (204).
    // 비밀번호가 있는 계정은 본문 password로 다시 확인 (틀리면 400 PASSWORD_MISMATCH). 분석 중인 회차가 있으면 409 ACCOUNT_ANALYZING
    @DeleteMapping("/me")
    public ResponseEntity<Void> withdraw(@AuthenticationPrincipal AuthPrincipal principal,
                                         @RequestBody(required = false) WithdrawRequest request,
                                         HttpServletResponse response) {
        clearCookieIfGone(response, () -> {
            accountService.withdraw(principal.userId(), request == null ? null : request.password());
            return null;
        });
        tokenService.clearCookie(response);
        return ResponseEntity.noContent().build();
    }

    private <T> T clearCookieIfGone(HttpServletResponse response, Supplier<T> action) {
        try {
            return action.get();
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.UNAUTHORIZED) {
                tokenService.clearCookie(response);
            }
            throw e;
        }
    }

    // 간편 로그인 시작은 Spring Security 필터가 먼저 받아 서비스로 보냄.
    // 여기까지 왔으면 그 서비스가 꺼져 있음(클라이언트 ID 없음)이거나 모르는 서비스 → 로그인 화면으로 돌려보냄
    @GetMapping("/oauth2/authorization/{provider}")
    public ResponseEntity<Void> socialDisabled(@PathVariable String provider) {
        return ResponseEntity.status(HttpStatus.FOUND)
                .header(HttpHeaders.LOCATION, properties.frontUrl() + "/login?error=oauth")
                .build();
    }
}
