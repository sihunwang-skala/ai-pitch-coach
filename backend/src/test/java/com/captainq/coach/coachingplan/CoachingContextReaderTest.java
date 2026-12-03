package com.captainq.coach.coachingplan;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.keymessage.KeyMessageSource;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.script.ScriptSlide;
import com.captainq.coach.script.ScriptSlideRepository;
import com.captainq.coach.script.SlideContent;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

// 메시지 하나의 지금 판본 재료 (C9: 메시지·대본·장표·근거 판본을 함께 식별하는 revision)
class CoachingContextReaderTest {

    private final ScriptSlideRepository scriptSlideRepository = mock(ScriptSlideRepository.class);
    private final KeyMessageRepository keyMessageRepository = mock(KeyMessageRepository.class);
    private final DocumentService documentService = mock(DocumentService.class);
    private final CoachingContextReader reader =
            new CoachingContextReader(scriptSlideRepository, keyMessageRepository, documentService);

    private final Proposal proposal = mock(Proposal.class);
    private ScriptSlide slide3;
    private ScriptSlide slide7;

    @BeforeEach
    void setUp() {
        slide3 = slide(3, "TCO 절감 표", "클라우드 전환으로 TCO 30% 절감을 목표로 합니다.");
        slide7 = slide(7, "전환 절차", "서비스 중단일 텐데요. 저희는 무중단 전환 절차를 적용해 업무가 멈추지 않습니다.");
        when(scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(5L)).thenReturn(List.of(slide3, slide7));
        when(keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(5L)).thenReturn(List.of(
                message("무중단 전환", null), message("보안 인증 확보", 9), message("24시간 관제", 4)));
        when(documentService.findLatestVersion(eq(5L), eq(DocumentType.SLIDES))).thenReturn(Optional.of(2));
        when(documentService.findLatestVersion(eq(5L), eq(DocumentType.RFP))).thenReturn(Optional.of(1));
        when(documentService.findLatestVersion(eq(5L), eq(DocumentType.PROPOSAL_DOC))).thenReturn(Optional.empty());
    }

    @Test
    void 대본에_메시지가_있는_첫_장과_그_장의_대본_장표_글() {
        CoachingContext context = reader.read(5L, "M4", "무중단 전환").orElseThrow();

        assertThat(context.messageText()).isEqualTo("무중단 전환");
        assertThat(context.slideNo()).isEqualTo(7);
        assertThat(context.scriptText()).startsWith("서비스 중단일 텐데요.");
        assertThat(context.sourceText()).isEqualTo("전환 절차 장표");
        assertThat(context.revision()).hasSize(64); // SHA-256 16진수
    }

    @Test
    void 대본에_없으면_자동_추출_때_받은_장_그_장이_스크립트에_없으면_null() { // 장 번호를 추측하지 않음 (C9)
        assertThat(reader.read(5L, "M2", "보안 인증 확보").orElseThrow().slideNo()).isNull(); // 9장은 스크립트에 없음

        when(keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(5L))
                .thenReturn(List.of(message("보안 인증 확보", 3)));
        CoachingContext context = reader.read(5L, "M2", "보안 인증 확보").orElseThrow();
        assertThat(context.slideNo()).isEqualTo(3);
        assertThat(context.scriptText()).contains("TCO 30%");
    }

    @Test
    void 장이_없으면_대본_장표_글도_null() {
        CoachingContext context = reader.read(5L, "M5", "24시간 관제").orElseThrow(); // 4장은 스크립트에 없음

        assertThat(context.slideNo()).isNull();
        assertThat(context.scriptText()).isNull();
        assertThat(context.sourceText()).isNull();
    }

    @Test
    void 지금_메시지_목록에_없는_글이면_비어_있음() { // 지운 메시지 → 조회 404, 회차 스냅샷에서 뺌
        assertThat(reader.read(5L, "M1", "지운 메시지")).isEmpty();
    }

    @Test
    void 판본은_같은_재료면_같고_대본_장표_메시지ID_자료_버전이_바뀌면_달라짐() {
        String before = reader.read(5L, "M4", "무중단 전환").orElseThrow().revision();
        assertThat(reader.read(5L, "M4", "무중단 전환").orElseThrow().revision()).isEqualTo(before);

        assertThat(reader.read(5L, "M9", "무중단 전환").orElseThrow().revision()).isNotEqualTo(before);

        slide7.edit("저희는 무중단 전환 절차를 적용합니다.");
        String afterScript = reader.read(5L, "M4", "무중단 전환").orElseThrow().revision();
        assertThat(afterScript).isNotEqualTo(before);

        when(documentService.findLatestVersion(eq(5L), eq(DocumentType.RFP))).thenReturn(Optional.of(2));
        assertThat(reader.read(5L, "M4", "무중단 전환").orElseThrow().revision()).isNotEqualTo(afterScript);
    }

    @Test
    void 다른_장의_대본이_바뀌어도_판본은_그대로() { // 그 메시지가 있는 장만 봄
        String before = reader.read(5L, "M4", "무중단 전환").orElseThrow().revision();

        slide3.edit("완전히 새로 쓴 3장");

        assertThat(reader.read(5L, "M4", "무중단 전환").orElseThrow().revision()).isEqualTo(before);
    }

    @Test
    void 띄어쓰기만_다른_대본도_같은_장으로_찾음() { // ScriptAssembler 키워드 찾기와 같은 규칙
        when(keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(anyLong()))
                .thenReturn(List.of(message("무중단전환 절차", null)));

        assertThat(reader.read(5L, "M4", "무중단전환 절차").orElseThrow().slideNo()).isEqualTo(7);
    }

    private ScriptSlide slide(int slideNo, String title, String text) {
        return ScriptSlide.drafted(proposal, new SlideContent(slideNo, title, title + " 장표", text), new DocumentRef(3L, 2));
    }

    private KeyMessage message(String text, Integer slide) {
        return KeyMessage.added(proposal, 0, text, KeyMessageSource.USER, null, slide);
    }
}
