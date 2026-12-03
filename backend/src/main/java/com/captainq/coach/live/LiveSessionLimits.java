package com.captainq.coach.live;

import jakarta.validation.constraints.Min;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

@Validated
@ConfigurationProperties(prefix = "live.session-limits")
public record LiveSessionLimits(@Min(1) int openPerHour, @Min(1) int startsPerSixHours) {}
