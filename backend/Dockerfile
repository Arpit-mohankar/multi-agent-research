# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm AS packages
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

FROM python:3.12-slim-bookworm
RUN useradd --uid 1000 --no-create-home app
WORKDIR /srv
COPY --from=packages /srv/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app
RUN python -m compileall -q app
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# deploy.sh removes old images by this label.
LABEL app=multi-agent-research
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s \
  CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
# One process only: the running questions live in it. Only the host's Nginx can reach the port, so its
# X-Forwarded headers can be trusted. Nginx writes the access log.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log", "--timeout-graceful-shutdown", "3"]
# Last, so a new commit doesn't rebuild the layers above. /api/health reports it.
ARG GIT_SHA=dev
ENV GIT_SHA=$GIT_SHA
