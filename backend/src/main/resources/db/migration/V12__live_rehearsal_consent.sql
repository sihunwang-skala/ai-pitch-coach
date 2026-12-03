ALTER TABLE live_session ADD COLUMN external_ai_consented_at timestamp(6);
ALTER TABLE live_session ADD COLUMN engine_ready boolean NOT NULL DEFAULT false;
CREATE INDEX idx_live_proposal_consented ON live_session (proposal_id, external_ai_consented_at);
