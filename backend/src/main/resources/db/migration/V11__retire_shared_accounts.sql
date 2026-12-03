-- Preserve account and proposal IDs for evidence-based ownership review.
-- The production authentication policy rejects these IDs, including previously issued cookies.
ALTER TABLE users ADD COLUMN retired_demo_account boolean NOT NULL DEFAULT false;
UPDATE users SET retired_demo_account = true
WHERE lower(email) IN ('user1@captainq.dev', 'user2@captainq.dev', 'user3@captainq.dev',
                       'user4@captainq.dev', 'user5@captainq.dev');
