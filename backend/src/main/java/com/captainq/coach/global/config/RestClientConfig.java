package com.captainq.coach.global.config;

import com.captainq.coach.engine.EngineProperties;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.util.StringUtils;
import org.springframework.web.client.RestClient;

import java.net.http.HttpClient;
import java.time.Duration;

// 외부 호출용 RestClient 설정 — 엔진 주소·인증·제한 시간을 여기서 한 번만
@Configuration
@EnableConfigurationProperties(EngineProperties.class)
public class RestClientConfig {

    private static final Duration ENGINE_CONNECT_TIMEOUT = Duration.ofSeconds(5);  // 엔진 서버에 연결되기까지 5초
    private static final Duration ENGINE_READ_TIMEOUT = Duration.ofSeconds(30);    // 응답을 다 받기까지 30초 (리포트 원본이 커서 넉넉히)
    // AI를 부르는 호출(메시지 자동 추출)만 2분: AI 답을 최대 2번 기다리고, 엔진이 분석 중이면 그 분석이 AI를 다 쓸 때까지 기다림(엔진 lock)
    private static final Duration ENGINE_SLOW_READ_TIMEOUT = Duration.ofMinutes(2);

    @Bean
    public RestClient engineRestClient(RestClient.Builder builder, EngineProperties engineProperties) {
        return buildEngineRestClient(builder, engineProperties, ENGINE_READ_TIMEOUT);
    }

    // 오래 걸리는 엔진 호출용 (EngineClient.suggestMessages). 주소·인증은 같고 응답 제한 시간만 김
    @Bean
    public RestClient engineSlowRestClient(RestClient.Builder builder, EngineProperties engineProperties) {
        return buildEngineRestClient(builder, engineProperties, ENGINE_SLOW_READ_TIMEOUT);
    }

    private RestClient buildEngineRestClient(RestClient.Builder builder, EngineProperties engineProperties,
                                             Duration readTimeout) {
        // 제한 시간이 없으면 엔진이 멈췄을 때 요청이 끝없이 기다리면서 서버 스레드를 붙잡음
        // 시간을 넘기면 RestClientException이 나서 EngineClient가 ENGINE_UNAVAILABLE(502)로 바꿈
        HttpClient httpClient = HttpClient.newBuilder()
                .connectTimeout(ENGINE_CONNECT_TIMEOUT)
                .build();
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory(httpClient);
        requestFactory.setReadTimeout(readTimeout);

        // RestClient.Builder 빈은 주입받을 때마다 새 것이라(prototype) 두 빈이 설정을 나눠 갖지 않음
        builder.baseUrl(engineProperties.baseUrl())
                .requestFactory(requestFactory);

        // 아이디·비번이 있을 때만 Basic 인증 (배포 엔진). 로컬 엔진은 비워 두면 인증 없이 호출
        if (StringUtils.hasText(engineProperties.username())
                && StringUtils.hasText(engineProperties.password())) {
            builder.defaultHeaders(h ->
                    h.setBasicAuth(engineProperties.username(), engineProperties.password()));
        }
        // 엔진 공유 토큰 — 엔진이 ENGINE_TOKEN을 켜면 이 헤더 없이는 401 (엔진 server.py protect, 고도화 25번)
        // 왜: 엔진 /api가 Ingress로 밖에 열려 있어도 백엔드가 아닌 곳에서는 못 부르게. 비어 있으면 안 붙임(로컬 엔진)
        if (StringUtils.hasText(engineProperties.token())) {
            builder.defaultHeader(EngineProperties.TOKEN_HEADER, engineProperties.token());
        }
        return builder.build();
    }
}
