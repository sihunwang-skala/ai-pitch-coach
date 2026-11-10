FROM node:26-bookworm-slim AS build

WORKDIR /app

RUN npm install --global pnpm@11.18.0

COPY package.json pnpm-lock.yaml ./

RUN --mount=type=cache,id=g3-1-pnpm,target=/pnpm/store \
    pnpm install --frozen-lockfile --store-dir /pnpm/store

COPY . .

ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN pnpm build

FROM nginx/nginx-unprivileged:stable-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080