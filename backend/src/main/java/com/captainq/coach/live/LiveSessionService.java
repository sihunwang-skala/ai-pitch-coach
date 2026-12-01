package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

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
    private final JsonMapper jsonMapper;

    // 엔진 세션을 열기 전에: 없는 제안이면 404 (엔진에 주인 없는 세션을 만들지 않게)
    public void checkProposal(Long proposalId) {
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
    }

    @Transactional
    public void open(Long proposalId, String engineLiveId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        liveSessionRepository.save(LiveSession.opened(proposal, engineLiveId));
    }

    // 조각을 엔진에 보내기 전에: 이 제안의 세션이고 아직 안 끝났는지
    public void checkOpen(Long proposalId, String liveId) {
        LiveSession session = getSession(proposalId, liveId, false);
        if (session.isEnded()) {
            throw new BusinessException(ErrorCode.LIVE_SESSION_ENDED);
        }
    }

    /**
     * 받아 적은 조각을 이어 붙이고, 이번에 확정된 글을 돌려줌 (없으면 빈 글).
     * 줄을 잠그고 함: 조각 요청이 겹쳐도 앞 조각의 대기 단어를 하나씩 이어 쓰게
     */
    @Transactional
    public String saveChunk(Long proposalId, String liveId, List<LiveWord> words, double start, double end) {
        LiveSession session = getSession(proposalId, liveId, true);
        if (session.isEnded()) { // 녹화 끝 처리 뒤에 늦게 온 조각: 최종 전사는 이미 넘겼음
            throw new BusinessException(ErrorCode.LIVE_SESSION_ENDED);
        }
        LiveTranscript.Spliced spliced = LiveTranscript.splice(readWords(session.getPendingWords()),
                session.getLastChunkEnd(), words, start);
        String confirmed = LiveTranscript.text(spliced.confirmed());
        session.recordChunk(confirmed, jsonMapper.writeValueAsString(spliced.pending()), end);
        return confirmed;
    }

    @Transactional
    public void recordFailure(Long proposalId, String liveId) {
        getSession(proposalId, liveId, true).recordFailure();
    }

    // 녹화 끝: 대기 단어까지 확정한 전체 글과 숫자. 두 번 불러도 두 번째는 빈 글 (이미 넘김)
    @Transactional
    public LiveEnd end(Long proposalId, String liveId) {
        LiveSession session = getSession(proposalId, liveId, true);
        if (session.isEnded()) {
            return new LiveEnd(null, session.getChunkCount(), session.getFailedCount(), session.getLastChunkEnd());
        }
        String lastConfirmed = LiveTranscript.text(readWords(session.getPendingWords()));
        String transcript = session.end(lastConfirmed, LocalDateTime.now());
        return new LiveEnd(transcript, session.getChunkCount(), session.getFailedCount(), session.getLastChunkEnd());
    }

    // 분석 시작 때 timeline의 live_id로 회차를 이어 둠. 다른 제안의 세션이면 무시 (화면이 잘못 넣은 번호)
    @Transactional
    public void linkAttempt(Long proposalId, String liveId, Long attemptId) {
        liveSessionRepository.findByEngineLiveIdForUpdate(liveId)
                .filter(session -> session.getProposal().getId().equals(proposalId))
                .ifPresent(session -> session.linkAttempt(attemptId));
    }

    // 분석이 끝난 회차의 받아쓰기 세션 번호 (Q&A가 같은 발표로 묶는 번호). 실시간 받아쓰기 없이 올린 영상이면 빈 값
    public Optional<String> findLiveIdForAttempt(Long attemptId) {
        return liveSessionRepository.findFirstByAttemptIdOrderByIdDesc(attemptId).map(LiveSession::getEngineLiveId);
    }

    private LiveSession getSession(Long proposalId, String liveId, boolean forUpdate) {
        Optional<LiveSession> found = forUpdate
                ? liveSessionRepository.findByEngineLiveIdForUpdate(liveId)
                : liveSessionRepository.findByEngineLiveId(liveId);
        return found.filter(session -> session.getProposal().getId().equals(proposalId)) // 다른 제안의 세션은 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.LIVE_SESSION_NOT_FOUND));
    }

    private List<LiveWord> readWords(String json) {
        if (json == null || json.isBlank()) {
            return List.of();
        }
        return List.of(jsonMapper.readValue(json, LiveWord[].class));
    }

    // transcript: 최종 전사 (이미 넘긴 세션이면 null)
    public record LiveEnd(String transcript, int chunkCount, int failedCount, Double recordedSec) {
    }
}
