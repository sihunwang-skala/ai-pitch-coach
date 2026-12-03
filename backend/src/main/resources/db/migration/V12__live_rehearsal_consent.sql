-- Older Hibernate-managed databases may already contain either column or the index.
-- A missing consent timestamp keeps historical sessions unavailable for new external processing.
ALTER TABLE live_session ADD COLUMN IF NOT EXISTS external_ai_consented_at timestamp(6);
ALTER TABLE live_session ADD COLUMN IF NOT EXISTS engine_ready boolean DEFAULT false;
ALTER TABLE live_session ALTER COLUMN engine_ready SET DEFAULT false;
UPDATE live_session SET engine_ready = false WHERE engine_ready IS NULL;
ALTER TABLE live_session ALTER COLUMN engine_ready SET NOT NULL;
CREATE INDEX IF NOT EXISTS idx_live_proposal_consented ON live_session (proposal_id, external_ai_consented_at);
