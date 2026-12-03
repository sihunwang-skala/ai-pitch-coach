package com.captainq.coach.script.dto;

/**
 * AI로 고친 한 장 (POST …/rewrite, 저장 안 함). 칸은 ScriptSlideResponse와 같고 끝에 두 칸을 더함 (프론트 types/api.ts의 ScriptRewriteResult)
 * - truncated: 고친 글이 5000자(저장 상한)를 넘어 뒷부분을 잘랐음 → 화면이 "길어서 뒷부분이 잘렸어요"
 * - barelyShortened: '더 짧게'인데 엔진이 한 번 더 줄여도 지금 글의 85%보다 김 → 화면이 "거의 줄지 않았어요"
 */
public record ScriptRewriteResponse(
        int slideNo,
        String title,
        String sourceText,
        String imageUrl,
        String text,
        boolean aiDraft,
        int estimatedSec,
        Integer recommendedSec,
        int keywordCount,
        boolean truncated,
        boolean barelyShortened
) {

    public static ScriptRewriteResponse of(ScriptSlideResponse slide, boolean truncated, boolean barelyShortened) {
        return new ScriptRewriteResponse(slide.slideNo(), slide.title(), slide.sourceText(), slide.imageUrl(), slide.text(),
                slide.aiDraft(), slide.estimatedSec(), slide.recommendedSec(), slide.keywordCount(), truncated, barelyShortened);
    }
}
