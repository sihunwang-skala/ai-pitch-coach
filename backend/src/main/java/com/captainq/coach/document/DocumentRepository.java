package com.captainq.coach.document;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface DocumentRepository extends JpaRepository<Document, Long> {

    // 제안 하나의 문서 목록. 없으면 빈 리스트
    List<Document> findAllByProposalId(Long proposalId);

    // 그 제안에 같은 종류 문서가 이미 있는지 (다시 올릴 때 버전을 올리려고)
    Optional<Document> findByProposalIdAndType(Long proposalId, DocumentType type);

    /**
     * 다시 올리거나 지우려고 꺼낼 때: 그 줄을 잠그고 읽음 (트랜잭션이 끝날 때까지).
     * 장표 그림 수 저장(markPreviewReady)과 차례를 세움 — 그림 수가 먼저 저장됐으면 그 값을 읽어 옛 그림을 지우고,
     * 나중에 오면 버전이 바뀐 것을 보고 저장하지 않음. 잠그지 않으면 "읽은 뒤 저장된 그림"이 저장소에 남음 (#171 지원 님)
     */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select d from Document d where d.proposal.id = :proposalId and d.type = :type")
    Optional<Document> findByProposalIdAndTypeForUpdate(@Param("proposalId") Long proposalId,
                                                        @Param("type") DocumentType type);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select d from Document d where d.id = :id")
    Optional<Document> findByIdForUpdate(@Param("id") Long id);

    /**
     * 장표 그림 수를 저장 — 그 문서가 아직 그 버전일 때만, 그림 수 칸만 바꿈. 바뀐 줄 수(0 또는 1)를 돌려줌.
     * 엔티티를 읽어서 고치면 저장할 때 모든 칸을 다시 써서, 그 사이에 올라온 새 파일의 이름·위치·버전까지 옛 값으로 덮음
     * → 확인과 저장을 쿼리 하나로 (#171 지원 님). 영속성 컨텍스트에 남은 옛 값은 비움
     */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("update Document d set d.previewPages = :pages where d.id = :id and d.version = :version")
    int markPreviewReady(@Param("id") Long id, @Param("version") int version, @Param("pages") int pages);

    // 제안을 지울 때 그 제안의 문서 줄을 먼저 지움 (FK 때문에). 저장된 파일은 ProposalService가 커밋 뒤에 지움
    void deleteAllByProposalId(Long proposalId);
}
