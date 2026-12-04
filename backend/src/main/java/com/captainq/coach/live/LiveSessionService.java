package com.captainq.coach.live;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

/**
 * 실시간 받아쓰기 세션의 저장 단계 (짧은 트랜잭션만). 엔진·Q&A 호출은 LiveQaRelay가 트랜잭션 밖에서 (컨벤션 6절)
 */
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class LiveSessionService {

    private final LiveSessionRepository liveSessionRepository;
    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final LiveSessionLimits limits;

    public void checkProposal(Long proposalId) {
        if (!proposalRepository.existsById(proposalId)) throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
    }

    public long accountId(Long proposalId) {
        return proposalRepository.findById(proposalId).map(Proposal::getOwnerId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }

    public record Reservation(String liveId, boolean ready) {}

    @Transactional
    public Reservation reserve(Long proposalId, java.util.UUID requestId) {
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        Long owner = proposal.getOwnerId();
        if (owner != null) liveSessionRepository.lockOwner(owner);
        String liveId = java.util.UUID.nameUUIDFromBytes((proposalId + ":" + requestId)
                .getBytes(java.nio.charset.StandardCharsets.UTF_8)).toString();
        var previous = liveSessionRepository.findByEngineLiveId(liveId);
        if (previous.isPresent()) {
            var session = previous.get();
            if (session.isEnded() || session.getExternalAiConsentedAt().isBefore(LocalDateTime.now().minusHours(1))) {
                throw new BusinessException(ErrorCode.LIVE_SESSION_ENDED);
            }
            return new Reservation(liveId, session.isEngineReady());
        }
        var now = LocalDateTime.now();
        if (owner != null && (liveSessionRepository.countByProposalOwnerIdAndEndedAtIsNullAndExternalAiConsentedAtAfter(owner, now.minusHours(1)) >= limits.openPerHour()
                || liveSessionRepository.countByProposalOwnerIdAndExternalAiConsentedAtAfter(owner, now.minusHours(6)) >= limits.startsPerSixHours())) {
            throw new BusinessException(ErrorCode.LIVE_SESSION_LIMIT);
        }
        liveSessionRepository.save(LiveSession.opened(proposal, liveId));
        return new Reservation(liveId, false);
    }

    @Transactional
    public boolean confirmEngine(Long proposalId, String liveId) {
        LiveSession session = getSession(proposalId, liveId, true);
        if (session.isEngineReady()) return false;
        session.markEngineReady();
        return true;
    }

    // 엔진을 부르기 전에: 이 제안의 세션이고 아직 안 끝났는지. 지금 Q&A로 어디까지 넘겼는지 돌려줌
    public LiveState checkOpen(Long proposalId, String liveId) {
        LiveSession session = getSession(proposalId, liveId, false);
        if (session.isEnded() || session.getExternalAiConsentedAt().isBefore(LocalDateTime.now().minusHours(1))) {
            throw new BusinessException(ErrorCode.LIVE_SESSION_ENDED);
        }
        return new LiveState(session.isQaStarted(), session.getNextSince());
    }

    // Q&A로 어디까지 넘겼는지 (끝난 세션도 — 뒤에서 늦게 도는 조각 보내기가 읽음)
    public LiveState currentState(Long proposalId, String liveId) {
        LiveSession session = getSession(proposalId, liveId, false);
        return new LiveState(session.isQaStarted(), session.getNextSince());
    }

    @Transactional
    public void reserveChunk(Long proposalId, String liveId, double offset, double end, int bytes) {
        LiveSession session = getSession(proposalId, liveId, true);
        LocalDateTime now = LocalDateTime.now();
        if (session.isEnded() || session.getExternalAiConsentedAt().isBefore(now.minusHours(1))) {
            throw new BusinessException(ErrorCode.LIVE_SESSION_ENDED);
        }
        if (!session.admitChunk(offset, end, bytes, now)) throw new BusinessException(ErrorCode.LIVE_SESSION_LIMIT);
    }

    // 받아 적은 조각 하나: 수·녹화 길이를 남김. 줄을 잠그고 함 (조각 요청이 겹쳐도 수가 맞게)
    @Transactional
    public void recordChunk(Long proposalId, String liveId, double chunkEnd) {
        LiveSession session = getSession(proposalId, liveId, true);
        session.finishChunk(chunkEnd);
        session.recordChunk(chunkEnd);
    }

    @Transactional
    public void markQaStarted(Long proposalId, String liveId) {
        getSession(proposalId, liveId, true).markQaStarted();
    }

    // 조각 글을 Q&A로 넘김: 넘긴 위치를 앞으로
    @Transactional
    public void markSent(Long proposalId, String liveId, double sentUntil) {
        getSession(proposalId, liveId, true).markSent(sentUntil);
    }

    @Transactional
    public void recordFailure(Long proposalId, String liveId, double end) {
        LiveSession session = getSession(proposalId, liveId, true);
        session.finishChunk(end);
        session.recordFailure();
    }

    /**
     * 녹화 끝: 끝난 것으로 표시하고 숫자를 돌려줌. 이미 끝낸 세션이면 alreadyEnded (두 번 누름 → 최종 전사를 두 번 안 넘김).
     * 최종 전사는 엔진에서 먼저 꺼내 온 뒤 이걸 부름 → 꺼내기가 실패하면 끝내지 않아서 다시 누를 수 있음
     */
    @Transactional
    public LiveEnd end(Long proposalId, String liveId) {
        LiveSession session = getSession(proposalId, liveId, true);
        boolean alreadyEnded = session.isEnded();
        if (!alreadyEnded) {
            session.end(LocalDateTime.now());
        }
        return new LiveEnd(alreadyEnded, session.getChunkCount(), session.getFailedCount(), session.getLastChunkEnd());
    }

    /**
     * 분석 시작 때 timeline의 live_id로 회차를 이어 둠. 이은 세션이면 true.
     * 이 제안의 세션이 아니거나(화면이 잘못 넣은·남의 번호) 이미 다른 회차에 이어진 세션이면 잇지 않고 false →
     * 부르는 쪽이 그 번호를 엔진에 보내지 않음 (엔진이 그 세션의 받아쓰기를 이 회차 리포트에 섞지 않게)
     */
    @Transactional
    public boolean linkAttempt(Long proposalId, String liveId, Long attemptId) {
        return liveSessionRepository.findByEngineLiveIdForUpdate(liveId)
                .filter(session -> session.getExternalAiConsentedAt() != null)
                .filter(session -> session.getProposal().getId().equals(proposalId))
                .filter(session -> session.getAttemptId() == null || session.getAttemptId().equals(attemptId))
                .map(session -> {
                    session.linkAttempt(attemptId);
                    return true;
                })
                .orElse(false);
    }

    // 분석이 끝난 회차의 받아쓰기 세션 번호 (Q&A가 같은 발표로 묶는 번호). 실시간 받아쓰기 없이 올린 영상이면 빈 값
    public Optional<String> findLiveIdForAttempt(Long attemptId) {
        return liveSessionRepository.findFirstByAttemptIdOrderByIdDesc(attemptId).map(LiveSession::getEngineLiveId);
    }

    // 그 회차의 Q&A 발표 번호(talk_id): 녹화 회차면 실시간 받아쓰기 세션 번호, 영상을 올린 회차면 "attempt-{회차 id}"
    // 회차 비교도 이 번호로 그 회차에 묶인 질의응답 리포트를 찾음 (CompareService)
    public String talkIdFor(Long attemptId) {
        return findLiveIdForAttempt(attemptId).orElse("attempt-" + attemptId);
    }

    // 새 리허설이 끝난 뒤에도 기존 접속권으로 끝낸 연습은 원래 제안 안에서 조회할 수 있다.
    public boolean ownsDoneTalk(Long proposalId, String talkId) {
        Long attemptId = liveSessionRepository.findByEngineLiveId(talkId)
                .filter(session -> proposalId.equals(session.getProposal().getId()))
                .map(LiveSession::getAttemptId).orElse(null);
        if (attemptId == null && talkId.startsWith("attempt-")) {
            try {
                attemptId = Long.parseLong(talkId.substring("attempt-".length()));
            } catch (NumberFormatException e) {
                return false;
            }
            if (!talkId.equals("attempt-" + attemptId) || findLiveIdForAttempt(attemptId).isPresent()) {
                return false;
            }
        }
        // 분석 중인 회차도 받음 — 리포트를 만드는 동안 한 질의응답 연습의 리포트를 바로 열 수 있게 (#323 승민 님)
        return attemptId != null && attemptRepository.existsByIdAndProposalIdAndStatusIn(attemptId, proposalId,
                List.of(AttemptStatus.DONE, AttemptStatus.ANALYZING));
    }

    /**
     * 질의응답 음성의 발표: 마지막으로 분석이 끝난 회차와 그 리포트. talk_id는 녹화 회차면 실시간 받아쓰기 세션 번호,
     * 영상을 올린 회차면 "attempt-{회차 id}" (Q&A talk_id 규칙: 영문·숫자·-·_ 64자 이내). 끝난 회차가 없으면 빈 값
     */
    public Optional<QaTalkSource> findLatestDoneTalk(Long proposalId) {
        List<Attempt> attempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId);
        for (int i = attempts.size() - 1; i >= 0; i--) {
            Attempt attempt = attempts.get(i);
            if (attempt.getStatus() == AttemptStatus.DONE && attempt.getReportJson() != null) {
                return Optional.of(new QaTalkSource(attempt.getId(), talkIdFor(attempt.getId()), attempt.getReportJson()));
            }
        }
        return Optional.empty();
    }

    /**
     * 분석 중인 가장 최근 회차 (질의응답을 리포트보다 먼저 시작할 때, 12/3). 없으면 빈 Optional.
     * 실시간 발표였으면 talkId가 그 받아쓰기 세션(녹화하면서 Q&A가 이미 발표를 받음), 영상을 올렸으면 "attempt-{회차 id}"
     */
    public Optional<QaTalkSource> findLatestAnalyzingTalk(Long proposalId) {
        List<Attempt> attempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId);
        for (int i = attempts.size() - 1; i >= 0; i--) {
            Attempt attempt = attempts.get(i);
            if (attempt.getStatus() == AttemptStatus.ANALYZING) {
                return Optional.of(new QaTalkSource(attempt.getId(), talkIdFor(attempt.getId()), null));
            }
        }
        return Optional.empty();
    }

    /**
     * 질의응답이 지금 쓰는 발표: 분석이 끝난 마지막 회차, 없으면 분석 중인 마지막 회차 (QaTicketService와 같은 순서).
     * 질의응답 리포트·다음 연습에 넣기가 이걸로 봄 — 분석 중에 한 연습도 바로 리포트가 보이게 (#323 승민 님)
     */
    public Optional<QaTalkSource> findCurrentTalk(Long proposalId) {
        Optional<QaTalkSource> done = findLatestDoneTalk(proposalId);
        return done.isPresent() ? done : findLatestAnalyzingTalk(proposalId);
    }

    private LiveSession getSession(Long proposalId, String liveId, boolean forUpdate) {
        Optional<LiveSession> found = forUpdate
                ? liveSessionRepository.findByEngineLiveIdForUpdate(liveId)
                : liveSessionRepository.findByEngineLiveId(liveId);
        return found.filter(session -> session.getExternalAiConsentedAt() != null)
                .filter(session -> session.getProposal().getId().equals(proposalId)) // 다른 제안의 세션은 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.LIVE_SESSION_NOT_FOUND));
    }

    // qaStarted: Q&A에 시작을 알렸나, nextSince: Q&A로 넘긴 글의 끝(초)
    public record LiveState(boolean qaStarted, double nextSince) {
    }

    // 질의응답 음성의 발표: 회차·Q&A talk_id·리포트 원본(리포트 전사·질문 재료로 발표를 다시 만들 때)
    public record QaTalkSource(Long attemptId, String talkId, String reportJson) {
    }

    // recordedSec: 마지막 조각이 끝난 시각 = 녹화 길이 어림 (엔진 received_until과 비교하면 끝부분이 빠졌는지 앎)
    public record LiveEnd(boolean alreadyEnded, int chunkCount, int failedCount, Double recordedSec) {
    }
}
