package com.captainq.coach.document;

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
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

// 제안 하나에 문서 종류마다 한 줄만 둠. 같은 종류를 다시 올리면 줄을 새로 만들지 않고 버전만 올림
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
@Table(uniqueConstraints = @UniqueConstraint(columnNames = {"proposal_id", "type"}))
public class Document extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    private Proposal proposal;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private DocumentType type;

    @Column(nullable = false)
    private String fileName; // 사용자가 올린 원래 파일 이름 (화면에 보여 줌)

    @Column(nullable = false)
    private String storageKey; // 저장소 안에서의 위치 (예 proposals/1/SLIDES/v2.pdf). 절대 경로·URL이 아니라서 저장소를 옮겨도 그대로 씀. 응답에는 넣지 않음

    private int version; // 1부터 시작, 다시 올릴 때마다 1씩 증가

    private Integer pageCount; // 쪽·장 수. 추출 전이면 null

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private ExtractStatus extractStatus;

    // 발표 자료의 장표 그림 수 (SlidePreview). 아직 안 만들었거나 만들지 못했으면 null → 화면은 제목만 보여 줌
    private Integer previewPages;

    private Document(Proposal proposal, DocumentType type, String fileName, String storageKey) {
        this.proposal = proposal;
        this.type = type;
        this.fileName = fileName;
        this.storageKey = storageKey;
        this.version = 1;
        this.pageCount = null;
        this.extractStatus = ExtractStatus.PENDING;
    }

    // 처음 올린 문서: 버전 1, 추출 전 상태로 시작
    public static Document uploaded(Proposal proposal, DocumentType type, String fileName, String storageKey) {
        return new Document(proposal, type, fileName, storageKey);
    }

    // 같은 종류를 다시 올렸을 때: 파일 정보를 바꾸고 버전을 올림. 내용이 바뀌었으니 추출은 처음부터
    public void replaceFile(String fileName, String storageKey) {
        this.fileName = fileName;
        this.storageKey = storageKey;
        this.version += 1;
        this.pageCount = null;
        this.extractStatus = ExtractStatus.PENDING;
        this.previewPages = null; // 옛 파일의 그림은 새 파일 것이 아님
    }

    // 파일을 열어 쪽·장 수를 셌음. 셀 수 없는 파일(쪽 수 정보가 없는 docx)이면 pageCount는 null
    public void markExtracted(Integer pageCount) {
        this.pageCount = pageCount;
        this.extractStatus = ExtractStatus.DONE;
    }

    // 장표 그림을 다 만들어 저장소에 올렸음
    public void markPreviewReady(int previewPages) {
        this.previewPages = previewPages;
    }

    // 파일을 열지 못함 (이 기능 전에 올려서 업로드 때 걸러지지 않은 망가진 파일)
    public void markExtractFailed() {
        this.pageCount = null;
        this.extractStatus = ExtractStatus.FAILED;
    }
}
