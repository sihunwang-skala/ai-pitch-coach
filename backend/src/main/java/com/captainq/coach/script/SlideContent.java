package com.captainq.coach.script;

/**
 * 발표 자료 한 장에서 읽은 것 (서버 안에서만 씀, API 응답이 아님).
 * SlideTextReader가 파일에서 읽어 만들고, ScriptService.createSlides가 이걸로 스크립트 줄을 처음 만듦
 */
public record SlideContent(
        int slideNo,       // 1부터. pptx는 숨긴 슬라이드를 빼고 다시 매긴 번호 (엔진·쪽 수 세기와 같음)
        String title,      // 장 제목. 읽지 못했으면 null (PDF는 항상 null)
        String sourceText, // 장표에 적힌 글 (제목 제외). 없으면 null
        String notes       // pptx 발표자 노트 → 스크립트의 처음 글. 없으면 null
) {}
