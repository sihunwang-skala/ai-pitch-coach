package com.captainq.coach.document;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface DocumentRepository extends JpaRepository<Document, Long> {

    // 제안 하나의 문서 목록. 없으면 빈 리스트
    List<Document> findAllByProposalId(Long proposalId);

    // 그 제안에 같은 종류 문서가 이미 있는지 (다시 올릴 때 버전을 올리려고)
    Optional<Document> findByProposalIdAndType(Long proposalId, DocumentType type);

    // 제안을 지울 때 그 제안의 문서 줄을 먼저 지움 (FK 때문에). 저장된 파일은 ProposalService가 커밋 뒤에 지움
    void deleteAllByProposalId(Long proposalId);
}
