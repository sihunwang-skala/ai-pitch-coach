package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.CookieAuthorizationRequestRepository;
import com.captainq.coach.auth.oauth2.SocialClientRegistrations;
import com.captainq.coach.auth.oauth2.SocialLoginHandlers;
import com.captainq.coach.global.exception.ErrorCode;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.security.authorization.AuthorizationDecision;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.core.Authentication;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClient;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.client.web.DefaultOAuth2AuthorizationRequestResolver;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizationRequestResolver;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizedClientRepository;
import org.springframework.security.oauth2.core.endpoint.OAuth2AuthorizationRequest;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.security.web.savedrequest.NullRequestCache;

import jakarta.servlet.http.HttpServletRequest;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * 로그인 규칙 (12/2 인서 님)
 * - /api/auth/signup·login·logout·oauth2/**, /api/health는 누구나. 나머지 /api/**는 로그인 필요 → 401 {code:UNAUTHORIZED}
 *   단 auth.required=false(AUTH_REQUIRED, 기본은 true)면 /api/auth/me만 막고 나머지는 예전처럼 열어 둠.
 *   옛 프론트(계정 5개를 브라우저에서만 로그인)를 잠깐 살려야 할 때만 끔. 꺼져 있으면 새 가입도 닫힘 (AuthService.signupOpen)
 * - /api 밖(Swagger, /internal/engine-archive 등 엔진이 부르는 주소)은 지금처럼 열어 둠 (엔진 보관함은 자체 토큰으로 막음)
 * - 세션을 안 만듦: 로그인은 JWT 쿠키(AuthTokenService), 간편 로그인 중간 상태도 쿠키(CookieAuthorizationRequestRepository)
 * - CSRF: Spring CSRF 토큰 대신 Origin 검사(OriginCheckFilter). 운영 주소가 다른 팀과 상위 도메인을 나눠 써서
 *   SameSite=Lax만으로는 같은 사이트의 다른 주소에서 온 POST를 못 막음 (#204 리뷰)
 */
@Configuration
@ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET) // 웹 없이 켜는 시험에서는 빠짐
public class SecurityConfig {

