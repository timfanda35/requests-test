FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first to maximize Docker layer cache hits.
COPY pyproject.toml ./
RUN pip install requests fastapi "uvicorn[standard]"

# Install the package itself.
COPY src/ ./src/
RUN pip install --no-deps .

# Non-root user for slightly safer containers.
RUN useradd --create-home --uid 10001 appuser
USER appuser

ENV PORT=8000 \
    TIMEOUT_SECONDS=10 \
    LOG_LEVEL=INFO

EXPOSE 8000

# Default to API mode. Override at `docker run` for CMD mode:
#   docker run --rm -e TARGET_ENDPOINTS=https://example.com debug-requests cmd
ENTRYPOINT ["python", "-m", "debug_requests"]
CMD ["api"]
