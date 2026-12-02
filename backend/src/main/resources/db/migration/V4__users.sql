-- 로그인 (12/2). 이메일 가입·로그인과 구글·카카오·네이버 간편 로그인
-- 왜 마이그레이션으로: 이메일·서비스 계정의 UNIQUE 제약을 확실히 만들려고
-- 계정 5개는 여기서 넣지 않음: 로컬·시험은 DemoAccountSeeder가 개발용 비밀번호로, 운영은 AUTH_DEMO_PASSWORD가 있을 때만 (#204 리뷰)

-- 사용자. 한 이메일에 계정 하나. 같은 이메일 간편 로그인은 양쪽 다 이메일이 확인됐을 때만 이 계정에 연결 (12/2 인서 님, #204 리뷰)
CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL    PRIMARY KEY,
    email         VARCHAR(320) NOT NULL UNIQUE,  -- 소문자로 바꿔 저장
    name          VARCHAR(100) NOT NULL,
    password_hash VARCHAR(100),                  -- BCrypt. 간편 로그인으로만 가입했으면 비어 있음 (이메일 로그인 불가)
    email_verified BOOLEAN     NOT NULL DEFAULT FALSE, -- 이메일 주인이 확인됐는지. 이메일 가입은 확인 절차가 없어 FALSE, 확인된 간편 로그인으로 만든 계정만 TRUE
    created_at    TIMESTAMP    NOT NULL,
    updated_at    TIMESTAMP    NOT NULL
);

-- 간편 로그인 연결. 서비스(GOOGLE·KAKAO·NAVER)가 주는 회원 번호로 찾음
CREATE TABLE IF NOT EXISTS user_social_accounts (
    id          BIGSERIAL    PRIMARY KEY,
    user_id     BIGINT       NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    provider    VARCHAR(20)  NOT NULL,
    provider_id VARCHAR(255) NOT NULL,
    created_at  TIMESTAMP    NOT NULL,
    updated_at  TIMESTAMP    NOT NULL,
    CONSTRAINT uk_user_social_accounts_provider UNIQUE (provider, provider_id)
);
CREATE INDEX IF NOT EXISTS idx_user_social_accounts_user ON user_social_accounts (user_id);
