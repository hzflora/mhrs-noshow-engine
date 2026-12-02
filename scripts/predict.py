"""Uygun BEKLIYOR randevusu için örnek simülasyon tahmini yazdır."""

import argparse
import json
import sys
from pathlib import Path

from mhrs_noshow.data.repository import connect
from mhrs_noshow.prediction.service import PredictionService, RiskBands


def main() -> None:
    """ID verilmezse 24 saat penceresine girmiş ilk uygun randevuyu seç."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/mhrs.db"))
    parser.add_argument("--model", type=Path, default=Path("models/noshow.joblib"))
    parser.add_argument("--risk-config", type=Path, default=Path("config/risk.toml"))
    parser.add_argument("--randevu-id", type=int)
    parser.add_argument(
        "--dondurulmus-simulasyon",
        action="store_true",
        help="Tahmin anını ileri oynat; yeni sonuç üretmeden mevcut geçmişi dondur.",
    )
    arguments = parser.parse_args()
    appointment_id = arguments.randevu_id
    if appointment_id is None:
        with connect(arguments.db) as connection:
            result = connection.execute(
                """
                SELECT randevu_id FROM randevular, veri_bilgisi
                WHERE durum = 'BEKLIYOR' AND cifte_randevu = 0
                  AND randevu_zamani > veri_ani
                  AND (datetime(randevu_zamani, '-24 hours') <= veri_ani OR ?)
                  AND olusturma_zamani <= datetime(randevu_zamani, '-24 hours')
                ORDER BY randevu_zamani, randevu_id LIMIT 1
            """,
                (arguments.dondurulmus_simulasyon,),
            ).fetchone()
        if result is None:
            parser.error(
                "24 saatlik pencerede uygun BEKLIYOR yok. Dondurulmuş demo için "
                "--dondurulmus-simulasyon seçeneğini açıkça kullanın."
            )
        appointment_id = result[0]
    service = PredictionService(
        arguments.db,
        arguments.model,
        RiskBands.from_toml(arguments.risk_config),
    )
    if arguments.dondurulmus_simulasyon:
        print(
            "DONDURULMUŞ SİMÜLASYON: Gelecek tahmin anı, veri anında bilinen "
            "geçmişin değişmediği varsayımıyla oynatılıyor. Aradaki yeni sonuçlar "
            "bilinmiyor; bu çıktı gerçek zamanlı 24 saatlik tahmin değildir.",
            file=sys.stderr,
        )
    result = service.predict(
        appointment_id,
        frozen_simulation=arguments.dondurulmus_simulasyon,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
