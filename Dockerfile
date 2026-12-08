FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY pyproject.toml README.md ./
COPY tam_copilot ./tam_copilot
COPY deployment ./deployment

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir . \
    && useradd --create-home --shell /usr/sbin/nologin appuser

USER appuser

EXPOSE 8080

CMD ["sh", "-c", "adk api_server --trace_to_cloud --session_service_uri \"${SESSION_SERVICE_URI:-sqlite+aiosqlite:///tmp/tam_copilot_sessions.db}\" --host 0.0.0.0 --port ${PORT} ."]
