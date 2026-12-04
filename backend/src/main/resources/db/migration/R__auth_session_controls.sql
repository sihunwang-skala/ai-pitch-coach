-- Support tables are additive so independent feature PRs can ship in either order.
CREATE TABLE IF NOT EXISTS password_attempt_window (
    account_hash varchar(64) PRIMARY KEY,
    attempts integer NOT NULL CHECK (attempts > 0),
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_password_attempt_expires_at ON password_attempt_window (expires_at);

CREATE TABLE IF NOT EXISTS revoked_auth_cookie (
    token_hash varchar(64) PRIMARY KEY,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_auth_cookie_expires_at ON revoked_auth_cookie (expires_at);
