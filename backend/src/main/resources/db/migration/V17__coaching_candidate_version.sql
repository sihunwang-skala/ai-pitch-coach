-- 기존 PAUSE 후보는 다음 조회 때 한 번 갱신한다. 회차에 이미 고정한 데이터는 건드리지 않는다.
ALTER TABLE message_coaching_plan ADD COLUMN IF NOT EXISTS candidate_version integer NOT NULL DEFAULT 1;
ALTER TABLE message_coaching_plan ALTER COLUMN candidate_version SET DEFAULT 1;
