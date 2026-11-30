-- 팀 전체 하루 사용량 (DailyUsageLimiter). 기능별로 하루 한 줄: 쓴 수(used)와 한도에 걸려 거절한 수(rejected)
-- 왜 마이그레이션으로: 엔티티 없이 SQL 한 문장(INSERT … ON CONFLICT)으로 "한도 밑이면 +1"을 해서 동시에 와도 넘치지 않게 하려고.
-- 표는 ddl-auto가 아니라 여기서 만든다. feature는 enum이지만 글자 칸이라 CHECK 제약이 없음(값을 더해도 마이그레이션 필요 없음)
CREATE TABLE IF NOT EXISTS daily_usage (
    usage_date DATE        NOT NULL,   -- 한국 시간 날짜 (자정 기준)
    feature    VARCHAR(40) NOT NULL,   -- UsageFeature 이름: ANALYSIS · KEY_MESSAGE_AUTO · COACH
    used       INTEGER     NOT NULL DEFAULT 0,
    rejected   INTEGER     NOT NULL DEFAULT 0,
    PRIMARY KEY (usage_date, feature)
);
