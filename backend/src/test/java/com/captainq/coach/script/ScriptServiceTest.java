package com.captainq.coach.script;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.document.SlidePreview;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.keymessage.KeyMessageSource;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.dto.ScriptSlideUpdateRequest;
import com.captainq.coach.script.dto.ScriptView;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 발표 스크립트의 DB 일. 화면 값 계산은 진짜 ScriptAssembler를 씀
class ScriptServiceTest {

    private final ScriptSlideRepository scriptSlideRepository = mock(ScriptSlideRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final KeyMessageRepository keyMessageRepository = mock(KeyMessageRepository.class);
    private final DocumentService documentService = mock(DocumentService.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final ScriptService service = new ScriptService(scriptSlideRepository, proposalRepository,
            keyMessageRepository, new ScriptAssembler(), documentService, objectStorage);

    private static final DocumentRef SOURCE = new DocumentRef(3L, 1); // 지금 올려 둔 발표 자료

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

    // ── 장표 그림 주소 ──

    @Test
    void 그림이_있는_장만_주소를_주고_없는_장은_null() {
        givenTwoSlides();
        // 지금 자료(문서 3번 v1)의 그림이 1장까지만 있음
        when(documentService.findSlidePreview(7L)).thenReturn(Optional.of(new SlidePreview(7L, 3L, 1, 1)));
        when(objectStorage.createDownloadUrl("slides/7/3-v1/1.jpg")).thenReturn("https://s3/1.jpg?sig");

        ScriptView view = service.getScript(7L);

        assertThat(view.slides()).extracting("imageUrl").containsExactly("https://s3/1.jpg?sig", null);
        assertThat(view.slidesKey()).isEqualTo("3-v1"); // 자료가 바뀌면 이 값이 바뀜 (화면이 그림을 새로 기다림)
    }

    @Test
    void 그림을_아직_안_만들었거나_발표_자료가_없으면_모두_null() {
        givenTwoSlides();
        when(documentService.findSlidePreview(7L)).thenReturn(Optional.of(new SlidePreview(7L, 3L, 1, null)));
        assertThat(service.getScript(7L).slides()).extracting("imageUrl").containsExactly(null, null);

        when(documentService.findSlidePreview(7L)).thenReturn(Optional.empty());
        assertThat(service.getScript(7L).slides()).extracting("imageUrl").containsExactly(null, null);
        assertThat(service.getScript(7L).slidesKey()).isNull();
        verify(objectStorage, never()).createDownloadUrl(any());
    }

    @Test
    void 스크립트_줄이_옛_자료_것이면_새_자료의_그림_주소를_주지_않음() { // 다시 올린 직후: 장 번호가 안 맞을 수 있음
        givenTwoSlides();
        when(documentService.findSlidePreview(7L)).thenReturn(Optional.of(new SlidePreview(7L, 3L, 2, 2)));

        assertThat(service.getScript(7L).slides()).extracting("imageUrl").containsExactly(null, null);
    }

    @Test
    void 주소를_못_만들면_그_장만_그림_없이() {
        givenTwoSlides();
        when(documentService.findSlidePreview(7L)).thenReturn(Optional.of(new SlidePreview(7L, 3L, 1, 2)));
        when(objectStorage.createDownloadUrl("slides/7/3-v1/1.jpg"))
                .thenThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE));
        when(objectStorage.createDownloadUrl("slides/7/3-v1/2.jpg")).thenReturn("https://s3/2.jpg");

        assertThat(service.getScript(7L).slides()).extracting("imageUrl").containsExactly(null, "https://s3/2.jpg");
    }

