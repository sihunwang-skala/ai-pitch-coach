-- 회차 영상 출처(attempt.video_source)의 허용 값에 ENGINE이 있게 맞춤 (#122 인서 님 리뷰)
--
-- 왜: ENGINE(엔진 결과 가져오기)은 11/17에 추가됐는데 attempt 표는 11/13에 만들어졌다. 그 사이에 만든 DB는
-- CHECK 제약에 ENGINE이 없어서 가져오기 저장이 실패한다(ddl-auto: update는 제약을 고치지 않음, V1과 같은 이유).
-- 이미 ENGINE이 들어 있는 DB에서도 같은 값으로 다시 거는 것이라 결과가 같다. 기존 행은 그대로
-- 새 DB(attempt 표가 아직 없음)에서는 아무것도 안 함 → Hibernate가 값 3개가 든 제약으로 표를 만든다
DO $$
BEGIN
    IF to_regclass('attempt') IS NOT NULL THEN
        ALTER TABLE attempt DROP CONSTRAINT IF EXISTS attempt_video_source_check;
        ALTER TABLE attempt ADD CONSTRAINT attempt_video_source_check CHECK (video_source IN (
            'UPLOAD', 'RECORDING', 'ENGINE'));
    END IF;
END $$;
