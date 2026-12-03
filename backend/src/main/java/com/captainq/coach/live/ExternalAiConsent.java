package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;

public final class ExternalAiConsent {
    public static final String HEADER = "X-External-AI-Consent";

    private ExternalAiConsent() {}

    public static void require(boolean granted) {
        if (!granted) throw new BusinessException(ErrorCode.EXTERNAL_AI_CONSENT_REQUIRED);
    }
}
