# syntax=docker/dockerfile:1.7

# До первого FROM: иначе BuildKit не подставляет --build-arg в базовый образ.
ARG BACKEND_IMAGE
FROM node:22.22.0-trixie-slim AS spa

WORKDIR /src
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable
COPY package.json pnpm-lock.yaml ./
RUN --mount=type=cache,id=pnpm-deploy-spa,target=/pnpm/store,sharing=locked \
    pnpm install --frozen-lockfile --store-dir /pnpm/store
COPY . ./
RUN pnpm run build

ARG BACKEND_IMAGE
FROM ${BACKEND_IMAGE}

# Только ENV образа включает раздачу SPA: файл окружения её не задаёт.
COPY --from=spa /src/dist /srv/spa
ENV STATIC_DIR=/srv/spa
