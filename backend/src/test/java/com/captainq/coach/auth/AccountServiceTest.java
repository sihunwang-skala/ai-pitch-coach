package com.captainq.coach.auth;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.proposal.ProposalService;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 계정 설정 규칙 (QA 피드백 16번) — 비밀번호 확인, 구글 계정, 탈퇴 때 지우는 순서와 분석 중 막기
class AccountServiceTest {

    private final UserRepository userRepository = mock(UserRepository.class);
    private final UserSocialAccountRepository socialAccountRepository = mock(UserSocialAccountRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final ProposalService proposalService = mock(ProposalService.class);
    private final PasswordEncoder passwordEncoder = mock(PasswordEncoder.class);
    private final AccountService service = new AccountService(userRepository, socialAccountRepository,
            proposalRepository, proposalService, passwordEncoder);

    private User emailUser() {
        User user = User.withPassword("a@example.com", "이름", "hash");
        when(userRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(user));
        when(passwordEncoder.matches("right1234", "hash")).thenReturn(true);
        return user;
    }

    private User googleUser() {
        User user = User.social("g@example.com", "구글", true);
        when(userRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(user));
        return user;
    }

    private static Proposal proposal(long id) {
        Proposal proposal = mock(Proposal.class);
        when(proposal.getId()).thenReturn(id);
        return proposal;
    }

    @Test
    void 없는_계정이면_UNAUTHORIZED() {
        when(userRepository.findByIdForUpdate(7L)).thenReturn(Optional.empty());
        assertThatThrownBy(() -> service.updateName(7L, "새 이름"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.UNAUTHORIZED);
        assertThatThrownBy(() -> service.withdraw(7L, "right1234"))
                .extracting("errorCode").isEqualTo(ErrorCode.UNAUTHORIZED);
    }

    @Test
    void 이름은_앞뒤_빈칸을_지우고_바꿈() {
        User user = emailUser();
        assertThat(service.updateName(7L, "  새 이름 ").getName()).isEqualTo("새 이름");
        assertThat(user.getName()).isEqualTo("새 이름");
    }

    @Test
    void 비밀번호는_지금_비밀번호가_맞을_때만_바꿈() {
        User user = emailUser();
        when(passwordEncoder.encode("new12345")).thenReturn("new-hash");

        assertThatThrownBy(() -> service.changePassword(7L, "wrong1234", "new12345"))
                .extracting("errorCode").isEqualTo(ErrorCode.PASSWORD_MISMATCH);
        assertThat(user.getPasswordHash()).isEqualTo("hash");
        assertThat(user.getTokenVersion()).isZero();

        assertThat(service.changePassword(7L, "right1234", "new12345")).isSameAs(user);
        assertThat(user.getPasswordHash()).isEqualTo("new-hash");
        assertThat(user.getTokenVersion()).isEqualTo(1); // 그전의 로그인 쿠키는 모두 끝남
    }

    @Test
    void 구글_계정은_비밀번호를_바꿀_수_없음() {
        googleUser();
        assertThatThrownBy(() -> service.changePassword(7L, "any12345", "new12345"))
                .extracting("errorCode").isEqualTo(ErrorCode.PASSWORD_NOT_SET);
    }

    @Test
    void 이메일_계정_탈퇴는_비밀번호가_틀리면_아무것도_안_지움() {
        emailUser();
        assertThatThrownBy(() -> service.withdraw(7L, "wrong1234"))
                .extracting("errorCode").isEqualTo(ErrorCode.PASSWORD_MISMATCH);
        assertThatThrownBy(() -> service.withdraw(7L, null))
                .extracting("errorCode").isEqualTo(ErrorCode.PASSWORD_MISMATCH);
        verify(proposalService, never()).deleteProposal(anyLong());
        verify(userRepository, never()).delete(any());
    }

    @Test
    void 탈퇴하면_내_제안을_모두_지운_뒤_계정을_지움() {
        User user = emailUser();
        List<Proposal> proposals = List.of(proposal(1L), proposal(2L));
        when(proposalRepository.findAllByOwnerIdOrderByUpdatedAtDesc(7L)).thenReturn(proposals);

        service.withdraw(7L, "right1234");

        InOrder order = inOrder(proposalService, socialAccountRepository, userRepository);
        order.verify(proposalService).deleteProposal(1L);
        order.verify(proposalService).deleteProposal(2L);
        order.verify(socialAccountRepository).deleteAllByUserId(7L);
        order.verify(userRepository).delete(user);
    }

    @Test
    void 구글_계정은_비밀번호_없이_탈퇴() {
        User user = googleUser();
        when(proposalRepository.findAllByOwnerIdOrderByUpdatedAtDesc(7L)).thenReturn(List.of());
        service.withdraw(7L, null);
        verify(userRepository).delete(user);
    }

    @Test
    void 분석_중인_회차가_있으면_탈퇴를_막음() {
        emailUser();
        List<Proposal> proposals = List.of(proposal(1L), proposal(2L));
        when(proposalRepository.findAllByOwnerIdOrderByUpdatedAtDesc(7L)).thenReturn(proposals);
        doThrow(new BusinessException(ErrorCode.PROPOSAL_ANALYZING)).when(proposalService).deleteProposal(2L);

        assertThatThrownBy(() -> service.withdraw(7L, "right1234"))
                .extracting("errorCode").isEqualTo(ErrorCode.ACCOUNT_ANALYZING);
        verify(userRepository, never()).delete(any());
        verify(socialAccountRepository, never()).deleteAllByUserId(anyLong());
    }
}
