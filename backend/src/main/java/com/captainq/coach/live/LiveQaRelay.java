package com.captainq.coach.live;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineLiveText;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.engine.dto.EngineProjectTexts;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageService;
import com.captainq.coach.proposal.PresentationStrategy;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.ScriptService;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.dto.LiveChunkResponse;
import com.captainq.coach.live.dto.LiveSessionResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;
import java.util.concurrent.locks.ReentrantLock;

/**
 * 녹화 중 실시간 받아쓰기를 꼬리질문(Q&A)으로 이어 줌 (12/1 시훈 님, ai/qa-lab/docs/QA_SERVICE_API.md).
 * 화면(음성 조각) → 백엔드 → 엔진 받아쓰기 → 백엔드 → Q&A. 겹친 2.5초 정리와 문장 확정은 엔진이 함 (#154).
 * Q&A 순서: 녹화 시작 직후 /api/talk/start(RFP·제안서 글) + 문서 질문 재료 → 조각마다 새로 확정된 글 → 녹화 끝 최종 전사.
 * Q&A는 발표를 메모리에만 둬서, 다시 켜져 발표를 잊으면(409 unknown_talk) 시작·문서 재료·그때까지의 글을 다시 보냄.
 * 엔진·Q&A 호출은 트랜잭션 밖 (컨벤션 6절), 저장은 LiveSessionService의 짧은 트랜잭션.
 * 음성·전사 글은 저장하지 않고 로그에도 안 남김 (보안 가이드 7절). 숫자(조각 수·걸린 시간)만 로그
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class LiveQaRelay {

    private static final int BYTES_PER_SECOND = 16_000 * 2;     // 16kHz 모노 PCM16 (엔진과 같은 모양)
    private static final int MIN_BYTES = 6_400;                 // 0.2초 (엔진 하한)
    private static final int MAX_BYTES = 34 * BYTES_PER_SECOND; // 34초 = 조각 30초 + 겹침 2.5초 + 여유 (엔진 상한)
    // 한 번 부를 때 같은 내용으로 다시 보내는 횟수 (QaTalkClient 안에서). 조각은 다음 조각 때 같이 가서 적게
    private static final int START_ATTEMPTS = 4;
    private static final int CHUNK_ATTEMPTS = 2;
    private static final int MATERIALS_ATTEMPTS = 2;
    // 최종 전사는 꼭 가야 함 (Q&A가 발표 후 검수를 함): 성공할 때까지 간격을 늘려 다시 (#157 지원·인서 님)
    static final long[] END_RETRY_WAIT_MS = {0, 2_000, 5_000, 15_000, 30_000, 60_000, 120_000};
    // Q&A 보내기는 뒤에서: 녹화 시작(엔진 발표 건 맞추기에 몇 초)·조각·끝 응답을 늦추지 않게.
    // 조각 응답이 늦으면 화면 대기열이 밀려 조각을 건너뜀 (엔진 화면 규칙: 대기 6개 넘으면 건너뜀, #157 인서 님 7)
    private static final Executor BACKGROUND = Executors.newVirtualThreadPerTaskExecutor();

    private final EngineClient engineClient;
    private final LiveSessionService liveSessionService;
    private final QaTalkClient qaTalkClient;
    private final EngineProjectLinker engineProjectLinker;
    private final KeyMessageService keyMessageService;
    private final JsonMapper jsonMapper;
    private final QaReportService qaReportService; // 새 발표에 넘길 다시 출제 기록 (#188)
    private final ProposalRepository proposalRepository; // 제안 전략 (청중 참여형은 제안서 대신 발표 대본으로)
    private final ScriptService scriptService;

    Executor background = BACKGROUND; // 시험에서는 바로 실행으로 바꿈
    Sleeper sleeper = Thread::sleep;  // 시험에서는 기다리지 않게 바꿈
    // 같은 발표의 조각 글 보내기는 한 줄로: 앞 보내기가 넘긴 위치를 옮긴 뒤에 다음 보내기가 그 위치를 읽게 (글이 두 번 안 가게).
    // ReentrantLock: 자바 21 가상 스레드는 synchronized 안에서 기다리면 받침 스레드를 붙잡아 다른 발표까지 멈춤 (#157 인서 님)
    private final Map<String, ReentrantLock> sendLocks = new ConcurrentHashMap<>();

    /**
     * 녹화 시작: 엔진 받아쓰기 세션을 열고 저장. 화면은 받은 liveId로 조각을 보내고, 분석 올릴 때 timeline.live_caption.live_id에 넣음.
     * 그 직후 뒤에서 Q&A 시작을 알림 (조각보다 먼저여야 함 — 시작 전 조각의 글은 넘긴 위치가 그대로라 시작 뒤 조각에서 같이 감)
     */
    public LiveSessionResponse open(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        String liveId = engineClient.openLiveSession();
        liveSessionService.open(proposalId, liveId);
        if (qaTalkClient.isEnabled()) {
            background.execute(() -> startQaNow(proposalId, liveId));
        }
        return new LiveSessionResponse(liveId);
    }

    /**
     * 음성 조각 하나: 엔진이 받아 적음 → 응답은 바로 하고, 새로 확정된 문장을 Q&A로 보내는 건 뒤에서 (sendConfirmedText).
     * 받아 적기가 실패하면 실패 수를 남기고 오류를 그대로 줌 (화면은 다음 조각을 계속 보내면 됨 — 엔진 화면과 같음)
     * 받아 적은 단어는 화면에 그대로 돌려줌 (실시간 지표의 채움말, #15). 단어는 로그에 남기지 않음
     */
    public LiveChunkResponse receiveChunk(Long proposalId, String liveId, double offset, byte[] pcm) {
        if (pcm == null || pcm.length < MIN_BYTES || pcm.length > MAX_BYTES || pcm.length % 2 != 0
                || offset < 0 || offset > 3600) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_INVALID);
        }
        liveSessionService.checkOpen(proposalId, liveId);
        double end = offset + (double) pcm.length / BYTES_PER_SECOND;

        EngineLiveTranscript transcribed;
        try {
            transcribed = engineClient.transcribeLive(liveId, offset, pcm);
        } catch (BusinessException e) {
            liveSessionService.recordFailure(proposalId, liveId);
            throw e;
        }
        liveSessionService.recordChunk(proposalId, liveId, end);
        log.info("실시간 받아쓰기 조각: liveId={} offset={} sec={} engineMs={}", liveId, Math.round(offset),
                Math.round(end - offset), transcribed.ms());
        if (qaTalkClient.isEnabled()) {
            background.execute(() -> sendConfirmedText(proposalId, liveId));
        }
        return new LiveChunkResponse(toWords(transcribed.words()));
    }

    // 엔진 단어 {word, start, end, prob} → 화면에 줄 {word, start, end}. 칸이 빠졌거나 모양이 다른 단어는 뺌
    static List<LiveChunkResponse.Word> toWords(List<Map<String, Object>> words) {
        if (words == null) {
            return List.of();
        }
        return words.stream()
                .filter(w -> w != null && w.get("word") instanceof String
                        && w.get("start") instanceof Number && w.get("end") instanceof Number)
                .map(w -> new LiveChunkResponse.Word((String) w.get("word"),
                        ((Number) w.get("start")).doubleValue(), ((Number) w.get("end")).doubleValue()))
                .toList();
    }

    /**
     * 녹화 끝 (화면이 마지막 조각 응답까지 받은 뒤): 엔진에서 최종 전사 전체를 꺼내고 세션을 끝냄. Q&A로 넘기는 건 뒤에서 (deliverEnd)
     * — 끝 응답을 늦추지 않고, Q&A가 잠깐 안 닿아도 성공할 때까지 다시 보냄.
     * skippedChunks = 화면이 밀려서 안 보낸 조각 수. 실패·건너뛴 조각이 있으면 Q&A는 "발표에서 빠뜨렸다" 질문을 안 만듦.
     * 누락 확인(은주 님): missing이 비었는지, received_until이 녹화 길이와 맞는지 로그로 봄.
     * 꺼내기가 실패하면 끝내지 않고 오류를 줌 → 화면이 다시 부를 수 있음. 이미 끝낸 세션이면 다시 넘기지 않음
     */
    public void end(Long proposalId, String liveId, int skippedChunks) {
        liveSessionService.checkOpen(proposalId, liveId);
        EngineLiveText transcript = engineClient.fetchLiveTranscript(liveId, 0, true);
        LiveSessionService.LiveEnd ended = liveSessionService.end(proposalId, liveId);
        if (ended.alreadyEnded()) { // 동시에 두 번 누름
            return;
        }
        log.info("실시간 받아쓰기 끝: liveId={} chunks={} failed={} skipped={} recordedSec={} receivedUntil={}"
                        + " missing={} quiet={} lastChunkMs={}", liveId, ended.chunkCount(), ended.failedCount(),
                skippedChunks, ended.recordedSec(), transcript.receivedUntil(),
                transcript.missing() == null ? 0 : transcript.missing().size(),
                transcript.quiet() == null ? 0 : transcript.quiet().size(), transcript.lastChunkMs());
        if (qaTalkClient.isEnabled()) {
            String text = transcript.text() == null ? "" : transcript.text();
            background.execute(() -> deliverEnd(proposalId, liveId, text, ended.failedCount(), skippedChunks));
        }
    }

    /**
     * 분석 시작 때: timeline의 live_caption.live_id가 있으면 그 세션을 회차와 이어 둠 (리포트의 질문 재료를 같은 발표로 보내려고).
     * 번호가 없으면 true(보낼 것도 없음). 이 제안·회차의 세션으로 확인되지 않으면 false → 분석은 그 번호를 빼고 보냄.
     * 잇다가 실패해도(DB 오류) false — 확인 못 한 번호를 엔진에 보내지 않음. 분석 시작은 막지 않음
     */
    public boolean linkAttempt(Long proposalId, JsonNode timeline, Long attemptId) {
        JsonNode liveId = timeline.path("live_caption").path("live_id");
        if (liveId.isMissingNode() || liveId.isNull()) {
            return true;
        }
        if (!liveId.isString() || liveId.asString().isBlank()) {
            return false;
        }
        try {
            boolean linked = liveSessionService.linkAttempt(proposalId, liveId.asString(), attemptId);
            if (!linked) {
                log.warn("이 제안·회차의 받아쓰기 세션이 아니라 잇지 않음: proposalId={} attemptId={}", proposalId, attemptId);
            }
            return linked;
        } catch (RuntimeException e) {
            log.warn("받아쓰기 세션을 회차와 잇지 못함: attemptId={} error={}", attemptId, e.getClass().getSimpleName());
            return false;
        }
    }

    // 분석이 끝남: 리포트의 질문 재료(qa_materials, 형식 1.8)와 구간 지적(findings)을 같은 발표로 Q&A에 보냄.
    // 실시간 받아쓰기 없이 올린 영상이면 안 보냄 (그 발표는 질의응답을 시작할 때 QaTicketService가 리포트로 만들며 보냄)
    public void sendQaMaterials(Long attemptId, String reportJson) {
        if (!qaTalkClient.isEnabled()) {
            return;
        }
        try {
            liveSessionService.findLiveIdForAttempt(attemptId).ifPresent(liveId -> sendReportMaterials(liveId, reportJson));
        } catch (RuntimeException e) { // 리포트 저장은 이미 끝남 — 여기서 실패해도 분석 결과에 영향 없게
            log.warn("질문 재료를 Q&A로 보내지 못함: attemptId={} error={}", attemptId, e.getClass().getSimpleName());
        }
    }

    // ── Q&A 발표 만들기 (QaTicketService도 씀) ──

    /**
     * Q&A에 넘길 제안서 글. 청중 참여형 발표(강의·교육)는 제안서가 필수가 아니라서(12/3 인서 님), 제안서 글이 없으면 발표 대본(스크립트)을
     * 대신 넘김 — Q&A는 proposal_text가 없으면 시작을 안 받아서(QA_NEEDS_PROPOSAL). 그 밖의 전략은 그대로(제안서 필수)
     */
    String proposalTextFor(Long proposalId, String proposalText) {
        if (proposalText != null && !proposalText.isBlank()) {
            return proposalText;
        }
        boolean engagement = proposalRepository.findById(proposalId)
                .map(proposal -> proposal.getPresentationStrategy() == PresentationStrategy.ENGAGEMENT)
                .orElse(false);
        if (!engagement) {
            return proposalText;
        }
        return scriptService.findForEngine(proposalId).filter(script -> !script.isBlank()).orElse(proposalText);
    }

    /**
     * Q&A에 발표 시작을 알림: 엔진 발표 건을 최신 자료로 맞춘 뒤 RFP·제안서 글과 꼭 전달할 메시지로 /api/talk/start,
     * 성공하면 문서끼리 질문 재료(엔진 #150)도 보냄. Q&A가 다시 켜져 발표를 잊었을 때도 이걸로 다시 만듦 (#157 지원 님 2) —
     * 같은 재료는 Q&A가 key로 걸러서 여러 번 보내도 됨. 제안서 글이 없으면 NO_PROPOSAL(Q&A 필수 칸)
     * 지난 연습들의 다시 출제 기록(review_state)도 같이 넘김 → 새로 녹화해도·Q&A가 다시 켜져도 틀렸던 질문이 다시 나옴 (#188)
     */
    QaResult startTalk(Long proposalId, String talkId) {
        String engineProjectId = engineProjectLinker.ensureProject(proposalId);
        EngineProjectTexts texts = engineClient.fetchProjectTexts(engineProjectId);
        List<String> messages = keyMessageService.findForEngine(proposalId).stream().map(KeyMessage::getText).toList();
        JsonNode reviewState = qaReportService.reviewStateFor(proposalId).orElse(null);
        QaResult result = qaTalkClient.start(talkId, texts.rfpText(), proposalTextFor(proposalId, texts.proposalText()),
                messages, reviewState, START_ATTEMPTS);
        if (result == QaResult.NO_PROPOSAL) {
            log.info("제안서 글이 없어 Q&A를 시작하지 않음: talkId={}", talkId);
        }
        if (result == QaResult.OK) {
            sendDocumentMaterials(engineProjectId, talkId);
        }
        return result;
    }

    // 리포트의 질문 재료와 발표 미흡한 순간을 Q&A로 (분석이 끝난 뒤·Q&A 발표를 다시 만들 때). 둘 다 Q&A가 같은 것은 걸러서 다시 보내도 됨
    void sendReportMaterials(String talkId, String reportJson) {
        JsonNode report = jsonMapper.readTree(reportJson);
        JsonNode materials = report.path("qa_materials");
        if (materials.isArray() && !materials.isEmpty()) {
            qaTalkClient.sendQaMaterials(talkId, materials, MATERIALS_ATTEMPTS);
        }
        sendFindings(talkId, report);
    }

    /**
     * 리포트의 구간 지적(findings[])을 Q&A로 → 말이 흔들린 순간을 묻는 질문·꼬리질문 (#300 시훈 님, 엔진 #309가 quote를 붙임).
     * Q&A는 그 문장을 발표 글에서 찾아서, 발표 글이 먼저 가 있어야 함 — 분석은 녹화 끝(end)보다 늦게 끝나고, 다시 만들 때는 end 뒤에 부름.
     * 그래도 끝(end)보다 먼저 와서 문장을 못 찾은 지적은 Q&A가 기억하지 않아서, 접속권 줄 때 한 번 더 보냄 (QaTicketService)
     */
    void sendFindings(String talkId, String reportJson) {
        sendFindings(talkId, jsonMapper.readTree(reportJson));
    }

    private void sendFindings(String talkId, JsonNode report) {
        JsonNode findings = report.path("findings");
        if (!findings.isArray() || findings.isEmpty()) {
            return;
        }
        QaResult result = qaTalkClient.sendDelivery(talkId, findings, MATERIALS_ATTEMPTS);
        log.info("발표 미흡 지적을 Q&A로 보냄: talkId={} findings={} result={}", talkId, findings.size(), result);
    }

    // 녹화 중 세션의 Q&A 시작: startTalk가 되면 세션에 표시 (그 뒤 조각 글을 보냄). 실패해도 녹화는 계속 (로그만)
    boolean startQaNow(Long proposalId, String liveId) {
        try {
            if (startTalk(proposalId, liveId) != QaResult.OK) {
                return false;
            }
            liveSessionService.markQaStarted(proposalId, liveId);
            return true;
        } catch (RuntimeException e) {
            log.warn("Q&A 시작을 알리지 못함: liveId={} error={}", liveId, e.getClass().getSimpleName());
            return false;
        }
    }

    // 발표 전 문서끼리 질문 재료 (RFP·제안서가 둘 다 있어야 재료가 나옴). 엔진 발표 건은 startTalk에서 이미 맞춤
    private void sendDocumentMaterials(String engineProjectId, String talkId) {
        try {
            JsonNode materials = engineClient.fetchDocumentQaMaterials(engineProjectId);
            if (materials != null && materials.isArray() && !materials.isEmpty()) {
                qaTalkClient.sendQaMaterials(talkId, materials, MATERIALS_ATTEMPTS);
            }
        } catch (RuntimeException e) {
            log.warn("문서 질문 재료를 Q&A로 보내지 못함: talkId={} error={}", talkId, e.getClass().getSimpleName());
        }
    }

    /**
     * 뒤에서: 넘긴 위치(since) 뒤로 새로 확정된 문장을 꺼내 since~next_since 구간으로 Q&A에. 성공하면 넘긴 위치를 앞으로.
     * Q&A 시작 전이면 안 보냄 (위치가 그대로라 시작 뒤 조각에서 같이 감). 실패하면 그대로 → 다음 조각 때 그 글까지 붙여 보냄.
     * Q&A가 다시 켜져 발표를 잊었으면(unknown_talk) 시작부터 다시 알리고, 처음(0초)부터의 글을 다시 보냄 — 새 발표라 구간이 안 겹침
     */
    void sendConfirmedText(Long proposalId, String liveId) {
        ReentrantLock lock = sendLocks.computeIfAbsent(liveId, key -> new ReentrantLock());
        lock.lock();
        try {
            LiveSessionService.LiveState state = liveSessionService.currentState(proposalId, liveId);
            if (!state.qaStarted()) {
                return;
            }
            QaResult result = sendTextSince(liveId, state.nextSince(), proposalId);
            if (result == QaResult.UNKNOWN_TALK && startQaNow(proposalId, liveId)) {
                sendTextSince(liveId, 0, proposalId);
            }
        } catch (RuntimeException e) { // 뒤에서 도는 일이라 던질 곳이 없음 — 다음 조각 때 이어서
            log.warn("조각 글을 Q&A로 보내지 못함 (다음 조각 때 이어서): liveId={} error={}", liveId,
                    e instanceof BusinessException be ? be.getErrorCode() : e.getClass().getSimpleName());
        } finally {
            lock.unlock();
        }
    }

    // 테스트용: 녹화 끝 뒤 보내기 잠금이 지워졌는지 확인
    boolean hasSendLock(String liveId) {
        return sendLocks.containsKey(liveId);
    }

    // since 뒤로 확정된 문장을 꺼내 보내고, 받았으면(또는 다시 보내도 같은 거절이면) 넘긴 위치를 앞으로. 보낼 글이 없으면 OK
    private QaResult sendTextSince(String liveId, double since, Long proposalId) {
        EngineLiveText confirmed = engineClient.fetchLiveTranscript(liveId, since, false);
        if (confirmed.text() == null || confirmed.text().isBlank() || confirmed.nextSince() == null) {
            return QaResult.OK;
        }
        QaResult result = qaTalkClient.sendChunk(liveId, confirmed.text(), since, confirmed.nextSince(), CHUNK_ATTEMPTS);
        // REJECTED(같은 구간이 다른 글·이미 끝남 등)는 다시 보내도 같아서 넘긴 것으로 침 — 같은 글을 끝없이 다시 보내지 않게
        if (result == QaResult.OK || result == QaResult.REJECTED) {
            liveSessionService.markSent(proposalId, liveId, confirmed.nextSince());
        }
        return result;
    }

    /**
     * 뒤에서: 최종 전사를 Q&A로. 성공(또는 다시 보내도 같은 거절)할 때까지 간격을 늘려 다시 (#157 지원 님 1).
     * Q&A가 시작을 모르면(시작 실패·다시 켜짐) 시작·문서 재료부터 다시 알린 뒤 보냄. Q&A는 같은 최종 전사를 다시 받으면 무시함
     */
    void deliverEnd(Long proposalId, String liveId, String text, int failedChunks, int skippedChunks) {
        try {
            tryDeliverEnd(proposalId, liveId, text, failedChunks, skippedChunks);
        } finally {
            sendLocks.remove(liveId); // 녹화가 끝나 이 발표의 조각 보내기도 끝남 — 잠금을 쌓아 두지 않게 (#157 인서 님 2)
        }
    }

    private void tryDeliverEnd(Long proposalId, String liveId, String text, int failedChunks, int skippedChunks) {
        for (long waitMs : END_RETRY_WAIT_MS) {
            if (waitMs > 0 && !pause(waitMs)) {
                return;
            }
            try {
                boolean started = liveSessionService.currentState(proposalId, liveId).qaStarted()
                        || startQaNow(proposalId, liveId);
                if (!started) {
                    continue;
                }
                QaResult result = qaTalkClient.sendEnd(liveId, text, failedChunks, skippedChunks, 1);
                if (result == QaResult.UNKNOWN_TALK && startQaNow(proposalId, liveId)) {
                    result = qaTalkClient.sendEnd(liveId, text, failedChunks, skippedChunks, 1);
                }
                if (result == QaResult.OK || result == QaResult.REJECTED) {
                    return;
                }
            } catch (RuntimeException e) {
                log.warn("최종 전사를 Q&A로 보내지 못함 (다시 시도): liveId={} error={}", liveId, e.getClass().getSimpleName());
            }
        }
        log.warn("최종 전사를 Q&A로 끝내 보내지 못함: liveId={}", liveId);
    }

    private boolean pause(long millis) {
        try {
            sleeper.sleep(millis);
            return true;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    @FunctionalInterface
    interface Sleeper {
        void sleep(long millis) throws InterruptedException;
    }
}
