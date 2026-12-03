-- 제안 삭제 뒤 정리 작업 (ProposalCleanup, 보안 점검표 3번 · #256 지원 님 리뷰).
-- 제안을 지우는 트랜잭션에서 "지울 파일 키·폴더, Q&A 발표"를 한 줄씩 적고, 커밋 뒤 바로 한 번 지움. 성공한 줄은 지우고,
-- 실패한 줄은 남아 주기 작업이 다시 시도함 (시도 횟수·마지막 오류 종류 기록)
-- 왜 마이그레이션으로: kind는 enum이지만 글자 칸이라 CHECK 제약을 두지 않으려고 (ddl-auto가 만들면 CHECK가 생겨 값을 더할 때마다 마이그레이션 필요, V1·V2)
-- proposal_id에 FK가 없음: 제안 줄은 같은 트랜잭션에서 지워짐
CREATE TABLE IF NOT EXISTS proposal_cleanup_task (
    id              BIGSERIAL    PRIMARY KEY,
    proposal_id     BIGINT       NOT NULL,  -- 지운 제안 (기록용)
    kind            VARCHAR(20)  NOT NULL,  -- ProposalCleanupKind: OBJECT_KEY · OBJECT_FOLDER · DOCUMENT_KEY · QA_TALK
    target          VARCHAR(512) NOT NULL,  -- 저장소 키·폴더(접두어) 또는 Q&A talk_id
    attempts        INTEGER      NOT NULL DEFAULT 0, -- 실패한 횟수
    last_error      VARCHAR(100),           -- 마지막 오류 종류만 (예 ListObjectsV2:AccessDenied). 내용은 안 넣음
    next_attempt_at TIMESTAMP    NOT NULL,  -- 주기 작업이 이 시각 뒤에 다시 시도
    created_at      TIMESTAMP    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_proposal_cleanup_task_next ON proposal_cleanup_task (next_attempt_at);
