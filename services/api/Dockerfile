# NutriFast API image. Build from the repository root:
#   docker build -f services/api/Dockerfile -t nutrifast-api .
#   docker run -p 8000:8000 -e DATABASE_URL=postgresql://... -e NUTRIFAST_HIDDEN_LEGAL_STATUSES=go_reserve nutrifast-api
FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.10.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Workspace manifests first for layer caching, then sources.
COPY pyproject.toml uv.lock ./
COPY packages/core packages/core
COPY scrapers scrapers
COPY services/api services/api
RUN uv sync --locked --no-dev --no-editable --package nutrifast-api

FROM python:3.14-slim
RUN useradd --system --uid 10001 nutrifast
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER nutrifast
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
# --proxy-headers + FORWARDED_ALLOW_IPS let the rate limiter see real client IPs behind a reverse proxy.
CMD ["uvicorn", "nutrifast_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
