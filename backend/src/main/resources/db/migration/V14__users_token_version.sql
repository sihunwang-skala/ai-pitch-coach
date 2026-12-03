-- 로그인 쿠키 폐기 (#371 리뷰). V10~V12는 #357, V13은 #370 자리 — #370이 먼저 머지된 뒤에 머지
-- token_version = 이 사용자에게 지금 유효한 로그인 쿠키(JWT)의 판. 쿠키의 ver 클레임과 같아야 로그인으로 봄 (JwtCookieAuthenticationFilter)
--   비밀번호를 바꾸면 +1 → 다른 기기의 쿠키는 거절, 바꾼 기기에는 새 판으로 쿠키를 다시 줌
--   탈퇴하면 사용자 줄이 없어져 그 사용자의 쿠키는 모두 거절
--   기존 사용자는 0. 이 기능 전에 발급된 쿠키(ver 클레임 없음)도 0으로 읽어 배포 때 로그아웃되지 않음
-- 예전 ddl-auto: update로 칸을 이미 만든 로컬 DB도 같은 모양이 되게 기본값·NOT NULL을 다시 정함 (V7과 같은 방식)
ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version integer NOT NULL DEFAULT 0;
UPDATE users SET token_version = 0 WHERE token_version IS NULL;
ALTER TABLE users ALTER COLUMN token_version SET DEFAULT 0;
ALTER TABLE users ALTER COLUMN token_version SET NOT NULL;
