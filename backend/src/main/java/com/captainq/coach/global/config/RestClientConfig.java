package com.captainq.coach.global.config;

import com.captainq.coach.engine.EngineProperties;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.util.StringUtils;
import org.springframework.web.client.RestClient;

// 외부 호출용 RestClient 설정 — 엔진 주소·인증을 여기서 한 번만
@Configuration
@EnableConfigurationProperties(EngineProperties.class)
public class RestClientConfig {

    @Bean
    public RestClient engineRestClient(RestClient.Builder builder, EngineProperties engineProperties) {
        builder.baseUrl(engineProperties.baseUrl());

        // 아이디·비번이 있을 때만 Basic 인증 (배포 엔진). 로컬 엔진은 비워 두면 인증 없이 호출
        if (StringUtils.hasText(engineProperties.username())
                && StringUtils.hasText(engineProperties.password())) {
            builder.defaultHeaders(h ->
                    h.setBasicAuth(engineProperties.username(), engineProperties.password()));
        }
        return builder.build();
    }
}
