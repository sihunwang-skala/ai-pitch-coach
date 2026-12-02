package com.captainq.coach.coach;

import com.captainq.coach.attempt.AttemptService;
import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.coach.dto.CoachAnswerResponse;
import com.captainq.coach.coach.dto.CoachOpenerResponse;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineCoachAnswer;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.ScriptAssembler;
import com.captainq.coach.script.ScriptService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.time.LocalDate;
import java.util.Map;
import java.util.Optional;

/**
 * AI 코치 대화창 — 질문 하나에 답 하나 (대화는 저장하지 않음).
 * - 회차가 있으면 그 회차 리포트 근거 (엔진 /api/reports/{id}/ask, #125)
 * - 회차가 없으면 리허설 전: 발표 건 자료 근거 (엔진 /api/projects/{id}/ask, #189)
 * 둘 다 묻기 직전에 ensureProject로 발표 건 자료(발표 자료·고친 스크립트·RFP·제안서·메시지)를 최신으로 맞춤 —
 * 엔진이 리포트 질문에도 발표 건 자료를 같이 넣어서 (은주 님 12/1)
 * 엔진 호출(LLM, 보통 2~3초)이라 트랜잭션 밖 (컨벤션 6절): 확인·읽기는 각 서비스의 짧은 트랜잭션으로
 */
@Service
@RequiredArgsConstructor
public class CoachService {

    private final AttemptService attemptService;
    private final EngineClient engineClient;
    private final DailyUsageLimiter dailyUsageLimiter;
    private final EngineProjectLinker engineProjectLinker;
    private final ProposalRepository proposalRepository;
    private final ScriptService scriptService;
    private final ScriptAssembler scriptAssembler;

    public CoachAnswerResponse ask(Long proposalId, Long attemptId, String question) {
        // 물을 수 없는 질문은 한도에서 세지 않게 확인부터: 회차가 있으면 리포트 화면과 같은 규칙
        // (분석 중이면 REPORT_NOT_READY, 실패면 ATTEMPT_ANALYSIS_FAILED), 없으면 제안이 있는지만
        String engineReportId = attemptId == null ? null : attemptService.getReportEngineId(proposalId, attemptId);
        if (attemptId == null && !proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        // 하루 한도(팀 전체)를 엔진 부르기 전에 하나 잡음. 다 썼으면 429 COACH_DAILY_LIMIT
        LocalDate usageDay = dailyUsageLimiter.use(UsageFeature.COACH);
        try {
            String engineProjectId = engineProjectLinker.ensureProject(proposalId);
            EngineCoachAnswer answer = engineReportId != null
                    ? engineClient.askCoach(engineReportId, question.strip())
                    : engineClient.askProjectCoach(engineProjectId, question.strip());
            return CoachAnswerResponse.from(answer, checkSuggestion(proposalId, answer.suggestion()));
        } catch (RuntimeException e) {
            // 답을 못 받음 → 잡아 둔 한 번을 돌려줌 (시간 초과는 엔진이 계속 답을 만들고 있어서 빼고)
            dailyUsageLimiter.refundIfNotRunning(UsageFeature.COACH, usageDay, e);
            throw e;
        }
    }

    /**
     * 창을 열 때 코치가 먼저 거는 한 줄. 엔진이 같은 발표 건 회차들의 메시지 연속 빠짐으로 만듦 (LLM 없음 → 한도 안 셈).
     * attemptId가 있으면(리포트 화면에서 열 때) 그 회차까지만. 할 말이 없으면 빈 Optional → 화면 기본 인사
     * ensureProject는 부르지 않음: 창을 열 때마다 엔진에 자료를 보내기엔 무겁고, 한 번도 분석하지 않은 제안은 셀 회차가 없음.
     * 그래서 메시지를 고친 뒤 아직 분석·질문을 안 했으면 엔진에 있던(지난번에 보낸) 메시지로 셈
     */
    public Optional<CoachOpenerResponse> opener(Long proposalId, Long attemptId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        String engineProjectId = proposal.getEngineProjectId();
        if (engineProjectId == null) { // 분석한 적이 없음 → 빠진 메시지를 셀 회차가 없음
            return Optional.empty();
        }
        String engineReportId = null;
        if (attemptId != null) {
            try {
                engineReportId = attemptService.getReportEngineId(proposalId, attemptId);
            } catch (BusinessException e) {
                // 분석 중·실패한 회차: 첫 말은 없어도 되는 기능이라 엔진 오류처럼 할 말 없음(204) → 화면이 따로 처리 안 해도 됨 (#192 인서 님 2)
                // 없는 회차(남의 제안 회차 포함)는 잘못된 요청이라 그대로 404
                if (e.getErrorCode() == ErrorCode.REPORT_NOT_READY || e.getErrorCode() == ErrorCode.ATTEMPT_ANALYSIS_FAILED) {
                    return Optional.empty();
                }
                throw e;
            }
        }
        return engineClient.fetchCoachOpener(engineProjectId, engineReportId).map(CoachOpenerResponse::from);
    }

    /**
     * 엔진 추천 문장을 지금 스크립트와 맞춰 봄 (12/1 인서 님·은주 님과 정함). 화면은 이 결과만 보고 [스크립트에 넣기]를 그림.
     * - 지금 스크립트에 없는 장이면 추천 전체를 null (답은 그대로)
     * - after(어느 문장 뒤에)는 그 장 글에 그대로 있을 때만. 그 사이 사용자가 고쳤으면 null → 화면이 장 끝에 넣음
     * - 스크립트 화면을 아직 안 열었거나 옛 자료의 스크립트면 맞춰 볼 글이 없음 → 장 번호는 엔진 확인(발표 건 장표에 있는 장)을 믿고 after만 null
     * - 예상 초는 스크립트 화면과 같은 식으로 백엔드가 셈 (엔진은 안 보냄)
     */
    CoachAnswerResponse.Suggestion checkSuggestion(Long proposalId, EngineCoachAnswer.Suggestion raw) {
        if (raw == null || raw.slide() == null || raw.sentence() == null || raw.sentence().isBlank()) {
            return null;
        }
        String text = raw.sentence().strip();
        String after = null;
        Optional<Map<Integer, String>> script = scriptService.findCurrentSlideTexts(proposalId);
        if (script.isPresent()) {
            String slideText = script.get().get(raw.slide());
            if (slideText == null) {
                return null;
            }
            if (raw.after() != null && !raw.after().isBlank() && slideText.contains(raw.after())) {
                after = raw.after();
            }
        }
        return new CoachAnswerResponse.Suggestion(raw.slide(), text, after, scriptAssembler.estimateSec(text));
    }
}
