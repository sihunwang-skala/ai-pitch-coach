package com.captainq.coach.proposal;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.servlet.HandlerInterceptor;
import org.springframework.web.servlet.HandlerMapping;

import java.util.Map;

/**
 * /api/proposals/{id} 와 그 아래 주소(회차·문서·리포트·질의응답·코치 …)를 부르기 전에 내 제안인지 확인.
 * 주소의 변수 이름이 id 또는 proposalId라서 둘 다 봄 (컨트롤러마다 다름)
 */
@RequiredArgsConstructor
public class ProposalAccessInterceptor implements HandlerInterceptor {

    private final ProposalAccess proposalAccess;

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        @SuppressWarnings("unchecked")
        Map<String, String> variables = (Map<String, String>) request.getAttribute(HandlerMapping.URI_TEMPLATE_VARIABLES_ATTRIBUTE);
        if (variables == null) {
            return true;
        }
        String value = variables.containsKey("proposalId") ? variables.get("proposalId") : variables.get("id");
        if (value == null) {
            return true;
        }
        try {
            proposalAccess.check(Long.valueOf(value));
        } catch (NumberFormatException e) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        return true;
    }
}
