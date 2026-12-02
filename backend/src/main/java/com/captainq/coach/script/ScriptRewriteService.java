package com.captainq.coach.script;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineScriptRewrite;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.script.dto.ScriptRewriteMode;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.time.LocalDate;

/**
 * 스크립트 'AI로 고치기' (POST /api/proposals/{id}/script/slides/{n}/rewrite). 고친 글은 저장하지 않고 돌려주기만 함.
 * 흐름은 AI 코치(CoachService)와 같음: 고칠 수 없는 요청(없는 장)은 한도에서 세지 않게 먼저 확인 → 하루 한도 하나 잡음 →
 * ensureProject로 엔진 발표 건 자료(장표 글·메시지·RFP·제안서)를 최신으로 → 엔진이 고침. 엔진이 실패하면 잡은 한 번을 돌려줌(시간 초과 빼고).
 * 엔진 호출(LLM, 보통 10초 안팎)이라 트랜잭션 밖 (컨벤션 5절): 읽기는 ScriptService의 짧은 트랜잭션으로
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class ScriptRewriteService {

    private final ScriptService scriptService;
    private final EngineProjectLinker engineProjectLinker;
    private final EngineClient engineClient;
    private final DailyUsageLimiter dailyUsageLimiter;

    public ScriptSlideResponse rewrite(Long proposalId, int slideNo, ScriptRewriteMode mode) {
        String text = scriptService.getSlideText(proposalId, slideNo); // 없는 장이면 404 (한도를 쓰기 전에)
        // 빈 글은 '다시 쓰기'만 됨 (엔진이 장표 글로 새로 씀). 줄이거나 말투를 바꿀 글이 없으면 엔진도 400이라 미리 막음
        if (text.isBlank() && mode != ScriptRewriteMode.REWRITE) {
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_EMPTY);
        }
        LocalDate usageDay = dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE); // 다 썼으면 429 SCRIPT_REWRITE_DAILY_LIMIT
        EngineScriptRewrite result;
        try {
            String engineProjectId = engineProjectLinker.ensureProject(proposalId);
            result = engineClient.rewriteScriptSlide(engineProjectId, slideNo, text, mode.name());
        } catch (RuntimeException e) {
            dailyUsageLimiter.refundIfNotRunning(UsageFeature.SCRIPT_REWRITE, usageDay, e);
            throw e;
        }
        // 엔진이 한 번 다시 고쳐도 근거에 없는 숫자가 남음 → 숫자를 지어낸 글을 화면에 넣지 않음.
        // LLM은 이미 불렀으니 한도는 돌려주지 않음 (다시 누르면 또 셈)
        if (result.unverifiedNumbers() != null && !result.unverifiedNumbers().isEmpty()) {
            log.warn("AI로 고치기: 근거에 없는 숫자가 남아 고친 글을 버림 proposalId={} slideNo={} count={}",
                    proposalId, slideNo, result.unverifiedNumbers().size()); // 숫자·글은 찍지 않음 (발표 내용)
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_UNVERIFIED_NUMBER);
        }
        String rewritten = result.text().strip();
        if (rewritten.length() > ScriptSlide.MAX_TEXT_LENGTH) { // 저장(PUT) 상한을 넘으면 화면이 저장하지 못함 → 잘라서 줌
            rewritten = rewritten.substring(0, ScriptSlide.MAX_TEXT_LENGTH);
        }
        return scriptService.previewRewritten(proposalId, slideNo, rewritten);
    }
}
