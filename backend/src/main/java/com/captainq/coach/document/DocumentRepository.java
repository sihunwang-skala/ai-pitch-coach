package com.captainq.coach.document;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface DocumentRepository extends JpaRepository<Document, Long> {

    // 제안 하나의 문서 목록. 없으면 빈 리스트
    List<Document> findAllByProposalId(Long proposalId);

    // 그 제안에 같은 종류 문서가 이미 있는지 (다시 올릴 때 버전을 올리려고)
    Optional<Document> findByProposalIdAndType(Long proposalId, DocumentType type);
}
