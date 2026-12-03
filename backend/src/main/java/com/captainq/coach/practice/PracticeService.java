package com.captainq.coach.practice;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EnginePracticeOutcome;
import com.captainq.coach.engine.dto.EnginePracticeRequest;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.practice.dto.PracticeAudioResponse;
import com.captainq.coach.practice.dto.PracticeCreateRequest;
import com.captainq.coach.practice.dto.PracticeCreateResponse;
import com.captainq.coach.practice.dto.PracticeUploadUrlResponse;
import com.captainq.coach.practice.dto.PracticeView;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;

/**
 * 부분 연습 (이 문장 다시 말하기, 작업 문서 W3 C6). 회차 분석과 같은 구조 — 엔진·저장소 호출은 트랜잭션 밖,
 * DB 단계만 PracticeStore의 짧은 트랜잭션에서. 그래서 이 클래스에는 일부러 @Transactional을 붙이지 않음.
 * 회차 본체(리포트·점수)는 부분 연습 오류와 상관없이 그대로
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class PracticeService {

    static final Duration ENGINE_AUDIO_URL_TTL = Duration.ofSeconds(300); // 새 분석마다 서명 GET 300초 (C6)

    private final PracticeStore practiceStore;
    private final EngineClient engineClient;
    private final ObjectStorage objectStorage;

    public PracticeCreateResponse create(Long proposalId, Long attemptId, PracticeCreateRequest request) {
        return practiceStore.create(proposalId, attemptId, request);
    }

    public PracticeUploadUrlResponse reissueUploadUrl(Long proposalId, Long attemptId, Long practiceId) {
        return practiceStore.reissueUploadUrl(proposalId, attemptId, practiceId);
    }

    public List<PracticeView> list(Long proposalId, Long attemptId, String messageId) {
        return practiceStore.list(proposalId, attemptId, messageId, LocalDateTime.now());
    }

    public PracticeAudioResponse audio(Long proposalId, Long attemptId, Long practiceId) {
        return new PracticeAudioResponse(
                objectStorage.createDownloadUrl(practiceStore.audioKey(proposalId, attemptId, practiceId)));
    }

    /**
     * 녹음 고정 → 접수. 처음 접수면 올린 녹음을 새 키로 복사해 두고(저장소 호출이라 트랜잭션 밖) 접수 때 그 키를 고정함.
     * 처음 준 PUT 주소가 아직 유효해 원본이 덮어써져도, 엔진이 받은 녹음과 다시 듣는 녹음이 같게 (#350 지원 님).
     * 복사본을 쓰지 않았으면(접수가 안 됨·다른 요청이 먼저 고정함) 지움. 못 지워도 제안 삭제 때 폴더째 지워짐
     */
    PracticeClaim freezeAndClaim(Long proposalId, Long attemptId, Long practiceId) {
        FrozenAudio frozen = practiceStore.freezeSource(proposalId, attemptId, practiceId, LocalDateTime.now())
                .map(this::copyForAnalysis)
                .orElse(null);
        PracticeClaim claim;
        try {
            claim = practiceStore.claim(proposalId, attemptId, practiceId, frozen, LocalDateTime.now());
        } catch (RuntimeException e) {
            discard(frozen);
            throw e;
        }
        if (frozen != null && !frozen.key().equals(claim.audioKey())) {
            discard(frozen);
        }
        return claim;
    }

    private FrozenAudio copyForAnalysis(String audioKey) {
        String key = Practice.analyzedKeyCandidate(audioKey);
        if (!objectStorage.copy(audioKey, key)) {
            throw new BusinessException(ErrorCode.PRACTICE_AUDIO_NOT_UPLOADED);
        }
        try {
            return new FrozenAudio(key, objectStorage.findSize(key).orElse(-1L));
        } catch (RuntimeException e) { // 복사본은 생겼는데 크기를 못 잼 → 다시 할 때마다 쌓이지 않게 지우고 원래 오류 (#350 지원 님 재리뷰)
            objectStorage.delete(key);
            throw e;
        }
    }

    private void discard(FrozenAudio frozen) {
        if (frozen != null) {
            objectStorage.delete(frozen.key());
        }
    }

    /**
     * 분석: 접수(임대·토큰) → 엔진 (트랜잭션 밖) → 토큰이 맞을 때만 저장. 돌려준 view가 ANALYZING이면 202.
     * 엔진 바쁨(503)·연결 실패는 UPLOADING으로 되돌리고 에러 (같은 녹음으로 다시). 시간 초과는 결과 미확정이라
     * 임대가 끝날 때까지 ANALYZING (202) — 만료 뒤 다시 접수하면 같은 멱등 키로 엔진 캐시부터 봄
     */
    public PracticeView analyze(Long proposalId, Long attemptId, Long practiceId) {
        PracticeClaim claim = freezeAndClaim(proposalId, attemptId, practiceId);
        if (!claim.started()) {
            return claim.view();
        }
        EnginePracticeOutcome outcome;
        try {
            String audioUrl = objectStorage.createDownloadUrl(claim.audioKey(), ENGINE_AUDIO_URL_TTL);
            outcome = engineClient.requestPractice(claim.engineReportId(), new EnginePracticeRequest(audioUrl,
                    claim.messageId(), claim.line(), String.valueOf(claim.practiceId()),
                    "practice-" + claim.practiceId()));
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.ENGINE_TIMEOUT) {
                log.warn("부분 연습 결과 미확정 (임대가 끝나면 다시 접수): practiceId={}", claim.practiceId());
                return practiceStore.find(proposalId, attemptId, practiceId, LocalDateTime.now());
            }
            practiceStore.release(claim.practiceId(), claim.token());
            throw e;
        } catch (RuntimeException e) {
            practiceStore.release(claim.practiceId(), claim.token());
            throw e;
        }
        PracticeView saved = outcome.isDone()
                ? practiceStore.complete(claim.practiceId(), claim.token(), outcome.result(), LocalDateTime.now())
                : practiceStore.fail(claim.practiceId(), claim.token(), outcome.failReason(), LocalDateTime.now());
        if (saved == null) { // 그사이 제안·회차를 지움
            throw new BusinessException(ErrorCode.PRACTICE_NOT_FOUND);
        }
        return saved;
    }
}
