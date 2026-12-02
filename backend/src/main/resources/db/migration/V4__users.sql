-- 로그인 (12/2). 이메일 가입·로그인과 구글·카카오·네이버 간편 로그인
-- 왜 마이그레이션으로: 이메일·서비스 계정의 UNIQUE 제약과 미리 넣어 둔 계정 5개(아래 INSERT)는 ddl-auto가 못 만듦

-- 사용자. 한 이메일에 계정 하나 (같은 이메일로 간편 로그인하면 이 계정에 연결해 로그인, 12/2 인서 님)
CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL    PRIMARY KEY,
    email         VARCHAR(320) NOT NULL UNIQUE,  -- 소문자로 바꿔 저장
    name          VARCHAR(100) NOT NULL,
    password_hash VARCHAR(100),                  -- BCrypt. 간편 로그인으로만 가입했으면 비어 있음 (이메일 로그인 불가)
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

-- 프론트에만 있던 계정 5개 (frontend/src/mocks/user.ts와 같은 이메일·비밀번호 captainqN!). 이제 /api/**가 로그인을 요구해서 서버에도 넣음
INSERT INTO users (email, name, password_hash, created_at, updated_at) VALUES
    ('user1@captainq.dev', '사용자1', '$2a$10$lGXfYLwAmgcpKjox6uLGl.t6xhfHO0aTNZJN9ls.dYPd1IuDJddfy', now(), now()),
    ('user2@captainq.dev', '사용자2', '$2a$10$yAT/CY1VZESqJFcbblUDc.k/98X8EAR2zshyZA9aIgo8QY0MGsyuu', now(), now()),
    ('user3@captainq.dev', '사용자3', '$2a$10$2.pC7OEnAY7rkEoEt0lw8ucb8W5lcjA68ATONTopvqhzb.jcNe8GK', now(), now()),
    ('user4@captainq.dev', '사용자4', '$2a$10$ybtd6oq8c29WyZDVNcIgBODShNtq.srCcuDmYe4nN4y.X1sRu37Pm', now(), now()),
    ('user5@captainq.dev', '사용자5', '$2a$10$DARihNUxiyXrpPDM0X.HkOj8x8ekB6JdxHkuqqCU27Y9NGxdK//ju', now(), now())
ON CONFLICT (email) DO NOTHING;
