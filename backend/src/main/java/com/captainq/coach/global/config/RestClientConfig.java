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

    @Bean
    public RestClient engineRestClient(RestClient.Builder builder, EngineProperties engineProperties) {
        // 제한 시간이 없으면 엔진이 멈췄을 때 요청이 끝없이 기다리면서 서버 스레드를 붙잡음
        // 시간을 넘기면 RestClientException이 나서 EngineClient가 ENGINE_UNAVAILABLE(502)로 바꿈
        HttpClient httpClient = HttpClient.newBuilder()
                .connectTimeout(ENGINE_CONNECT_TIMEOUT)
                .build();
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory(httpClient);
        requestFactory.setReadTimeout(ENGINE_READ_TIMEOUT);

        builder.baseUrl(engineProperties.baseUrl())
                .requestFactory(requestFactory);

        // 아이디·비번이 있을 때만 Basic 인증 (배포 엔진). 로컬 엔진은 비워 두면 인증 없이 호출
        if (StringUtils.hasText(engineProperties.username())
                && StringUtils.hasText(engineProperties.password())) {
            builder.defaultHeaders(h ->
                    h.setBasicAuth(engineProperties.username(), engineProperties.password()));
        }
        return builder.build();
    }
}
