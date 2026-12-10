# MHRS Modül 2 (AI Triyaj) — Bağımsız FastAPI & Eğitim Container Şablonu
# Sabit Python 3.12.10 / linux/amd64 | Modül 3 ortamından tamamen ayrıdır
FROM --platform=linux/amd64 python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    TZ=Europe/Istanbul \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && ln -snf /usr/share/zoneinfo/Europe/Istanbul /etc/localtime \
    && echo "Europe/Istanbul" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.mhrs-compose.lock ./requirements.lock
RUN python -m pip install --no-cache-dir -r requirements.lock \
    && python -m pip check

COPY triyaj ./triyaj
COPY schema ./schema
COPY cikti/ornek_csv ./cikti/ornek_csv
COPY cikti/ornek_gorunum ./cikti/ornek_gorunum
COPY init_module2.mhrs-compose.py ./init_module2.mhrs-compose.py

EXPOSE 8001

CMD ["uvicorn", "triyaj.api:app", "--host", "0.0.0.0", "--port", "8001"]
