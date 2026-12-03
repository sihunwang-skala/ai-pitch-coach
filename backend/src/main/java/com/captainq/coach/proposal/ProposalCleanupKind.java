package com.captainq.coach.proposal;

// 제안 삭제 뒤 정리 작업의 종류 (ProposalCleanup)
public enum ProposalCleanupKind {
    OBJECT_KEY,    // 저장소 파일 하나 (영상·timeline·장표 그림)
    OBJECT_FOLDER, // 저장소 폴더째 (proposals/{id}/ 등) — S3 목록 보기 권한 필요
    DOCUMENT_KEY,  // 문서 원본 (저장소 + 예전 서버 폴더)
    QA_TALK,       // Q&A 서버의 발표 (DELETE /api/talk/{talk_id})
    ENGINE_REPORT,
    ENGINE_PROJECT,
    ENGINE_LIVE_SESSION // 엔진 받아쓰기 세션 (DELETE /api/live/sessions/{live_id}) — Q&A의 attempt-{id}와 다른 번호
}
