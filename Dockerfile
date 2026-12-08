# AquaWatch: one image for the API, the hourly scoring worker and the dashboard (build guide E1).
# Research prototype on simulated data; read-only analytics, never connects to operational systems.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Be patient with slow or flaky networks during the build.
    PIP_DEFAULT_TIMEOUT=60 \
    PIP_RETRIES=10 \
    # The operational store lives on a volume, not in the image.
    AQUAWATCH__DATABASE__PATH=/data/aquawatch.db

WORKDIR /app

# Install dependencies first so code changes do not re-download them.
COPY pyproject.toml README.md ./
COPY src/aquawatch/__init__.py src/aquawatch/__init__.py
RUN pip install -e ".[api]"

COPY . .
RUN pip install --no-deps -e ".[api]" \
    # Precompute the demo scores so the dashboard starts fast.
    && aquawatch demo prepare \
    && useradd --create-home --uid 10001 aquawatch \
    && mkdir -p /data \
    && chown -R aquawatch:aquawatch /data /app/models

USER aquawatch

EXPOSE 8000 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)" || exit 1

# Default: the API. docker-compose.yml runs the worker and dashboard from the same image.
CMD ["aquawatch", "serve", "--host", "0.0.0.0", "--port", "8000"]
