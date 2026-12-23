# syntax=docker/dockerfile:1

FROM node:22-slim AS frontend-build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
ENV VITE_API_BASE_URL=""
ENV VITE_BASE="/static/"
RUN npm run build

FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DICTIONARY_PATH=/app/data/dictionary.json

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      tesseract-ocr \
      tesseract-ocr-rus \
      poppler-utils \
      libgl1 \
      libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY ner-service/requirements.txt .
RUN pip install --no-cache-dir --upgrade pip "setuptools<70.0.0" \
    && pip install --no-cache-dir -r requirements.txt

COPY ner-service/ ./
COPY --from=frontend-build /src/dist /app/static
COPY data/dictionary.json /app/data_seed/dictionary.json
COPY deploy/entrypoint.sh /entrypoint.sh

RUN useradd --create-home --uid 10001 ner \
    && mkdir -p /app/data /app/data_seed \
    && chown -R ner:ner /app /entrypoint.sh \
    && chmod 755 /entrypoint.sh

USER ner
EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/', timeout=5)"

ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8002"]
