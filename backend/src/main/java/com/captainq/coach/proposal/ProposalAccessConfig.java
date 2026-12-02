package com.captainq.coach.proposal;

import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
@RequiredArgsConstructor
public class ProposalAccessConfig implements WebMvcConfigurer {

    private final ProposalAccess proposalAccess;

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(new ProposalAccessInterceptor(proposalAccess))
                .addPathPatterns("/api/proposals/*", "/api/proposals/*/**");
    }
}
