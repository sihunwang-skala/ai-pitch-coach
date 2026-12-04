CREATE TABLE IF NOT EXISTS daily_account_usage (
    usage_date date NOT NULL,
    feature varchar(40) NOT NULL,
    account_id bigint NOT NULL,
    used integer NOT NULL CHECK (used >= 0),
    PRIMARY KEY (usage_date, feature, account_id)
);
