-- 회차 실패 이유(attempt.fail_reason)에 VIDEO_TOO_LONG·VIDEO_UNREADABLE 추가 (엔진 #118, PR #122)
--
-- 왜 마이그레이션이 필요한가: Hibernate는 @Enumerated(STRING) 칸에 "이 값들만 허용" CHECK 제약을 만드는데,
-- ddl-auto: update는 이미 있는 제약을 고치지 않는다 → 이미 만들어진 DB(로컬·RDS)에 새 값을 저장하면 실패한다.
--
-- 하는 일: 옛 제약(값 3개)을 새 제약(값 5개)으로 바꾼다. Flyway가 한 트랜잭션에서 한 번만 실행한다(flyway_schema_history).
-- - 기존 행은 그대로(새 제약을 걸 때 기존 값이 모두 맞는지 PostgreSQL이 확인). NULL은 CHECK를 통과해서 그대로
-- - 새 DB(attempt 표가 아직 없음)에서는 아무것도 안 함 → 이어서 Hibernate가 값 5개가 든 같은 이름의 제약으로 표를 만든다
-- enum에 값을 더할 때마다 이런 파일을 V2, V3 … 으로 추가 (docs/backend-convention.md 10절)
DO $$
BEGIN
    IF to_regclass('attempt') IS NOT NULL THEN
        ALTER TABLE attempt DROP CONSTRAINT IF EXISTS attempt_fail_reason_check;
        ALTER TABLE attempt ADD CONSTRAINT attempt_fail_reason_check CHECK (fail_reason IN (
            'UPLOAD_INCOMPLETE', 'VIDEO_URL_EXPIRED', 'VIDEO_TOO_LONG', 'VIDEO_UNREADABLE', 'ANALYSIS_FAILED'));
    END IF;
END $$;
