# --- Idearium Telegram Bot ---
# Multi-stage build: small final image with only runtime deps.

FROM python:3.12-slim AS builder

WORKDIR /build

# System deps for faster-whisper (ctranslate2 needs libgomp)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


FROM python:3.12-slim

WORKDIR /app

# Runtime dependency for faster-whisper (OpenMP)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application code
COPY main.py .
COPY src/ src/

# Whisper model cache — persisted via Docker volume so it's downloaded only once
ENV HF_HOME=/data/huggingface

# Sensible defaults (override via .env or docker-compose environment)
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

CMD ["python", "main.py"]
