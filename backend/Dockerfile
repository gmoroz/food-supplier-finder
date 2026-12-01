# syntax=docker/dockerfile:1.7

FROM ghcr.io/astral-sh/uv:0.9.30-python3.12-trixie-slim AS builder

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev --no-install-project
COPY src/ ./src/
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev

FROM python:3.12.12-slim-trixie AS runtime

WORKDIR /app

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

COPY --from=builder /app/.venv ./.venv
COPY --chown=appuser:appuser src/ ./src/
COPY --chown=appuser:appuser migrations/ ./migrations/
COPY --chown=appuser:appuser alembic.ini ./
COPY --chmod=755 --chown=appuser:appuser entrypoint.sh ./entrypoint.sh

USER 10001

ENV PORT=8000

EXPOSE ${PORT}

# Пустой PORT как ${PORT:-8000} в entrypoint.sh: default у getenv пустую строку не подставляет.
# ProxyHandler({}) отключает прокси: urllib не понимает диапазон 127.0.0.0/8 в NO_PROXY и шлёт пробу loopback в прокси.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.build_opener(urllib.request.ProxyHandler({})).open(\"http://127.0.0.1:\" + (os.environ.get(\"PORT\") or \"8000\") + \"/health\")"]

ENTRYPOINT ["./entrypoint.sh"]
