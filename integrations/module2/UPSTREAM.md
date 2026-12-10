# MHRS Modül 2 — Kaynak Depo ve Entegrasyon Kaydı

Bu klasör, **MHRS Modül 2 (AI Triyaj)** projesinin gerçek kaynak kodunu tek depodan (`hzflora/mhrs-noshow-engine`) çalıştırılabilir entegrasyon amacıyla içerir.

- **Kaynak Depo:** `https://github.com/beytullaherden1/mhrs-ai-triyaj`
- **Kaynak Branch:** `main`
- **Sabitlenen Kaynak Commit SHA:** `8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`
- **Dahil Edilme Tarihi:** 2026-12-10
- **Dahil Edilen Bileşenler:** `triyaj/`, `schema/`, `uretici/`, `cikti/ornek_gorunum/v_triyaj_veri.csv`, `requirements-triyaj.txt`, `MODUL_2.md`
- **Hariç Tutulan Üretilmiş Artefaktlar:** `cikti/mhrs.db`, `cikti/triyaj_model.joblib`, `cikti/triyaj_rapor.json` (Docker başlangıcında `mhrs-module2-init` tarafından kalıcı volume içinde otomatik üretilir).

## Entegrasyon İçin Eklenen Yerel Uzantılar (Modül 2 Çekirdek Model/Triyaj Mantığına Dokunulmadı)

1. `triyaj/api.py`: Demo amaçlı, bellek içi, tek kullanımlık ve 5 dakika TTL'li `POST /triyaj/handoff` ve `GET /triyaj/handoff/{token}` uç noktaları (orijinal şikâyet metni ve asgari triyaj bağlamını URL'ye yazmadan Modül 3'e aktarır).
2. `triyaj/web/index.html`: Sağ üst **Modül 3 — No-Show Engine →** (`http://127.0.0.1:8502`) navigasyon butonu, analiz yükleniyor göstergesi, doktor kartları ve acil olmayan sonuçlarda **Randevu planlamaya devam et →** handoff akışı.
3. `Dockerfile`, `.dockerignore`, `requirements.lock`, `init_module2.py`: İzole `python:3.12.10-slim-bookworm` container kurulumu ve ortak SQLite doğrulama/otomatik eğitim hazırlığı.

## Kaynak Güncelleme Notu

Modül 2 deposu güncellendiğinde yeni commit SHA incelenip bu klasöre kontrollü biçimde alınmalı ve bu dosyadaki `Sabitlenen Kaynak Commit SHA` alanı güncellenmelidir.
