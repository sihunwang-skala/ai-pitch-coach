package com.captainq.coach.keymessage;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * 꼭 전달할 메시지 (제안마다 최대 10개). 분석을 시작할 때 엔진 발표 건에 보내고(EngineProjectLinker),
 * 엔진은 발표에서 이 메시지를 말했는지 판정함 → 리포트 "빠뜨린 메시지" 카드.
 * QaQuestion처럼 한 줄씩 고치지 않고 목록 전체를 지우고 다시 만듦 (KeyMessageService.updateMessages) → 변경 메서드가 없음
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class KeyMessage extends BaseTimeEntity {

    // 엔진 한도와 같음: 엔진은 메시지를 10개까지, 한 개 300자까지만 받고 넘치면 말없이 자름 (server._apply_project)
    // → 우리가 더 받으면 사용자는 저장된 줄 아는데 엔진에서는 사라짐. 처음부터 같은 한도로 막음
    public static final int MAX_COUNT = 10;
    public static final int MAX_TEXT_LENGTH = 300;
    public static final int MAX_WHY_LENGTH = 500;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    private Proposal proposal;

    @Column(nullable = false, length = MAX_TEXT_LENGTH)
    private String text;

    // STRING: 숫자(0, 1)로 저장하면 나중에 enum 순서를 바꿀 때 값이 뒤바뀜
    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 10)
    private KeyMessageSource source;

    // 자동 추출일 때 엔진이 준 근거 문장 (어느 슬라이드·대본에서 뽑았는지). 직접 적었으면 null
    @Column(length = MAX_WHY_LENGTH)
    private String why;

    // 자동 추출일 때 근거가 있는 슬라이드 번호 (화면 "3장에서 뽑음"). 직접 적었거나 모르면 null. 엔진에는 안 보냄(엔진 칸에 없음)
    private Integer slide;

    // 화면 순서 (0부터) = 엔진에 보내는 순서 → 엔진이 M1, M2 …로 번호를 매김
    // 유니크 제약을 두지 않는 이유는 QaQuestion.orderNo와 같음 (통째로 바꿀 때 넣기가 지우기보다 먼저 실행됨)
    private int orderNo;

    private KeyMessage(Proposal proposal, int orderNo, String text, KeyMessageSource source, String why,
                       Integer slide) {
        this.proposal = proposal;
        this.orderNo = orderNo;
        this.text = text;
        this.source = source;
        this.why = why;
        this.slide = slide;
    }

    // 목록 저장으로 추가된 메시지 (QaQuestion.added와 같은 이름). 출처는 사용자가 고른 값이라 인자로 받음
    public static KeyMessage added(Proposal proposal, int orderNo, String text, KeyMessageSource source, String why,
                                   Integer slide) {
        return new KeyMessage(proposal, orderNo, text, source, why, slide);
    }
}
