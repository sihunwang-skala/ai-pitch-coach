package com.captainq.coach.script;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageSource;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.script.dto.ScriptView;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.Mockito.mock;

// 스크립트 화면 값 계산
class ScriptAssemblerTest {

    private final ScriptAssembler assembler = new ScriptAssembler();
    private final Proposal proposal = mock(Proposal.class);

    @Test
    void 예상_시간은_공백을_뺀_글자_수를_5로_나눠_올림() {
        assertThat(assembler.estimateSec("")).isZero();
        assertThat(assembler.estimateSec("가나다라마")).isEqualTo(1);       // 5자 → 1초
        assertThat(assembler.estimateSec("가나다라마바")).isEqualTo(2);     // 6자 → 올림 2초
        assertThat(assembler.estimateSec("가 나\n다 라 마")).isEqualTo(1);  // 공백·줄바꿈은 안 셈
    }

    @Test
    void 권장_시간은_제한_시간을_장_수로_나눔_없으면_null() {
        assertThat(assembler.recommendSec(900, 18)).isEqualTo(50);
        assertThat(assembler.recommendSec(100, 3)).isEqualTo(33); // 내림
        assertThat(assembler.recommendSec(null, 18)).isNull();    // 발표 시간을 안 정함
        assertThat(assembler.recommendSec(900, 0)).isNull();      // 장이 없음 (0으로 나누지 않게)
    }

    @Test
    void 키워드가_들어_있는_장_번호를_순서대로_찾음() {
        List<ScriptSlide> slides = List.of(
                slide(1, "저희는 TCO 30% 절감을 목표로 합니다."),
                slide(2, "전담 PM이 책임집니다."),
                slide(3, "5년 기준 TCO 30% 절감을 기대합니다."));

        assertThat(assembler.findSlideNos(slides, "TCO 30% 절감")).containsExactly(1, 3);
        assertThat(assembler.findSlideNos(slides, "보안 인증")).isEmpty();
    }

    @Test
    void 한_장에_들어_있는_키워드_수를_셈() {
        List<KeyMessage> keyMessages = List.of(message("3단계 구축"), message("무중단 전환"), message("보안 인증"));

        assertThat(assembler.countKeywords(slide(7, "3단계 구축으로 진행하고 무중단 전환을 적용합니다."), keyMessages))
                .isEqualTo(2);
        assertThat(assembler.countKeywords(slide(8, ""), keyMessages)).isZero();
    }

    @Test
    void 키워드는_공백과_줄바꿈을_빼고_비교함() {
        List<ScriptSlide> slides = List.of(slide(1, "5년 기준 TCO30%절감을\n기대합니다."), slide(2, "전담 PM"));

        assertThat(assembler.findSlideNos(slides, " TCO 30% 절감 ")).containsExactly(1); // 띄어쓰기가 달라도 찾음
        assertThat(assembler.findSlideNos(slides, "   ")).isEmpty();                    // 빈 키워드는 어디에도 없는 것
        assertThat(assembler.countKeywords(slides.get(0), List.of(message("TCO 30% 절감"), message("전담PM"))))
                .isEqualTo(1);
    }

    @Test
    void 화면_전체를_조립함() {
        List<ScriptSlide> slides = List.of(slide(1, "가나다라마바"), slide(2, "전담 PM이 책임집니다."));

        ScriptView view = assembler.assemble(slides, List.of(message("전담 PM"), message("보안 인증")), 15,
                slide -> slide.getSlideNo() == 1 ? "https://img/1.jpg" : null, "3-v2", null);
        assertThat(view.slidesKey()).isEqualTo("3-v2");
        assertThat(view.slides()).extracting("imageUrl").containsExactly("https://img/1.jpg", null); // 그림이 없는 장은 null

        assertThat(view.limitSec()).isEqualTo(900);
        assertThat(view.estimatedTotalSec()).isEqualTo(2 + 3); // 6자 → 2초, 11자 → 3초
        assertThat(view.slides())
                .extracting("slideNo", "estimatedSec", "recommendedSec", "keywordCount")
                .containsExactly(tuple(1, 2, 450, 0), tuple(2, 3, 450, 1));
        assertThat(view.keywords())
                .extracting("text", "slideNos")
                .containsExactly(tuple("전담 PM", List.of(2)), tuple("보안 인증", List.of()));
    }

    @Test
    void 사전_코칭_장은_글이_있는_첫_장이고_없으면_엔진이_정한_장() { // 엔진이 뽑은 메시지는 대본에 그대로 없을 때가 많음 (W9)
        List<ScriptSlide> slides = List.of(slide(1, "가나다"), slide(2, "전담 PM이 책임집니다."), slide(4, "전담 PM 배치"));

        ScriptView view = assembler.assemble(slides, List.of(message("전담 PM", 1), message("보안 인증 확보", 4),
                message("없는 장", 9), message("장 모름", null)), null, slide -> null, null, null);

        assertThat(view.keywords())
                .extracting("text", "slideNos", "coachingSlideNo")
                .containsExactly(tuple("전담 PM", List.of(2, 4), 2),  // 글이 있는 첫 장이 엔진이 정한 장보다 먼저
                        tuple("보안 인증 확보", List.of(), 4),       // 키워드 확인은 그대로 "어느 장에도 없어요"
                        tuple("없는 장", List.of(), null),          // 지금 대본에 없는 장 번호는 추측하지 않음
                        tuple("장 모름", List.of(), null));
    }

    private ScriptSlide slide(int slideNo, String text) {
        return ScriptSlide.drafted(proposal, new SlideContent(slideNo, "제목", null, text), new DocumentRef(1L, 1));
    }

    private KeyMessage message(String text) {
        return message(text, null);
    }

    private KeyMessage message(String text, Integer slide) {
        return KeyMessage.added(proposal, 0, text, KeyMessageSource.USER, null, slide);
    }
}
