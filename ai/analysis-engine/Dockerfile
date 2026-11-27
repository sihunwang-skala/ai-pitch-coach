FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       libgl1 libglib2.0-0 ffmpeg \
       libsndfile1 \
       libgomp1 \
       curl \
       ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-ocr.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m venv .venv-ocr \
    && .venv-ocr/bin/pip install -r requirements-ocr.txt

COPY . .

RUN sh tools/fetch_mediapipe.sh \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown appuser:appuser /app/data

USER appuser
RUN .venv-ocr/bin/python -c "from analysis.slide_video import korean_ocr; korean_ocr()"

EXPOSE 8000

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]