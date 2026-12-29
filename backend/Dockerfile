# =============================================================================
# Operix Main Backend — Production Dockerfile (Hugging Face Spaces / Docker)
# =============================================================================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/ai-services \
    PORT=7860

WORKDIR /app

# System packages required for psycopg, healthcheck, and embedded Redis
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    redis-server \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies (core backend + AI services)
COPY requirements.txt /app/requirements.txt
COPY ai-services/requirements.txt /app/ai-services/requirements.txt
COPY ai-services/llm_rag_assistant/requirements.txt /app/ai-services/llm_rag_assistant/requirements.txt

RUN pip install --upgrade pip && \
    pip install -r /app/requirements.txt && \
    pip install -r /app/ai-services/requirements.txt && \
    pip install -r /app/ai-services/llm_rag_assistant/requirements.txt && \
    pip install openpyxl reportlab

# Copy backend source, AI services, and entrypoint
COPY app /app/app
COPY ai-services /app/ai-services
COPY run.py /app/run.py
COPY start.sh /app/start.sh

# Normalize LF endings, create writable storage dirs, and run as UID 1000 non-root user
RUN sed -i 's/\r$//' /app/start.sh && \
    chmod +x /app/start.sh && \
    useradd --create-home --uid 1000 --shell /bin/bash operix && \
    mkdir -p /data/storage/evidence /data/storage/reports /data/storage/models /data/storage/calibration /tmp/operix_storage/evidence /tmp/operix_storage/reports /tmp/operix_storage/models /tmp/operix_storage/calibration && \
    chown -R 1000:1000 /app /data/storage /tmp/operix_storage

USER operix

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD sh -c 'curl -fsS http://127.0.0.1:${PORT:-7860}/health/live || exit 1'

CMD ["/app/start.sh"]
