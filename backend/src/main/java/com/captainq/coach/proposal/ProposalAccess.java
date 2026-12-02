package com.captainq.coach.proposal;

import com.captainq.coach.auth.AuthPrincipal;
import com.captainq.coach.auth.AuthProperties;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;

import java.util.Optional;

/**
 * 제안은 주인만 봄. 남의 제안은 없는 것처럼 404 PROPOSAL_NOT_FOUND (있는지조차 알 수 없게).
 * 회차·문서·리포트·질의응답·코치는 모두 /api/proposals/{id}/… 아래라 제안만 막으면 됨 (ProposalAccessInterceptor).
 * 각 서비스는 이미 "그 제안의 회차·문서인지"를 확인함. 제안 주소 밖인 영상(/api/videos)은 VideoService가 여기를 부름
 *
 * 로그인 강제 전(auth.required=false)에 로그인 없이 온 요청은 예전처럼 다 봄 — 프론트가 서버 로그인으로 바뀌는 동안만
 */
@Component
@RequiredArgsConstructor
public class ProposalAccess {

    private final ProposalRepository proposalRepository;
    private final AuthProperties authProperties;

    public Optional<Long> currentUserId() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        if (authentication != null && authentication.getPrincipal() instanceof AuthPrincipal principal) {
            return Optional.of(principal.userId());
        }
        return Optional.empty();
    }

    public boolean anonymousAllowed() {
        return !authProperties.required();
    }

    // 내 제안이 아니면 404. 없는 제안도 같은 404
    public void check(Long proposalId) {
        if (!canAccess(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
    }

    public boolean canAccess(Long proposalId) {
        return currentUserId()
                .map(userId -> proposalRepository.existsByIdAndOwnerId(proposalId, userId))
                .orElseGet(this::anonymousAllowed);
    }
}
