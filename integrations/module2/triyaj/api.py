"""MHRS Modül 2 (AI Triyaj) REST API katmanı (FastAPI).

Çalıştırma:
    uvicorn triyaj.api:app --reload --port 8000
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import secrets
from threading import Lock
import time
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from triyaj.ozetleyici import DoktorOzetleyici
from triyaj.servis import TriyajServisi
from triyaj.veri import brans_ozetlerini_getir, branslari_yukle, ornek_hastalari_getir

_WEB_INDEX = Path(__file__).resolve().parent / "web" / "index.html"

app = FastAPI(
    title="MHRS Ön Değerlendirme ve Poliklinik Yönlendirme API",
    description="Hasta şikayetlerini analiz ederek acil durum tespiti ve uygun poliklinik yönlendirmesi sunan REST servisi.",
    version="1.0.0",
)


class TriyajIstegi(BaseModel):
    metin: str = Field(..., min_length=3, max_length=2000, description="Hastanın şikayet metni")
    yas: int | None = Field(default=None, ge=0, le=120, description="Hasta yaşı (opsiyonel)")
    cinsiyet: Literal["K", "E", "Kadın", "Erkek"] | None = Field(
        default=None, description="Hasta cinsiyeti (opsiyonel)"
    )
    hasta_id: int | None = Field(default=None, ge=1, description="mhrs.db hastalar.hasta_id (opsiyonel)")
    il: str | None = Field(default=None, max_length=60, description="Hastane/doktor önerisi için il filtresi")
    doktor_onerisi_getir: bool = Field(default=True, description="Uygun aktif doktor/hastane listesi eklensin mi")


class OzetIstegi(BaseModel):
    metin: str = Field(..., min_length=3, max_length=3000, description="Uzun hasta şikayet metni")
    yas: int | None = Field(default=None, ge=0, le=120, description="Hasta yaşı (opsiyonel)")
    cinsiyet: Literal["K", "E", "Kadın", "Erkek"] | None = Field(
        default=None, description="Hasta cinsiyeti (opsiyonel)"
    )
    onerilen_brans: str | None = Field(default=None, max_length=80, description="Önerilen poliklinik (opsiyonel)")
    aciliyet: Literal["RUTIN", "ONCELIKLI", "ACIL"] | None = Field(
        default=None, description="Aciliyet düzeyi (opsiyonel)"
    )


@lru_cache(maxsize=1)
def servis_al() -> TriyajServisi:
    return TriyajServisi()


@app.get("/", include_in_schema=False)
def ana_sayfa() -> FileResponse:
    return FileResponse(_WEB_INDEX)


@app.get("/saglik")
def saglik_kontrol() -> dict:
    return {"durum": "ok", "modul": "ai-triyaj", "surum": "1.0.0"}


@app.get("/triyaj/hastalar")
def hastalari_listele(limit: int = 30) -> list[dict]:
    return ornek_hastalari_getir(limit=min(max(limit, 1), 100))


@app.get("/triyaj/poliklinikler")
def poliklinikleri_listele() -> list[dict]:
    return brans_ozetlerini_getir()


@app.get("/triyaj/branslar")
def branslari_listele() -> list[dict]:
    branslar = branslari_yukle()
    return [
        {
            "brans_id": b.brans_id,
            "brans_adi": b.brans_adi,
            "ortalama_muayene_dk": b.ortalama_muayene_dk,
            "yas_min": b.yas_min,
            "yas_max": b.yas_max,
            "cinsiyet_kisiti": b.cinsiyet_kisiti,
        }
        for b in sorted(branslar.values(), key=lambda x: x.brans_id)
    ]


@app.post("/triyaj/ozetle")
def sikayeti_doktora_ozetle(istek: OzetIstegi) -> dict:
    try:
        sonuc = DoktorOzetleyici().ozetle(
            metin=istek.metin,
            yas=istek.yas,
            cinsiyet=istek.cinsiyet,
            aciliyet=istek.aciliyet,
            onerilen_brans=istek.onerilen_brans,
            acil_mi=(istek.aciliyet == "ACIL"),
        )
        return {
            "doktor_ozeti": sonuc.ozet,
            "cumle_sayisi": sonuc.cumle_sayisi,
            "tespit_edilen_bulgular": sonuc.tespit_edilen_bulgular,
            "sure_bilgisi": sonuc.sure_bilgisi,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/triyaj/analiz")
def sikayet_analiz_et(istek: TriyajIstegi) -> dict:
    try:
        servis = servis_al()
        sonuc = servis.analiz_et(
            metin=istek.metin,
            yas=istek.yas,
            cinsiyet=istek.cinsiyet,
            hasta_id=istek.hasta_id,
            il=istek.il,
            doktor_onerisi_getir=istek.doktor_onerisi_getir,
        )
        return sonuc.to_dict()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# Demo-only, bellek içi, tek kullanımlık Modül 2 -> Modül 3 bağlam aktarımı.
# Veritabanına yazılmaz; şikâyet metni veya kişisel sağlık/iletişim bilgisi saklanmaz.
HANDOFF_TTL_SECONDS = 300
_HANDOFF_LOCK = Lock()
_HANDOFF_STORE: dict[str, tuple[float, dict[str, Any]]] = {}


class HandoffOlusturIstegi(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sikayet_metni: str | None = Field(default=None, max_length=2000)
    hasta_id: int | None = Field(default=None, ge=1)
    brans_id: int | None = Field(default=None, ge=1)
    brans_adi: str | None = Field(default=None, max_length=120)
    aciliyet: Literal["RUTIN", "ONCELIKLI", "ACIL"]
    aciliyet_puani: int = Field(ge=1, le=5)
    aciliyet_aciklama: str | None = Field(default=None, max_length=300)
    acil_mi: bool = False
    acil_uyari: str | None = Field(default=None, max_length=400)
    guven_skoru: float = Field(default=0.0, ge=0.0, le=1.0)
    alternatif_brans: dict[str, Any] | None = None
    doktor_ozeti: str | None = Field(default=None, max_length=600)
    uygun_doktorlar: list[dict[str, Any]] = Field(default_factory=list, max_length=25)
    kisit_uyarilari: list[str] = Field(default_factory=list, max_length=10)


def _purge_expired_handoffs(now: float) -> None:
    expired = [tok for tok, (exp, _) in _HANDOFF_STORE.items() if exp <= now]
    for tok in expired:
        _HANDOFF_STORE.pop(tok, None)


@app.post("/triyaj/handoff")
def handoff_olustur(istek: HandoffOlusturIstegi) -> dict[str, Any]:
    now = time.monotonic()
    token = secrets.token_urlsafe(32)
    payload = istek.model_dump()
    payload["demo_only"] = True
    payload["source"] = "modul2_triyaj_handoff"
    with _HANDOFF_LOCK:
        _purge_expired_handoffs(now)
        _HANDOFF_STORE[token] = (now + HANDOFF_TTL_SECONDS, payload)
    return {
        "token": token,
        "expires_in_seconds": HANDOFF_TTL_SECONDS,
        "demo_only": True,
    }


@app.get("/triyaj/handoff/{token}")
def handoff_tuket(token: str) -> dict[str, Any]:
    now = time.monotonic()
    with _HANDOFF_LOCK:
        entry = _HANDOFF_STORE.pop(token, None)
        _purge_expired_handoffs(now)
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail="Aktarım bağlantısı geçersiz veya daha önce kullanılmış.",
        )
    expires_at, payload = entry
    if expires_at <= now:
        raise HTTPException(
            status_code=410,
            detail="Aktarım bağlantısının süresi doldu. Lütfen Modül 2'de yeniden değerlendirme yapın.",
        )
    return payload
