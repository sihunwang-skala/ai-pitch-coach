package com.captainq.coach.auth;

import com.captainq.coach.auth.dto.AuthUserResponse;
import com.captainq.coach.auth.dto.LoginRequest;
import com.captainq.coach.auth.dto.SignupRequest;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

// 로그인·회원가입. 로그인 유지는 HttpOnly 쿠키(AuthTokenService). 간편 로그인 시작·콜백은 Spring Security가 처리 (SecurityConfig)
@RestController
@RequestMapping("/api/auth")
@RequiredArgsConstructor
public class AuthController {

    private final AuthService authService;
    private final AuthTokenService tokenService;
    private final AuthProperties properties;

    // 가입하면 바로 로그인된 상태. 이메일 중복 409 EMAIL_ALREADY_EXISTS
    @PostMapping("/signup")
    public ResponseEntity<AuthUserResponse> signup(@Valid @RequestBody SignupRequest request, HttpServletResponse response) {
        User user = authService.signup(request);
        tokenService.writeCookie(response, user.getId(), AuthProvider.EMAIL);
        return ResponseEntity.status(HttpStatus.CREATED).body(AuthUserResponse.of(user, AuthProvider.EMAIL));
    }

    // 틀리면 401 INVALID_CREDENTIALS (없는 이메일·틀린 비밀번호·간편 로그인 전용 계정 모두 같은 답)
    @PostMapping("/login")
    public AuthUserResponse login(@Valid @RequestBody LoginRequest request, HttpServletResponse response) {
        User user = authService.login(request);
        tokenService.writeCookie(response, user.getId(), AuthProvider.EMAIL);
        return AuthUserResponse.of(user, AuthProvider.EMAIL);
    }

    @PostMapping("/logout")
    public ResponseEntity<Void> logout(HttpServletResponse response) {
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

    // 간편 로그인 시작은 Spring Security 필터가 먼저 받아 서비스로 보냄.
    // 여기까지 왔으면 그 서비스가 꺼져 있음(클라이언트 ID 없음)이거나 모르는 서비스 → 로그인 화면으로 돌려보냄
    @GetMapping("/oauth2/authorization/{provider}")
    public ResponseEntity<Void> socialDisabled(@PathVariable String provider) {
        return ResponseEntity.status(HttpStatus.FOUND)
                .header(HttpHeaders.LOCATION, properties.frontUrl() + "/login?error=oauth")
                .build();
    }
}
