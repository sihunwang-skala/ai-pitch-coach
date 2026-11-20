package com.captainq.coach.attempt;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 분석 중인 회차를 서버가 주기적으로 확인한다.
 * 분석 중 화면을 닫아도 결과가 저장되고, 엔진이 계속 안 닿는 회차도 제한 시간이 지나면 실패로 끝나게.
 * 확인은 화면과 같은 refreshStatus — 둘이 동시에 와도 저장 단계에서 줄을 잠그고 상태를 다시 보므로 두 번 저장되지 않음.
 * 서버가 여러 대(파드 여러 개)여도 같은 이유로 안전함.
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class AnalysisStatusPoller {

    private final AttemptRepository attemptRepository;
    private final AttemptAnalysisService attemptAnalysisService;

    @Scheduled(initialDelayString = "${analysis.poll-interval-ms}", fixedDelayString = "${analysis.poll-interval-ms}")
    public void refreshAnalyzingAttempts() {
        List<Attempt> analyzingAttempts = attemptRepository.findAllByStatus(AttemptStatus.ANALYZING);
        for (Attempt attempt : analyzingAttempts) {
            try {
                // 제안은 LAZY지만 id는 프록시가 들고 있어서 트랜잭션 밖에서도 꺼낼 수 있음
                attemptAnalysisService.refreshStatus(attempt.getProposal().getId(), attempt.getId());
            } catch (RuntimeException e) {
                // 한 회차에서 실패해도 나머지 회차는 계속 확인 (다음 주기에 다시)
                log.warn("분석 상태 주기 확인 실패: attemptId={}", attempt.getId(), e);
            }
        }
    }
}
