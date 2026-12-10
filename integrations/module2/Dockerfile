# MHRS Modül 2 (AI Triyaj) — Tek Depo İzole FastAPI & Eğitim Container'ı
# Sabit Python 3.12.10 / linux/amd64 | Modül 3 ortamından tamamen ayrıdır
FROM --platform=linux/amd64 python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Europe/Istanbul

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir -r /app/requirements.lock \
    && pip check

COPY triyaj /app/triyaj
COPY schema /app/schema
COPY uretici /app/uretici
COPY cikti /app/cikti
COPY init_module2.py /app/init_module2.py

RUN mkdir -p /app/cikti

EXPOSE 8001

CMD ["uvicorn", "triyaj.api:app", "--host", "0.0.0.0", "--port", "8001"]
