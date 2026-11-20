package com.captainq.coach.attempt;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

// 회차 저장소 — 조회 메서드(직전 회차 찾기)는 인서님 담당
public interface AttemptRepository extends JpaRepository<Attempt, Long> {

    // 제안 하나의 회차 전체, 회차 번호 오름차순. 회차 비교와 직전 회차 찾기가 같이 씀.
    // 한 제안의 회차는 많아도 수십 개라 한 번에 읽고 메모리에서 거르는 쪽이 쿼리를 늘리지 않음
    List<Attempt> findAllByProposalIdOrderByAttemptNoAsc(Long proposalId);

    // 이미 가져온 엔진 리포트인지 (같은 리포트를 두 번 가져오지 않게)
    boolean existsByEngineReportId(String engineReportId);

    // 제안의 마지막 회차 — 다음 회차 번호 = 이 번호 + 1
    Optional<Attempt> findTopByProposalIdOrderByAttemptNoDesc(Long proposalId);

    // 제안을 지울 때 그 제안의 회차 줄을 지움 (FK 때문에 제안보다 먼저, 영상 줄보다는 나중에). 영상 파일은 ProposalService가 커밋 뒤에 지움
    void deleteAllByProposalId(Long proposalId);

    // 어느 회차로든 이미 가져온 엔진 리포트 id 전체 — 가져오기 후보 목록에서 빼려고 (리포트당 한 번만 가져올 수 있음)
    @Query("select a.engineReportId from Attempt a where a.engineReportId is not null")
    List<String> findAllEngineReportIds();

    // 분석 중인 회차 전체 — 화면이 닫혀도 서버가 주기적으로 엔진 진행을 확인하려고 (AnalysisStatusPoller)
    List<Attempt> findAllByStatus(AttemptStatus status);

    // 줄을 잠그고 읽음 (select ... for update) — 화면 확인과 서버 주기 확인이 동시에 저장하려 해도 한쪽씩 차례로
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select a from Attempt a where a.id = :id")
    Optional<Attempt> findByIdForUpdate(@Param("id") Long id);
}
