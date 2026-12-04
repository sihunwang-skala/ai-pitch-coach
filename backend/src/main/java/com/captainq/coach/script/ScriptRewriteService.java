package com.captainq.coach.script;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineScriptRewrite;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.script.dto.ScriptRewriteMode;
import com.captainq.coach.script.dto.ScriptRewriteResponse;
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

    // '더 짧게' 결과가 지금 글의 이 비율보다 길면 덜 줄어든 것 (엔진 script_rewrite.SHORTER_RETRY와 같은 값, #266 은주 3)
    static final double SHORTER_ENOUGH = 0.85;
    // 5000자를 넘어 자를 때 문장 끝을 찾는 범위: 끝에서 이 글자 수 안에 문장 끝이 없으면 그냥 5000자에서 자름 (너무 많이 버리지 않게)
    static final int CUT_LOOKBACK = 1000;

    public ScriptRewriteResponse rewrite(Long proposalId, int slideNo, ScriptRewriteMode mode) {
        String text = scriptService.getSlideText(proposalId, slideNo); // 없는 장이면 404 (한도를 쓰기 전에)
        // 발표자 노트로 만든 처음 글(ScriptSlide.drafted)은 5000자를 안 잘라서 넘을 수 있음 → 엔진이 400을 주기 전에 이유를 보여 줌 (#267 은주 재리뷰)
        if (text.length() > ScriptSlide.MAX_TEXT_LENGTH) {
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_TOO_LONG);
        }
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
        // 엔진이 한 번 다시 고쳐도 [동작]·끊어 읽기 표시가 빠짐 → 리허설 동작 판정이 없어지지 않게 버림 (한도는 숫자와 같이 안 돌려줌)
        if (result.missingMarks() != null && !result.missingMarks().isEmpty()) {
            log.warn("AI로 고치기: 표시가 빠져 고친 글을 버림 proposalId={} slideNo={} count={}",
                    proposalId, slideNo, result.missingMarks().size());
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_MISSING_MARKS);
        }
        // 엔진이 한 번 다시 고쳐도 숫자의 조건·뜻이 바뀜 (W3 C7, 예 "기준 → 달성") → 뜻이 다른 글을 화면에 넣지 않게 버림.
        // 칸이 없는 옛 응답(null)은 통과. 한도는 돌려줌: 뜻 검사가 같은 뜻의 바꿔 말하기("미치지 못하면 → 미만")도
        // 거절할 수 있어서, 사용자가 고칠 수 없는 거절로 하루 한도를 쓰지 않게 (W9 F6·F7). 숫자·표시 거절은 그대로 안 돌려줌
        if (result.changedConditions() != null && !result.changedConditions().isEmpty()) {
            log.warn("AI로 고치기: 뜻이 바뀌어 고친 글을 버림 proposalId={} slideNo={} count={}",
                    proposalId, slideNo, result.changedConditions().size()); // 조각은 찍지 않음 (발표 내용)
            BusinessException rejected = new BusinessException(ErrorCode.SCRIPT_REWRITE_CHANGED_MEANING);
            dailyUsageLimiter.refundIfNotRunning(UsageFeature.SCRIPT_REWRITE, usageDay, rejected);
            throw rejected;
        }
        String rewritten = result.text().strip();
        boolean truncated = rewritten.length() > ScriptSlide.MAX_TEXT_LENGTH; // 저장(PUT) 상한을 넘으면 화면이 저장하지 못함 → 잘라서 줌
        if (truncated) {
            rewritten = cutAtSentenceEnd(rewritten, ScriptSlide.MAX_TEXT_LENGTH);
        }
        boolean barelyShortened = mode == ScriptRewriteMode.SHORTER
                && result.shortenedRatio() != null && result.shortenedRatio() > SHORTER_ENOUGH;
        return ScriptRewriteResponse.of(scriptService.previewRewritten(proposalId, slideNo, rewritten), truncated, barelyShortened);
    }

    /**
     * max자 안에서 마지막 문장 끝(. ! ? 。 줄바꿈) 뒤에서 자름 (#267 리뷰: 문장 중간에서 잘리면 모르고 저장할 수 있음).
     * 마침표 바로 뒤가 숫자면("3.5배") 소수점이라 문장 끝으로 안 봄 (#267 승민 재리뷰)
     * 끝에서 CUT_LOOKBACK자 안에 문장 끝이 없으면 max자에서 그냥 자름
     */
    static String cutAtSentenceEnd(String text, int max) {
        if (text.length() <= max) {
            return text;
        }
        for (int i = max - 1; i >= Math.max(0, max - CUT_LOOKBACK); i--) {
            char c = text.charAt(i);
            boolean decimalPoint = c == '.' && i + 1 < text.length() && Character.isDigit(text.charAt(i + 1));
            if ((c == '.' && !decimalPoint) || c == '!' || c == '?' || c == '。' || c == '\n') {
                return text.substring(0, i + 1).strip();
            }
        }
        return text.substring(0, max);
    }
}
