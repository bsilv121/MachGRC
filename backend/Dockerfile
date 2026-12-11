FROM python:3.12-slim AS base

WORKDIR /app

# curl: healthchecks. tesseract-ocr: OCR for scanned PDFs and PNG/JPEG evidence.
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN mkdir -p app && touch app/__init__.py \
    && pip install --no-cache-dir -e ".[dev]"

COPY . .

RUN useradd --create-home --uid 10001 machgrc \
    && mkdir -p /app/data && chown -R machgrc:machgrc /app/data
USER machgrc

FROM base AS development

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS production

# The monitoring scheduler runs in-process, so run a single worker (scale with replicas + a shared scheduler lock).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
