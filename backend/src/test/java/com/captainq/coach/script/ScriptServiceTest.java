package com.captainq.coach.script;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.dto.ScriptSlideUpdateRequest;
import com.captainq.coach.script.dto.ScriptView;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 발표 스크립트의 DB 일. 화면 값 계산은 진짜 ScriptAssembler를 씀
class ScriptServiceTest {

    private final ScriptSlideRepository scriptSlideRepository = mock(ScriptSlideRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final KeyMessageRepository keyMessageRepository = mock(KeyMessageRepository.class);
    private final ScriptService service = new ScriptService(scriptSlideRepository, proposalRepository,
            keyMessageRepository, new ScriptAssembler());

    private final Proposal proposal = mock(Proposal.class);

    @Test
    void 화면_전체는_장_번호_순서의_줄과_제안의_발표_시간으로_만듦() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getPresentationMinutes()).thenReturn(10);
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "안녕하십니까."), slide(2, "목차", "")));

        ScriptView view = service.getScript(7L);

        assertThat(view.limitSec()).isEqualTo(600);
        assertThat(view.slides()).extracting("slideNo", "title", "text")
                .containsExactly(tuple(1, "표지", "안녕하십니까."), tuple(2, "목차", ""));
    }

    @Test
    void 없는_제안의_화면을_달라고_하면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.getScript(7L)).isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
    }

    @Test
    void 읽은_장들로_스크립트_줄을_만듦_글은_노트_없으면_빈_글() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.existsByProposalId(7L)).thenReturn(false);

        service.createSlides(7L, List.of(
                new SlideContent(1, "표지", "2026 제안", "안녕하십니까."),
                new SlideContent(2, "목차", null, null)));

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<ScriptSlide>> saved = ArgumentCaptor.forClass(List.class);
        verify(scriptSlideRepository).saveAll(saved.capture());
        assertThat(saved.getValue())
                .extracting(ScriptSlide::getSlideNo, ScriptSlide::getTitle, ScriptSlide::getSourceText,
                        ScriptSlide::getText, ScriptSlide::isAiDraft)
                .containsExactly(tuple(1, "표지", "2026 제안", "안녕하십니까.", false),
                        tuple(2, "목차", null, "", false));
    }

    @Test
    void 스크립트_줄이_이미_있으면_다시_만들지_않음() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.existsByProposalId(7L)).thenReturn(true);

        service.createSlides(7L, List.of(new SlideContent(1, "표지", null, null)));

        verify(scriptSlideRepository, never()).saveAll(anyList());
    }

    @Test
    void 한_장의_글을_바꾸고_바뀐_화면을_돌려줌() {
        ScriptSlide second = slide(2, "목차", "예전 글");
        when(scriptSlideRepository.findByProposalIdAndSlideNo(7L, 2)).thenReturn(Optional.of(second));
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "안녕하십니까."), second));

        ScriptView view = service.updateSlide(7L, 2, new ScriptSlideUpdateRequest("새로 쓴 글"));

        assertThat(second.getText()).isEqualTo("새로 쓴 글");
        assertThat(view.slides()).extracting("slideNo", "text")
                .containsExactly(tuple(1, "안녕하십니까."), tuple(2, "새로 쓴 글"));
    }

    @Test
    void 없는_장을_고치려고_하면_SCRIPT_SLIDE_NOT_FOUND() {
        when(scriptSlideRepository.findByProposalIdAndSlideNo(7L, 99)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.updateSlide(7L, 99, new ScriptSlideUpdateRequest("글")))
                .isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.SCRIPT_SLIDE_NOT_FOUND);
    }

    private ScriptSlide slide(int slideNo, String title, String text) {
        return ScriptSlide.drafted(proposal, new SlideContent(slideNo, title, null, text));
    }
}
