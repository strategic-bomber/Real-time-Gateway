FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.8.17 /uv /usr/local/bin/uv
WORKDIR /app

# Оба сервиса используют один lock-файл. Слой с зависимостями
# пересобирается только при изменении версий.
COPY pyproject.toml uv.lock ./
COPY src/deal_service/pyproject.toml src/deal_service/
RUN uv sync --locked --all-packages --no-cache

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY src/ src/