    static final String AUTHORIZATION_BASE = "/api/auth/oauth2/authorization";
    private static final List<String> LOCAL_DEV_ORIGINS =
            List.of("http://localhost:5173", "http://localhost:5174", "http://localhost:8080");

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http, AuthTokenService tokenService, AuthService authService,
                                                   SessionControls sessionControls,
                                                   UserRepository userRepository,
                                                   AuthProperties properties, ClientRegistrationRepository registrations,
                                                   DemoAccountPolicy demoPolicy,
                                                   @Value("${auth.allowed-origins:}") List<String> extraOrigins,
                                                   @Value("${storage.s3.enabled:false}") boolean deployed) {
        if ((deployed || demoPolicy.deployed()) && !properties.required()) {
            throw new IllegalStateException("운영 백엔드는 AUTH_REQUIRED=true가 필요합니다");
        }
        List<String> allowedOrigins = new ArrayList<>(extraOrigins);
        allowedOrigins.add(properties.frontUrl());
        if (!deployed) { // 로컬 개발: Vite 화면 두 개(5173·5174)와 Swagger(8080). 배포는 FRONT_URL·AUTH_ALLOWED_ORIGINS만
            allowedOrigins.addAll(LOCAL_DEV_ORIGINS);
        }
        SocialLoginHandlers handlers = new SocialLoginHandlers(authService, tokenService, properties);
        http
                .csrf(csrf -> csrf.disable()) // 토큰 대신 OriginCheckFilter로 막음
                .httpBasic(basic -> basic.disable())
                .formLogin(form -> form.disable())
                .logout(logout -> logout.disable()) // 로그아웃은 AuthController (쿠키 지우고 204)
                .requestCache(cache -> cache.requestCache(new NullRequestCache()))
                .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(auth -> auth
                        .requestMatchers(HttpMethod.POST, "/api/auth/signup", "/api/auth/login", "/api/auth/logout").permitAll()
                        .requestMatchers("/api/auth/oauth2/**").permitAll()
                        .requestMatchers("/api/health").permitAll()
                        .requestMatchers("/api/auth/me", "/api/auth/me/**").authenticated() // 계정 설정(이름·비밀번호·탈퇴)도
                        .requestMatchers("/api/**").access((authentication, context) -> new AuthorizationDecision(
                                !properties.required() || isLoggedIn(authentication.get())))
                        .anyRequest().permitAll())
                .exceptionHandling(ex -> ex
                        .authenticationEntryPoint(unauthorized(tokenService))
                        .accessDeniedHandler((request, response, denied) -> writeUnauthorized(request, response, tokenService)))
                .addFilterBefore(new OriginCheckFilter(allowedOrigins), UsernamePasswordAuthenticationFilter.class)
                .addFilterBefore(new JwtCookieAuthenticationFilter(tokenService, userRepository, authService, sessionControls), UsernamePasswordAuthenticationFilter.class)
                .oauth2Login(oauth -> oauth
                        .authorizationEndpoint(endpoint -> endpoint
                                .authorizationRequestResolver(onlyConfigured(registrations))
                                .authorizationRequestRepository(new CookieAuthorizationRequestRepository(tokenService, properties)))
                        .redirectionEndpoint(endpoint -> endpoint.baseUri(SocialClientRegistrations.CALLBACK_PATH + "*"))
                        .authorizedClientRepository(new NoStoreAuthorizedClientRepository())
                        .successHandler(handlers.success())
                        .failureHandler(handlers.failure()));
        return http.build();
    }

    // 클라이언트 ID가 없는(꺼진) 서비스는 null → 필터가 넘기고 AuthController.socialDisabled가 /login?error=oauth로 보냄
    private static OAuth2AuthorizationRequestResolver onlyConfigured(ClientRegistrationRepository registrations) {
        DefaultOAuth2AuthorizationRequestResolver delegate =
                new DefaultOAuth2AuthorizationRequestResolver(registrations, AUTHORIZATION_BASE);
        return new OAuth2AuthorizationRequestResolver() {
            @Override
            public OAuth2AuthorizationRequest resolve(HttpServletRequest request) {
                try {
                    return delegate.resolve(request);
                } catch (IllegalArgumentException e) {
                    return null;
                }
            }

            @Override
            public OAuth2AuthorizationRequest resolve(HttpServletRequest request, String clientRegistrationId) {
                try {
                    return delegate.resolve(request, clientRegistrationId);
                } catch (IllegalArgumentException e) {
                    return null;
                }
            }
        };
    }

    private static boolean isLoggedIn(Authentication authentication) {
        return authentication != null && authentication.getPrincipal() instanceof AuthPrincipal;
    }

    private static AuthenticationEntryPoint unauthorized(AuthTokenService tokenService) {
        return (request, response, exception) -> writeUnauthorized(request, response, tokenService);
    }

    // 탈퇴·비밀번호 변경으로 끝난 쿠키였으면 지움 (/me가 없는 계정의 쿠키를 지우던 것과 같은 규칙)
    private static void writeUnauthorized(HttpServletRequest request, HttpServletResponse response,
                                          AuthTokenService tokenService) throws java.io.IOException {
        if (Boolean.TRUE.equals(request.getAttribute(JwtCookieAuthenticationFilter.REVOKED_COOKIE))) {
            tokenService.clearCookie(response);
        }
        ErrorCode code = ErrorCode.UNAUTHORIZED;
        response.setStatus(code.getStatus().value());
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write("{\"code\":\"" + code.name() + "\",\"message\":\"" + code.getMessage() + "\"}");
    }

    // 서비스(구글 등)의 액세스 토큰은 로그인에만 쓰고 버림. 기본값은 서버 메모리에 사용자마다 쌓아 둠
    private static final class NoStoreAuthorizedClientRepository implements OAuth2AuthorizedClientRepository {
        @Override
        public <T extends OAuth2AuthorizedClient> T loadAuthorizedClient(String clientRegistrationId,
                org.springframework.security.core.Authentication principal, HttpServletRequest request) {
            return null;
        }

        @Override
        public void saveAuthorizedClient(OAuth2AuthorizedClient authorizedClient,
                org.springframework.security.core.Authentication principal, HttpServletRequest request,
                HttpServletResponse response) {
        }

        @Override
        public void removeAuthorizedClient(String clientRegistrationId,
                org.springframework.security.core.Authentication principal, HttpServletRequest request,
                HttpServletResponse response) {
        }
    }
}
