# MHRS Modül 3 — FastAPI (opt-in demo factory), Auto-Bootstrap ve Streamlit ortak image
# Hedef platform: linux/amd64 | Sabit Python 3.12 patch sürümü
FROM --platform=linux/amd64 python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    TZ=Europe/Istanbul \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MHRS_DATABASE_PATH=/app/runtime/mhrs.db \
    MHRS_MODEL_PATH=/app/runtime/noshow.joblib \
    MHRS_RISK_CONFIG_PATH=/app/config/risk.toml \
    MHRS_POLICY_PATH=/app/config/scheduling.toml \
    MHRS_EVALUATION_PATH=/app/reports/degerlendirme/kalite_kontrolleri.json

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && ln -snf /usr/share/zoneinfo/Europe/Istanbul /etc/localtime \
    && echo "Europe/Istanbul" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Sabitlenmiş çekirdek ve isteğe bağlı UI bağımlılıklarını kur
COPY requirements-lock.txt requirements-ui.txt pyproject.toml README.md ./
RUN python -m pip install --no-cache-dir -r requirements-lock.txt \
    && python -m pip install --no-cache-dir -r requirements-ui.txt

# Kaynak kod, arayüz, konfigürasyon, kilitli raporlar ve temiz kurulum bootstrap dosyaları
COPY src ./src
COPY ui ./ui
COPY .streamlit ./.streamlit
COPY config ./config
COPY reports ./reports
COPY scripts/train.py ./scripts/train.py
COPY docker/module3/init_module3.py ./docker/module3/init_module3.py
COPY integrations/module2/uretici ./integrations/module2/uretici
COPY integrations/module2/schema ./integrations/module2/schema

RUN python -m pip install --no-cache-dir --no-deps -e . \
    && python -m pip check \
    && useradd --create-home --shell /bin/bash mhrs \
    && mkdir -p /app/runtime /app/data /app/models \
    && chown -R mhrs:mhrs /app

USER mhrs

EXPOSE 8000 8501

CMD ["uvicorn", "mhrs_noshow.demo.app:create_demo_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
