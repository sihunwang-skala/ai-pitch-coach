FROM curlimages/curl:8.12.1 AS mediapipe
COPY tools/fetch-mediapipe.sh /tmp/fetch-mediapipe.sh
RUN sh /tmp/fetch-mediapipe.sh /tmp/mediapipe

FROM node:26-bookworm-slim AS build

WORKDIR /app

RUN npm install --global pnpm@11.18.0

COPY package.json pnpm-lock.yaml ./

RUN --mount=type=cache,id=g3-1-pnpm,target=/pnpm/store \
    pnpm install --frozen-lockfile --store-dir /pnpm/store

COPY . .
COPY --from=mediapipe /tmp/mediapipe ./public/mediapipe

ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
# 질의응답 음성 연습. true가 아니면 화면이 '준비 중'을 보여 줌 (src/lib/qaTransport.ts)
ARG VITE_QA_VOICE="false"
ENV VITE_QA_VOICE=${VITE_QA_VOICE}
# 회원가입. false면 '무료로 시작'이 로그인으로 가고 회원가입 링크를 숨김 (src/paths.ts. 로컬 개발은 기본으로 엶)
# 배포 빌드는 닫아 둠: 백엔드가 로그인 강제(AUTH_REQUIRED=true) 전에는 가입을 받지 않음 (#204 리뷰). 강제를 켤 때 같이 true로
ARG VITE_SIGNUP_ENABLED="false"
ENV VITE_SIGNUP_ENABLED=${VITE_SIGNUP_ENABLED}

RUN pnpm build

FROM nginx/nginx-unprivileged:stable-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080