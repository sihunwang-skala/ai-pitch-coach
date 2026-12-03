CREATE TABLE IF NOT EXISTS proposal_cleanup_receipt (
    task_id         BIGINT PRIMARY KEY,
    proposal_id     BIGINT NOT NULL,
    kind            VARCHAR(20) NOT NULL,
    failed_attempts INTEGER NOT NULL,
    created_at      TIMESTAMP NOT NULL,
    completed_at    TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cleanup_receipt_proposal ON proposal_cleanup_receipt (proposal_id);
