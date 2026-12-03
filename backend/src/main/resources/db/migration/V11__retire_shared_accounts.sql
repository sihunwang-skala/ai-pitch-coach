-- Keep legacy IDs quarantined even if the email is changed later.
-- No credentials or proposal ownership records are modified.
CREATE TABLE IF NOT EXISTS retired_demo_account (
    user_id bigint PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE
);
INSERT INTO retired_demo_account (user_id)
SELECT id FROM users
WHERE lower(email) IN ('user1@captainq.dev', 'user2@captainq.dev', 'user3@captainq.dev',
                       'user4@captainq.dev', 'user5@captainq.dev')
ON CONFLICT (user_id) DO NOTHING;
