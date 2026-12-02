package com.captainq.coach.script;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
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
 * 발표 스크립트 한 장 (제안의 발표 자료 한 장마다 한 줄).
 * 처음 스크립트 화면을 열 때 올려 둔 발표 자료를 읽어 장 수만큼 만들고(ScriptLoader), 그 뒤로는 글만 고침.
 * 발표 자료를 다시 올리거나 지우면 그 자료로 만든 줄은 모두 지우고 새 자료로 다시 만듦 (어느 자료로 만들었는지를 줄마다 적어 둠).
 * 처음 글은 pptx 발표자 노트. 노트가 없거나 PDF면 빈 글 — AI 초안은 엔진 API가 생기면 넣음 (지금 aiDraft는 항상 false)
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ScriptSlide extends BaseTimeEntity {

    public static final int MAX_TEXT_LENGTH = 5000;  // 한 장의 스크립트 최대 글자 수 (요청 DTO 검사와 같이 씀)
    public static final int MAX_TITLE_LENGTH = 300;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    private Proposal proposal;

    // 장 번호 (1부터). 유니크 제약을 두지 않는 이유는 KeyMessage.orderNo와 같음
    private int slideNo;

    // 장 제목. 읽지 못했으면 null
    @Column(length = MAX_TITLE_LENGTH)
    private String title;

    // 장표에 적힌 글 (초안의 근거). 길이를 알 수 없어서 text 칸
    @Column(columnDefinition = "text")
    private String sourceText;

    // 이 장에서 말할 내용. 아직 안 썼으면 빈 글 (null 아님)
    @Column(nullable = false, columnDefinition = "text")
    private String text;

    // AI가 쓴 초안 그대로면 true, 사용자가 고쳤으면 false
    private boolean aiDraft;

    // 이 줄을 만든 발표 자료 (문서 줄 번호 + 버전). 지금 올려 둔 자료와 다르면 옛 자료의 스크립트.
    // 이 칸이 생기기 전에 만든 줄은 null → 옛 것으로 보고 다시 만듦
    private Long sourceDocumentId;
    private Integer sourceVersion;

    private ScriptSlide(Proposal proposal, int slideNo, String title, String sourceText, String text,
                        DocumentRef source) {
        this.proposal = proposal;
        this.slideNo = slideNo;
        this.title = title;
        this.sourceText = sourceText;
        this.text = text;
        this.aiDraft = false;
        this.sourceDocumentId = source.documentId();
        this.sourceVersion = source.version();
    }

    // 발표 자료에서 읽은 한 장으로 처음 만든 줄. 글은 발표자 노트, 없으면 빈 글
    public static ScriptSlide drafted(Proposal proposal, SlideContent content, DocumentRef source) {
        String title = content.title() == null || content.title().length() <= MAX_TITLE_LENGTH
                ? content.title()
                : content.title().substring(0, MAX_TITLE_LENGTH);
        String text = content.notes() == null ? "" : content.notes();
        return new ScriptSlide(proposal, content.slideNo(), title, content.sourceText(), text, source);
    }

    // 그 자료(문서 줄 번호 + 버전)로 만든 줄인지
    public boolean isFrom(DocumentRef source) {
        return source.documentId().equals(sourceDocumentId) && Integer.valueOf(source.version()).equals(sourceVersion);
    }

    // 사용자가 글을 고침
    public void edit(String text) {
        this.text = text;
        this.aiDraft = false;
    }
}