    private void givenTwoSlides() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", ""), slide(2, "목차", "")));
    }

    @Test
    void 없는_제안의_화면을_달라고_하면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.getScript(7L)).isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
    }

    @Test
    void 줄이_없으면_읽은_장들로_만듦_글은_노트_없으면_빈_글() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L)).thenReturn(List.of());

        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));

        service.replaceSlides(7L, SOURCE, List.of(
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
        assertThat(saved.getValue()).allMatch(slide -> slide.isFrom(SOURCE));
    }

    @Test
    void 다른_자료로_만든_줄이_있으면_지우고_새로_만듦() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "옛 표지", "예전에 쓴 글")));
        DocumentRef reuploaded = new DocumentRef(SOURCE.documentId(), SOURCE.version() + 1);

        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(reuploaded));

        service.replaceSlides(7L, reuploaded, List.of(new SlideContent(1, "새 표지", null, null)));

        InOrder order = inOrder(scriptSlideRepository);
        order.verify(scriptSlideRepository).deleteAllByProposalId(7L);
        order.verify(scriptSlideRepository).flush();
        order.verify(scriptSlideRepository).saveAll(anyList());
    }

    @Test
    void 같은_자료로_이미_만들었으면_다시_만들지_않음() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "쓴 글")));

        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));

        service.replaceSlides(7L, SOURCE, List.of(new SlideContent(1, "표지", null, null)));

        verify(scriptSlideRepository, never()).deleteAllByProposalId(7L);
        verify(scriptSlideRepository, never()).saveAll(anyList());
    }

    @Test
    void 자료가_교체된_뒤_늦은_대본은_현재_대본을_수정하지_않음() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(documentService.findLatestRef(7L, DocumentType.SLIDES))
                .thenReturn(Optional.of(new DocumentRef(SOURCE.documentId(), SOURCE.version() + 1)));

        assertThatThrownBy(() -> service.importTexts(7L, SOURCE, "대본.txt", java.util.Map.of(1, "옛 대본")))
                .isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.SCRIPT_SOURCE_CHANGED);
        verify(scriptSlideRepository, never()).findAllByProposalIdOrderBySlideNoAsc(7L);
    }

    @Test
    void 같은_판본이라도_장_준비가_안_됐으면_대본_가져오기를_멈춤() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        DocumentRef current = new DocumentRef(SOURCE.documentId(), SOURCE.version() + 1);
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(current));
        ScriptSlide previous = slide(1, "표지", "기존 대본");
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(), List.of(previous));

        for (int check = 0; check < 2; check++) {
            assertThatThrownBy(() -> service.importTexts(7L, current, "대본.txt", java.util.Map.of(1, "새 대본")))
                    .isInstanceOf(BusinessException.class)
                    .extracting(e -> ((BusinessException) e).getErrorCode())
                    .isEqualTo(ErrorCode.SCRIPT_SLIDES_NOT_READY);
        }
        assertThat(previous.getText()).isEqualTo("기존 대본");
        verify(scriptSlideRepository, never()).deleteAllByProposalId(7L);
    }

    @Test
    void 자료를_지웠으면_줄만_지움() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "쓴 글")));

        service.replaceSlides(7L, null, List.of());

        verify(scriptSlideRepository).deleteAllByProposalId(7L);
        verify(scriptSlideRepository, never()).saveAll(anyList());
    }

    @Test
    void 지금_자료로_만든_줄인지_판단함() {
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "")));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(8L)).thenReturn(List.of());

        assertThat(service.isUpToDate(7L, SOURCE)).isTrue();
        assertThat(service.isUpToDate(7L, new DocumentRef(SOURCE.documentId(), 2))).isFalse(); // 다시 올림
        assertThat(service.isUpToDate(7L, new DocumentRef(99L, 1))).isFalse();                 // 지웠다 올림 (버전은 같아도 다른 문서)
        assertThat(service.isUpToDate(7L, null)).isFalse();                                    // 자료를 지움
        assertThat(service.isUpToDate(8L, SOURCE)).isFalse();                                  // 아직 안 만듦
        assertThat(service.isUpToDate(8L, null)).isTrue();                                     // 자료도 줄도 없음
    }

    @Test
    void 한_장의_글을_바꾸고_바뀐_화면을_돌려줌() {
        ScriptSlide second = slide(2, "목차", "예전 글");
        when(scriptSlideRepository.findByProposalIdAndSlideNo(7L, 2)).thenReturn(Optional.of(second));
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "안녕하십니까."), second));

        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        ScriptView view = service.updateSlide(7L, 2, new ScriptSlideUpdateRequest("새로 쓴 글"));

        assertThat(second.getText()).isEqualTo("새로 쓴 글");
        assertThat(view.slides()).extracting("slideNo", "text")
                .containsExactly(tuple(1, "안녕하십니까."), tuple(2, "새로 쓴 글"));
    }

    @Test
    void 없는_장을_고치려고_하면_SCRIPT_SLIDE_NOT_FOUND() {
        when(scriptSlideRepository.findByProposalIdAndSlideNo(7L, 99)).thenReturn(Optional.empty());

        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        assertThatThrownBy(() -> service.updateSlide(7L, 99, new ScriptSlideUpdateRequest("글")))
                .isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.SCRIPT_SLIDE_NOT_FOUND);
    }

    // ── 엔진에 넣을 스크립트 ──

    @Test
    void 엔진에_보낼_스크립트는_장마다_슬라이드_표시를_붙여_빈_줄로_이음() { // 엔진이 노트로 만드는 모양과 같게
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", " 안녕하십니까. \n"), slide(2, "목차", "")));

        assertThat(service.findForEngine(7L)).contains("[슬라이드 1]\n안녕하십니까.\n\n[슬라이드 2]\n");
    }

    @Test
    void 옛_자료로_만든_스크립트는_엔진에_보내지_않음() { // 자료를 바꾼 뒤 화면을 안 열었으면 장 번호가 어긋남
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(new DocumentRef(3L, 2)));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "안녕하십니까.")));

        assertThat(service.findForEngine(7L)).isEmpty();
    }

    @Test
    void 모든_장을_비웠으면_빈_글을_보내_엔진에_남은_예전_글을_지움() { // #190 인서 님 2
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", " "), slide(2, "목차", "")));

        assertThat(service.findForEngine(7L)).contains("");
    }

    @Test
    void 노트의_시간_표시는_엔진처럼_지우고_보냄() { // 안 지우면 엔진이 줄 앞 [30초]를 모르는 동작 태그로 읽음 (#190 인서 님 3)
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "[30초] 안녕하십니까. [약 1분 쉬고] [손 들기] 시작합니다.")));

        assertThat(service.findForEngine(7L)).contains("[슬라이드 1]\n안녕하십니까. [손 들기] 시작합니다.");
    }

    @Test
    void 발표_자료나_스크립트_줄이_없으면_엔진에_보내지_않음() {
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.empty());
        assertThat(service.findForEngine(7L)).isEmpty();

        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L)).thenReturn(List.of());
        assertThat(service.findForEngine(7L)).isEmpty();
    }

    // ── AI로 고치기 (저장 안 함) ──

    @Test
    void AI가_고친_글로_그_장의_예상_시간과_키워드_수를_다시_세고_저장하지_않음() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getPresentationMinutes()).thenReturn(10);
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(7L))
                .thenReturn(List.of(slide(1, "표지", "안녕하십니까."), slide(2, "목차", "")));
        when(keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(7L)).thenReturn(
                List.of(KeyMessage.added(proposal, 0, "무중단 전환", KeyMessageSource.USER, null, null)));

        var slide = service.previewRewritten(7L, 2, "무중단 전환으로 진행합니다");

        assertThat(slide).extracting("slideNo", "title", "text", "aiDraft", "estimatedSec", "recommendedSec", "keywordCount")
                .containsExactly(2, "목차", "무중단 전환으로 진행합니다", true, 3, 300, 1); // 공백 뺀 12자 ÷ 5 올림 = 3초
        verify(scriptSlideRepository, never()).saveAll(anyList());
    }

    @Test
    void AI로_고칠_장이_없으면_SCRIPT_SLIDE_NOT_FOUND() {
        when(scriptSlideRepository.findByProposalIdAndSlideNo(7L, 9)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.getSlideText(7L, 9)).isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.SCRIPT_SLIDE_NOT_FOUND);
    }

    private ScriptSlide slide(int slideNo, String title, String text) {
        return ScriptSlide.drafted(proposal, new SlideContent(slideNo, title, null, text), SOURCE);
    }
}
