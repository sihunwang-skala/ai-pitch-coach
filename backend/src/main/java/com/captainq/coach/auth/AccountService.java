package com.captainq.coach.auth;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.proposal.ProposalService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

/**
 * 계정 설정 (QA 피드백 16번): 이름 바꾸기 · 비밀번호 바꾸기 · 회원 탈퇴.
 * 없는 계정(쿠키는 맞는데 이미 지워짐)이면 UNAUTHORIZED — 컨트롤러가 쿠키를 지움 (/me와 같은 규칙)
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AccountService {

    private final UserRepository userRepository;
    private final UserSocialAccountRepository socialAccountRepository;
    private final ProposalRepository proposalRepository;
    private final ProposalService proposalService;
    private final PasswordEncoder passwordEncoder;

    @Transactional
    public User updateName(long userId, String name) {
        User user = findUser(userId);
        user.changeName(name.trim());
        return user;
    }

    // 비밀번호가 없는 계정(구글로만 가입)은 409 PASSWORD_NOT_SET, 지금 비밀번호가 틀리면 400 PASSWORD_MISMATCH
    // 바꾸면 쿠키 판(tokenVersion)이 올라 그전의 로그인 쿠키가 모두 끝남. 돌려준 사용자로 컨트롤러가 이 기기의 쿠키를 다시 줌
    @Transactional
    public User changePassword(long userId, String currentPassword, String newPassword) {
        User user = findUser(userId);
        if (user.getPasswordHash() == null) {
            throw new BusinessException(ErrorCode.PASSWORD_NOT_SET);
        }
        if (!passwordEncoder.matches(currentPassword, user.getPasswordHash())) {
            throw new BusinessException(ErrorCode.PASSWORD_MISMATCH);
        }
        user.changePassword(passwordEncoder.encode(newPassword));
        return user;
    }

    /**
     * 회원 탈퇴. 비밀번호가 있는 계정은 비밀번호를 다시 확인 (틀리거나 비면 400 PASSWORD_MISMATCH).
     * 내 제안을 하나씩 제안 삭제(ProposalService.deleteProposal)와 똑같이 지움 — 회차·문서·영상·스크립트·질문·메시지·리포트 줄,
     * 저장소 파일·Q&A 발표·엔진 받아쓰기 세션은 정리 작업(ProposalCleanup)으로 커밋 뒤에, 엔진 리포트·발표 건은 커밋 뒤 한 번.
     * 분석 중인 회차가 하나라도 있으면 아무것도 지우지 않고 409 ACCOUNT_ANALYZING (한 트랜잭션이라 앞서 지운 제안도 되돌림).
     * 마지막에 간편 로그인 연결과 사용자 줄을 지움 — 사용자가 없으면 필터가 다른 기기의 쿠키도 거절 (JwtCookieAuthenticationFilter)
     */
    @Transactional
    public void withdraw(long userId, String password) {
        User user = findUser(userId);
        if (user.getPasswordHash() != null
                && (password == null || !passwordEncoder.matches(password, user.getPasswordHash()))) {
            throw new BusinessException(ErrorCode.PASSWORD_MISMATCH);
        }
        List<Proposal> proposals = proposalRepository.findAllByOwnerIdOrderByUpdatedAtDesc(userId);
        for (Proposal proposal : proposals) {
            try {
                proposalService.deleteProposal(proposal.getId());
            } catch (BusinessException e) {
                if (e.getErrorCode() == ErrorCode.PROPOSAL_ANALYZING) {
                    throw new BusinessException(ErrorCode.ACCOUNT_ANALYZING);
                }
                throw e;
            }
        }
        socialAccountRepository.deleteAllByUserId(userId);
        userRepository.delete(user);
        log.info("회원 탈퇴: userId={} proposals={}", userId, proposals.size());
    }

    // 계정을 고치는 요청은 모두 사용자 줄을 잠그고 읽음 — 겹치면 뒤 요청이 앞 요청의 커밋을 기다렸다가 바뀐 값을 읽음 (#371 리뷰)
    private User findUser(long userId) {
        return userRepository.findByIdForUpdate(userId)
                .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
    }
}
