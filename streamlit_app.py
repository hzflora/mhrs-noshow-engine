"""MHRS Modül 3 - No-Show Motoru canlı demo arayüzü (Streamlit).

Çalıştırma (proje kökünde):
    .\\.venv\\Scripts\\python.exe -m streamlit run streamlit_app.py

Arayüz FastAPI katmanındaki ``ApiService`` sınıfını süreç içinde çağırır; yani
HTTP API ile aynı çekirdek kod (tahmin, çizelgeleme, simülasyon) çalışır.
Veritabanı salt okunur açılır, hiçbir kayıt yazılmaz. Yalnız sentetik veri.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from mhrs_noshow.api.exceptions import ApiError
from mhrs_noshow.api.schemas import (
    RecommendationRequest,
    SimulationRequest,
    aware,
)
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.data.repository import audited_frame, connect
from mhrs_noshow.features.schema import feature_frame
from mhrs_noshow.scheduling.fixtures import independent_day

ROOT = Path(__file__).resolve().parent
GUNLER = {
    0: "Pazar",
    1: "Pazartesi",
    2: "Salı",
    3: "Çarşamba",
    4: "Perşembe",
    5: "Cuma",
    6: "Cumartesi",
}
RISK_RENK = {"dusuk": "#2e7d32", "orta": "#f9a825", "yuksek": "#c62828"}
RISK_ETIKET = {"dusuk": "🟢 Düşük", "orta": "🟡 Orta", "yuksek": "🔴 Yüksek"}
METRIK_ADLARI = {
    "kapasite_kullanim_orani": "Kapasite kullanımı (oran)",
    "bos_doktor_dk": "Boş hekim süresi (dk)",
    "cakisma_sayisi": "Çakışma sayısı",
    "cakisma_orani": "Çakışma oranı",
    "fazla_mesai_dk": "Fazla mesai (dk)",
    "ortalama_bekleme_dk": "Ortalama bekleme (dk)",
    "toplam_bekleme_dk": "Toplam bekleme (dk)",
    "katilan_hasta": "Katılan hasta",
    "yedek_oneri_sayisi": "Yedek öneri sayısı",
    "atanamayan_talep": "Atanamayan talep",
    "planli_cakisma_cifti": "Planlı çakışma çifti",
    "ayni_saat_cift_gelme": "Aynı saatte çift gelme",
    "demo_maliyet": "Demo maliyet puanı",
}

st.set_page_config(
    page_title="MHRS No-Show Motoru",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# Kaynaklar (bir kez yüklenir)
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Model ve veri kaynağı yükleniyor...")
def get_service() -> ApiService:
    return ApiService(Settings.from_workspace())


def db_query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with connect(get_service().settings.database) as connection:
        return pd.read_sql_query(sql, connection, params=params)


@st.cache_data(show_spinner="Özellik görünümü denetleniyor...")
def feature_view() -> pd.DataFrame:
    with connect(get_service().settings.database) as connection:
        frame, _ = audited_frame(connection)
    return frame


@st.cache_data
def lookups() -> dict[str, pd.DataFrame]:
    return {
        "branslar": db_query("SELECT * FROM branslar ORDER BY brans_id"),
        "hastaneler": db_query(
            "SELECT hastane_id, hastane_adi, tur, ilce FROM hastaneler ORDER BY 1"
        ),
    }


def hhmm(value: datetime) -> str:
    return aware(value).strftime("%H:%M")


def run_api(call, *args, **kwargs):
    """ApiService hatalarını HTTP API'deki gibi kod + mesaj olarak göster."""
    try:
        return call(*args, **kwargs)
    except ApiError as error:
        st.error(f"**{error.status} {error.code}** - {error.message}")
    except ValueError as error:  # Pydantic doğrulama hataları (HTTP'de 422)
        st.error(f"**422 VALIDATION_ERROR** - {error}")
    return None


def risk_badge(probability: float | None, level: str | None) -> None:
    if probability is None:
        st.markdown("### ⚪ Risk bilinmiyor")
        return
    color = RISK_RENK.get(level or "", "#555")
    st.markdown(
        f"<div style='padding:14px;border-radius:10px;background:{color}22;"
        f"border:2px solid {color}'>"
        f"<span style='font-size:15px'>Gelmeme olasılığı</span><br>"
        f"<span style='font-size:42px;font-weight:700;color:{color}'>"
        f"%{probability * 100:.1f}</span><br>"
        f"<span style='font-size:18px'>{RISK_ETIKET.get(level or '', level)}"
        f" risk</span></div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Kenar çubuğu
# ---------------------------------------------------------------------------
service = get_service()
health = service.health()
metadata = service.provider.service.metadata if service.provider else {}

st.sidebar.title("🏥 MHRS No-Show")
st.sidebar.caption("Modül 3 · Gelmeme tahmini ve akıllı çizelgeleme")
SAYFALAR = [
    "🏠 Genel Bakış",
    "📊 Veri Analizi",
    "🧠 Risk Tahmini",
    "📅 Takvim ve Öneri",
    "🎲 A/B/C Simülasyonu",
    "🔗 Uçtan Uca Akış",
    "📈 Model Değerlendirme",
]
page = st.sidebar.radio("Bölüm", SAYFALAR, label_visibility="collapsed")
st.sidebar.divider()
if health.status == "ok":
    st.sidebar.success("Servis durumu: **ok**")
else:
    st.sidebar.error("Servis durumu: **degraded**")
st.sidebar.markdown(
    f"""
- Model: `{metadata.get("selected_model", "-")}`
- Sürüm: `{metadata.get("model_version", "-")}`
- Veri anı: `{health.data_snapshot_time:%Y-%m-%d %H:%M}`
"""
    if health.data_snapshot_time
    else "- Veri kaynağı hazır değil"
)
st.sidebar.caption(
    "⚠️ Yalnız sentetik eğitim/simülasyon verisi. Gerçek MHRS bağlantısı, "
    "kayıt yazma veya otomatik onay yoktur."
)

if service.provider is None or health.data_snapshot_time is None:
    st.error(
        "Model veya veritabanı yüklenemedi. README'deki bootstrap ve eğitim "
        "adımlarını tamamlayın (data/mhrs.db, models/noshow.joblib)."
    )
    st.stop()

SNAPSHOT = health.data_snapshot_time.replace(tzinfo=None)


# ---------------------------------------------------------------------------
# 1) Genel bakış
# ---------------------------------------------------------------------------
def page_overview() -> None:
    st.title("MHRS Akıllı Randevu - No-Show Motoru")
    st.markdown(
        "Randevuya **gelmeme olasılığını 24 saat önceden** tahmin eden model, bu "
        "riski kullanan **çakışmasız randevu önerisi** ve stratejileri karşılaştıran "
        "**Monte Carlo simülasyonu**. Aşağıdaki tüm sayılar bu oturumda canlı "
        "hesaplanır."
    )
    counts = db_query("SELECT durum, COUNT(*) AS adet FROM randevular GROUP BY durum")
    counts = dict(zip(counts["durum"], counts["adet"], strict=True))
    total = sum(counts.values())
    done = counts.get("GELDI", 0) + counts.get("GELMEDI", 0)
    sizes = db_query(
        "SELECT (SELECT COUNT(*) FROM hastalar) h, (SELECT COUNT(*) FROM doktorlar) d,"
        " (SELECT COUNT(*) FROM hastaneler) hs, (SELECT COUNT(*) FROM branslar) b"
    ).iloc[0]
    c = st.columns(5)
    c[0].metric("Randevu", f"{total:,}".replace(",", "."))
    c[1].metric("Hasta", int(sizes["h"]))
    c[2].metric("Doktor", int(sizes["d"]))
    c[3].metric("Hastane / Branş", f"{int(sizes['hs'])} / {int(sizes['b'])}")
    c[4].metric(
        "Gelmeme oranı", f"%{100 * counts.get('GELMEDI', 0) / max(done, 1):.1f}"
    )

    st.subheader("Mimari akış")
    st.graphviz_chart(
        """
        digraph {
          rankdir=LR; node [shape=box style="rounded,filled" fillcolor="#eef3fb"
          fontname="Helvetica"];
          db [label="Sentetik SQLite\\n(mhrs-veri v1.2)"];
          feat [label="Özellik çıkarımı\\n14 özellik, sızıntı denetimi"];
          model [label="ML modeli\\nLogReg / RandomForest"];
          risk [label="Risk servisi\\n24 saat kuralı"];
          sched [label="Çizelgeleme motoru\\nA klasik · B risk-duyarlı"];
          sim [label="Monte Carlo\\nA/B/C simülasyonu"];
          api [label="FastAPI + Streamlit\\n(Grup 5/6 entegrasyonu)" fillcolor="#fff3e0"];
          db -> feat -> model -> risk -> sched -> api; sched -> sim -> api;
        }
        """
    )

    left, right = st.columns(2)
    with left:
        st.subheader("Model kimliği")
        info = service.model_info()
        st.markdown(
            f"""
| Alan | Değer |
|---|---|
| Seçilen model | `{info.model_name}` |
| Sürüm | `{info.model_version}` |
| Tahmin ufku | {info.prediction_horizon_hours} saat |
| Risk bantları | < {info.risk_labels.low_threshold:.2f} düşük · \
< {info.risk_labels.high_threshold:.2f} orta · üstü yüksek |
| Eğitim son randevu | {metadata.get("training_last_appointment", "-")} |
"""
        )
    with right:
        st.subheader("Model girdileri (14 özellik)")
        st.dataframe(
            pd.DataFrame({"özellik": info.supported_features}),
            hide_index=True,
            height=250,
        )
        st.caption(
            "Hasta/randevu kimliği, hava durumu, hatırlatma ve teyit bilgisi **model "
            "girdisi değildir** (gelecek bilgisi sızıntısı önlenir)."
        )
    with st.expander("Sınırlamalar"):
        for item in info.limitations:
            st.markdown(f"- {item}")


# ---------------------------------------------------------------------------
# 2) Veri analizi
# ---------------------------------------------------------------------------
def rate_chart(frame: pd.DataFrame, column: str, title: str, sort=None) -> alt.Chart:
    grouped = (
        frame.groupby(column)["hedef_gelmedi"]
        .agg(oran="mean", adet="size")
        .reset_index()
    )
    grouped["oran"] *= 100
    return (
        alt.Chart(grouped, title=title)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X(f"{column}:N", sort=sort, title=None),
            y=alt.Y("oran:Q", title="Gelmeme oranı (%)"),
            color=alt.Color("oran:Q", scale=alt.Scale(scheme="orangered"), legend=None),
            tooltip=[column, alt.Tooltip("oran:Q", format=".1f"), "adet"],
        )
        .properties(height=260)
    )


def page_data() -> None:
    st.title("📊 Sentetik veri analizi")
    frame = feature_view()
    done = frame[frame["durum"].isin(["GELDI", "GELMEDI"])].copy()
    done["hedef_gelmedi"] = done["hedef_gelmedi"].astype(float)
    b = lookups()["branslar"].set_index("brans_id")["brans_adi"]
    done["brans"] = done["brans_id"].map(b)
    done["gun"] = done["haftanin_gunu"].map(GUNLER)
    done["bekleme"] = pd.cut(
        done["bekleme_gun"],
        [-1, 3, 7, 14, 30, 60, 10_000],
        labels=["0-3", "4-7", "8-14", "15-30", "31-60", "60+"],
    )
    done["gecmis_gelmeme"] = (
        done["onceki_gelmeme_sayisi"]
        .clip(upper=3)
        .map({0: "0", 1: "1", 2: "2", 3: "3+"})
    )
    st.caption(
        f"{len(done):,} sonuçlanmış randevu · görünüm `v_noshow_ozellikleri` · "
        "geçmiş sayaçları bağımsız sorguyla denetlendi."
    )
    c1, c2 = st.columns(2)
    c1.altair_chart(
        rate_chart(
            done,
            "bekleme",
            "Bekleme süresine göre (gün)",
            ["0-3", "4-7", "8-14", "15-30", "31-60", "60+"],
        ),
        use_container_width=True,
    )
    c2.altair_chart(
        rate_chart(done, "gecmis_gelmeme", "Önceki gelmeme sayısına göre"),
        use_container_width=True,
    )
    c3, c4 = st.columns(2)
    c3.altair_chart(
        rate_chart(done, "saat", "Randevu saatine göre"), use_container_width=True
    )
    c4.altair_chart(
        rate_chart(
            done,
            "gun",
            "Haftanın gününe göre",
            [GUNLER[i] for i in (1, 2, 3, 4, 5, 6, 0)],
        ),
        use_container_width=True,
    )
    st.altair_chart(
        rate_chart(done, "brans", "Branşa göre", "-y"), use_container_width=True
    )
    with st.expander("Aylık randevu durumu"):
        monthly = db_query(
            "SELECT substr(randevu_zamani,1,7) ay, durum, COUNT(*) adet "
            "FROM randevular GROUP BY 1,2 ORDER BY 1"
        )
        st.altair_chart(
            alt.Chart(monthly)
            .mark_bar()
            .encode(
                x="ay:N", y="adet:Q", color="durum:N", tooltip=["ay", "durum", "adet"]
            )
            .properties(height=280),
            use_container_width=True,
        )


# ---------------------------------------------------------------------------
# 3) Risk tahmini
# ---------------------------------------------------------------------------
def predict_frame(frame: pd.DataFrame) -> pd.Series:
    pipeline = service.provider.service.pipeline
    return pd.Series(
        pipeline.predict_proba(feature_frame(frame))[:, 1], index=frame.index
    )


def classify(probability: float) -> str:
    return service.provider.service.risk_bands.classify(probability)


@st.cache_data(show_spinner="Bekleyen randevular skorlanıyor...")
def pending_scores() -> pd.DataFrame:
    frame = feature_view()
    last = pd.Timestamp(metadata["training_last_appointment"])
    eligible = frame[
        frame["durum"].eq("BEKLIYOR")
        & frame["randevu_zamani"].gt(SNAPSHOT)
        & frame["cifte_randevu"].eq(0)
        & frame["olusturma_zamani"].le(frame["tahmin_zamani"])
        & frame["tahmin_zamani"].gt(last)
    ].copy()
    eligible["olasilik"] = predict_frame(eligible)
    eligible["risk"] = eligible["olasilik"].map(classify)
    return eligible.sort_values("olasilik", ascending=False)


def model_explanation() -> pd.DataFrame | None:
    pipeline = service.provider.service.pipeline
    names = pipeline.named_steps["preprocessing"].get_feature_names_out()
    estimator = pipeline.named_steps["model"]
    if hasattr(estimator, "coef_"):
        values, kind = estimator.coef_[0], "Katsayı (log-odds)"
    elif hasattr(estimator, "feature_importances_"):
        values, kind = estimator.feature_importances_, "Önem"
    else:
        return None
    result = pd.DataFrame({"özellik": names, "değer": values, "tür": kind})
    result["özellik"] = result["özellik"].str.replace(
        r"^(numeric|categorical)__", "", regex=True
    )
    return result


def page_risk() -> None:
    st.title("🧠 Gelmeme riski tahmini")
    tab1, tab2, tab3 = st.tabs(
        ["Senaryo hesaplayıcı", "Randevu sorgula (24 saat kuralı)", "Riskli randevular"]
    )
    frame = feature_view()
    done = frame[frame["durum"].isin(["GELDI", "GELMEDI"])]
    lk = lookups()
    branches = lk["branslar"].set_index("brans_id")["brans_adi"].to_dict()
    hospitals = lk["hastaneler"].set_index("hastane_id")["hastane_adi"].to_dict()

    with tab1:
        st.caption(
            "Kayıtlı joblib pipeline'ı ile 'what-if' hesabı: özellikleri değiştirin, "
            "olasılık anında yeniden hesaplanır."
        )
        left, right = st.columns([3, 2])
        with left:
            a, b, c = st.columns(3)
            yas = a.slider("Yaş", 0, 95, int(done["yas"].median()))
            cinsiyet = b.radio("Cinsiyet", ["K", "E"], horizontal=True)
            kronik = c.toggle("Kronik hastalık", value=False)
            a, b, c = st.columns(3)
            bekleme = a.slider(
                "Bekleme (gün)", 0, 90, int(done["bekleme_gun"].median())
            )
            saat = b.slider("Randevu saati", 8, 16, 10)
            gun = c.selectbox("Gün", [1, 2, 3, 4, 5], format_func=GUNLER.get, index=0)
            a, b, c = st.columns(3)
            mesafe = a.slider(
                "Mesafe (km)", 0.0, 60.0, float(done["mesafe_km"].median())
            )
            tatil = b.toggle("Tatile yakın", value=False)
            kaynak = c.selectbox(
                "Rezervasyon kaynağı", ["NORMAL", "YEDEK_LISTE", "CHATBOT"]
            )
            a, b, c = st.columns(3)
            onceki = a.number_input("Önceki randevu", 0, 50, 3)
            gelmeme = b.number_input("Önceki gelmeme", 0, 50, 0)
            iptal = c.number_input("Önceki iptal", 0, 50, 0)
            a, b = st.columns(2)
            brans = a.selectbox("Branş", list(branches), format_func=branches.get)
            hastane = b.selectbox("Hastane", list(hospitals), format_func=hospitals.get)
        row = {
            "yas": yas,
            "kronik_var": int(kronik),
            "bekleme_gun": bekleme,
            "saat": saat,
            "tatil_yakin": int(tatil),
            "mesafe_km": mesafe,
            "onceki_randevu_sayisi": max(onceki, gelmeme + iptal),
            "onceki_gelmeme_sayisi": gelmeme,
            "onceki_iptal_sayisi": iptal,
            "cinsiyet": cinsiyet,
            "brans_id": brans,
            "hastane_id": hastane,
            "haftanin_gunu": gun,
            "kaynak": kaynak,
        }
        base = pd.DataFrame([row])
        probability = float(predict_frame(base).iloc[0])
        with right:
            risk_badge(probability, classify(probability))
            st.write("")
            sweep_name = st.selectbox(
                "Duyarlılık: tek özelliği değiştir",
                ["bekleme_gun", "onceki_gelmeme_sayisi", "yas", "mesafe_km", "saat"],
            )
            ranges = {
                "bekleme_gun": range(0, 91, 3),
                "onceki_gelmeme_sayisi": range(0, 11),
                "yas": range(0, 96, 5),
                "mesafe_km": range(0, 61, 3),
                "saat": range(8, 17),
            }
            sweep = pd.DataFrame([row] * len(ranges[sweep_name]))
            sweep[sweep_name] = list(ranges[sweep_name])
            if sweep_name == "onceki_gelmeme_sayisi":
                sweep["onceki_randevu_sayisi"] = (
                    sweep[["onceki_randevu_sayisi", "onceki_gelmeme_sayisi"]].max(
                        axis=1
                    )
                    + iptal
                )
            sweep["olasilik"] = predict_frame(sweep) * 100
            st.altair_chart(
                alt.Chart(sweep)
                .mark_line(point=True, color="#c62828")
                .encode(
                    x=alt.X(f"{sweep_name}:Q"),
                    y=alt.Y("olasilik:Q", title="Gelmeme olasılığı (%)"),
                    tooltip=[sweep_name, alt.Tooltip("olasilik:Q", format=".1f")],
                )
                .properties(height=220),
                use_container_width=True,
            )
        explanation = model_explanation()
        if explanation is not None:
            with st.expander("Model neye bakıyor? (en etkili 15 özellik)"):
                top = explanation.reindex(
                    explanation["değer"].abs().sort_values(ascending=False).index
                ).head(15)
                st.altair_chart(
                    alt.Chart(top)
                    .mark_bar()
                    .encode(
                        x=alt.X("değer:Q", title=top["tür"].iloc[0]),
                        y=alt.Y("özellik:N", sort="-x", title=None),
                        color=alt.condition(
                            "datum.değer > 0",
                            alt.value("#c62828"),
                            alt.value("#2e7d32"),
                        ),
                    )
                    .properties(height=380),
                    use_container_width=True,
                )
                st.caption("Pozitif katsayı gelmeme riskini artırır, negatif azaltır.")

    with tab2:
        st.caption(
            "Asıl servis davranışı: tahmin yalnız randevudan **24 saat önceki** anda "
            f"yapılır. Sentetik veri anı **{SNAPSHOT:%Y-%m-%d %H:%M}** sabittir."
        )
        pending = frame[
            frame["durum"].eq("BEKLIYOR") & frame["randevu_zamani"].gt(SNAPSHOT)
        ].sort_values("randevu_zamani")
        options = pending["randevu_id"].astype(int).tolist()
        default = options.index(5512) if 5512 in options else 0
        appointment = st.selectbox(
            "Bekleyen randevu",
            options,
            index=default,
            format_func=lambda i: (
                f"#{i} · "
                f"{pending.loc[pending['randevu_id'] == i, 'randevu_zamani'].iloc[0]:%d.%m.%Y %H:%M}"
            ),
        )
        result = run_api(service.risk, appointment)
        if result is not None:
            a, b = st.columns([2, 3])
            with a:
                risk_badge(result.probability, result.risk_level)
            with b:
                st.markdown(
                    f"""
- **status:** `{result.status}`
- **reason_code:** `{result.reason_code}`
- **açıklama:** {result.reason}
- **tahmin anı:** {result.prediction_time:%Y-%m-%d %H:%M}
"""
                )
                if result.status == "risk_unknown":
                    st.info(
                        "`probability=null` sıfır olasılık değildir: servis geleceği "
                        "varsaymaz ve sayı uydurmaz."
                    )
            with st.expander("API yanıtı (JSON)"):
                st.json(result.model_dump(mode="json"))
        st.divider()
        if st.toggle("Dondurulmuş simülasyon ile skorla (yalnız demo)"):
            try:
                frozen = service.provider.service.predict(
                    appointment, frozen_simulation=True
                )
                a, b = st.columns([2, 3])
                with a:
                    risk_badge(frozen["probability"], frozen["risk_level"])
                b.warning(
                    "Gelecekteki randevunun 24 saat önceki anı, mevcut geçmişin "
                    "değişmediği varsayımıyla oynatıldı. Gerçek zamanlı tahmin değildir."
                )
            except ValueError as error:
                st.error(str(error))

    with tab3:
        scores = pending_scores()
        st.caption(
            f"Veri anından sonraki {len(scores)} uygun bekleyen randevu, dondurulmuş "
            "simülasyonla toplu skorlandı (en riskliden aza). Operasyon kararı değildir."
        )
        bands = scores["risk"].value_counts()
        c = st.columns(3)
        for col, key in zip(c, ["yuksek", "orta", "dusuk"], strict=True):
            col.metric(RISK_ETIKET[key], int(bands.get(key, 0)))
        table = scores.assign(
            brans=scores["brans_id"].map(branches),
            zaman=scores["randevu_zamani"].dt.strftime("%d.%m.%Y %H:%M"),
            risk=scores["risk"].map(RISK_ETIKET),
        )[
            [
                "randevu_id",
                "zaman",
                "brans",
                "yas",
                "bekleme_gun",
                "onceki_gelmeme_sayisi",
                "olasilik",
                "risk",
            ]
        ]
        st.dataframe(
            table,
            hide_index=True,
            use_container_width=True,
            column_config={
                "olasilik": st.column_config.ProgressColumn(
                    "Gelmeme olasılığı", format="%.2f", min_value=0, max_value=1
                )
            },
        )


# ---------------------------------------------------------------------------
# 4) Takvim ve öneri
# ---------------------------------------------------------------------------
def slot_chart(
    rows: pd.DataFrame, color_field: str, scale: alt.Scale, y: str
) -> alt.Chart:
    return (
        alt.Chart(rows)
        .mark_bar(stroke="white", strokeWidth=1)
        .encode(
            x=alt.X("start:T", title="Saat", axis=alt.Axis(format="%H:%M")),
            x2="end:T",
            y=alt.Y(f"{y}:N", title=None),
            color=alt.Color(f"{color_field}:N", scale=scale, title=None),
            tooltip=[alt.Tooltip("start:T", format="%H:%M"), color_field],
        )
        .properties(height=90 if rows[y].nunique() == 1 else 60 * rows[y].nunique())
    )


def page_schedule() -> None:
    st.title("📅 Doktor takvimi ve çakışmasız öneri")
    calendars = db_query(
        "SELECT t.doktor_id, t.tarih, d.unvan || ' ' || d.ad || ' ' || d.soyad AS doktor,"
        " b.brans_id, b.brans_adi, h.hastane_adi, t.toplam_slot "
        "FROM doktor_takvimi t JOIN doktorlar d USING(doktor_id) "
        "JOIN branslar b ON b.brans_id=d.brans_id "
        "JOIN hastaneler h ON h.hastane_id=d.hastane_id "
        "WHERE t.tarih >= ? AND t.calisiyor=1 AND d.aktif=1 "
        "ORDER BY t.tarih, t.doktor_id",
        (SNAPSHOT.date().isoformat(),),
    )
    if calendars.empty:
        st.warning("Veri anından sonra takvim kaydı yok.")
        return
    doctors = calendars.drop_duplicates("doktor_id").set_index("doktor_id")
    ids = doctors.index.tolist()
    a, b = st.columns(2)
    doctor = a.selectbox(
        "Doktor",
        ids,
        index=ids.index(15) if 15 in ids else 0,
        format_func=lambda i: (
            f"#{i} {doctors.loc[i, 'doktor']} · {doctors.loc[i, 'brans_adi']}"
        ),
    )
    days = calendars.loc[calendars["doktor_id"] == doctor, "tarih"].tolist()
    day = b.selectbox(
        "Gün", days, index=days.index("2026-11-09") if "2026-11-09" in days else 0
    )
    schedule = run_api(service.schedule, doctor, pd.Timestamp(day).date())
    if schedule is None:
        return
    cap = schedule.capacity
    c = st.columns(5)
    c[0].metric("Slot", cap.computed_slots, help=f"{schedule.slot_minutes} dk")
    c[1].metric("Aktif randevu", cap.active_bookings)
    c[2].metric("Boş slot", cap.free_slots)
    c[3].metric("İptal", cap.cancelled_bookings)
    c[4].metric(
        "Plan doluluğu",
        f"%{100 * (cap.scheduled_occupancy or 0):.0f}",
    )
    rows = pd.DataFrame(
        {
            "start": [s.start.replace(tzinfo=None) for s in schedule.slots],
            "end": [s.end.replace(tzinfo=None) for s in schedule.slots],
            "durum": [
                {"occupied": "Dolu", "free": "Boş", "past": "Geçmiş"}[s.status]
                for s in schedule.slots
            ],
            "takvim": "Takvim",
        }
    )
    st.altair_chart(
        slot_chart(
            rows,
            "durum",
            alt.Scale(
                domain=["Dolu", "Boş", "Geçmiş"],
                range=["#90a4ae", "#43a047", "#e0e0e0"],
            ),
            "takvim",
        ),
        use_container_width=True,
    )
    st.caption(
        f"Mesai {hhmm(schedule.hours.start)}-{hhmm(schedule.hours.end)} · mola: "
        + ", ".join(f"{hhmm(p.start)}-{hhmm(p.end)}" for p in schedule.breaks)
        + " · kaynak `sqlite_sentetik`"
    )

    st.subheader("Hasta için öneri al")
    branch_id = int(doctors.loc[doctor, "brans_id"])
    a, b, c = st.columns([2, 1, 1])
    patient = a.number_input("Hasta ID", min_value=1, value=556, step=1)
    limit = b.slider("Öneri sayısı", 1, 10, 5)
    risk_aware = c.toggle("Risk-duyarlı (B)", value=True)
    if st.button("Öneri üret", type="primary"):
        body = RecommendationRequest(
            patient_id=int(patient),
            doctor_id=int(doctor),
            branch_id=branch_id,
            date=pd.Timestamp(day).date(),
            decision_time=aware(SNAPSHOT),
            risk_aware=risk_aware,
            limit=limit,
        )
        response = run_api(service.recommend, body)
        if response is not None:
            st.success(response.reason)
            proposals = pd.DataFrame(
                [
                    {
                        "sıra": i + 1,
                        "saat": f"{hhmm(p.window.start)}-{hhmm(p.window.end)}",
                        "tür": p.kind,
                        "komşu yükü": p.pressure,
                        "insan onayı": "gerekli" if p.requires_human_approval else "-",
                        "gerekçe": p.reason,
                    }
                    for i, p in enumerate(response.proposals)
                ]
            )
            st.dataframe(proposals, hide_index=True, use_container_width=True)
            st.caption(
                "Öneriler birbirinin alternatifidir; hiçbir kayıt yazılmaz ve otomatik "
                "onay yoktur. Kaynak veride komşu riskleri henüz bilinmiyorsa motor "
                "klasik sıralamaya döner (olasılık uydurulmaz)."
            )
            with st.expander("API yanıtı (JSON)"):
                st.json(response.model_dump(mode="json"))


# ---------------------------------------------------------------------------
# 5) A/B/C simülasyonu
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Monte Carlo simülasyonu çalışıyor...")
def simulate(seed, repeats, risk_offset, capacity, common_shock, service_scale) -> dict:
    response = get_service().compare(
        SimulationRequest(
            scenario_id="independent-day-v1",
            seed=seed,
            repeats=repeats,
            risk_offset=risk_offset,
            capacity=capacity,
            common_shock=common_shock,
            service_scale=service_scale,
        )
    )
    return response.model_dump(mode="json")


def page_simulation() -> None:
    st.title("🎲 A/B/C strateji simülasyonu")
    st.markdown(
        "**A** ilk boş slot (klasik) · **B** düşük komşu yükü (risk-duyarlı) · "
        "**C** kontrollü yedek taslağı (insan onayı gerekir). Bağımsız sentetik gün: "
        "28 slot, 23 aktif randevu, 8 aday. Riskler senaryo girdisidir."
    )
    with st.form("sim"):
        c = st.columns(3)
        seed = c[0].number_input("Seed", 0, 2**32 - 1, 42)
        repeats = c[1].slider("Tekrar (gün)", 20, 1000, 200, step=20)
        risk_offset = c[2].slider("Risk kaydırma", -0.5, 0.5, 0.0, 0.05)
        c = st.columns(3)
        capacity = c[0].radio("Sanal hekim", [1, 2], horizontal=True)
        common_shock = c[1].slider("Ortak gün şoku", 0.0, 1.0, 0.0, 0.05)
        service_scale = c[2].slider("Hizmet süresi çarpanı", 0.5, 2.0, 1.0, 0.1)
        st.form_submit_button("Simülasyonu çalıştır", type="primary")
    result = run_api(
        simulate,
        int(seed),
        int(repeats),
        float(risk_offset),
        int(capacity),
        float(common_shock),
        float(service_scale),
    )
    if result is None:
        return
    metrics = pd.DataFrame(result["metrics"])
    pivot = metrics.pivot(index="metrik", columns="strateji", values="ortalama")
    key = [
        "katilan_hasta",
        "bos_doktor_dk",
        "ortalama_bekleme_dk",
        "cakisma_sayisi",
        "fazla_mesai_dk",
        "demo_maliyet",
    ]
    cols = st.columns(len(key))
    for col, name in zip(cols, key, strict=True):
        if name not in pivot.index:
            continue
        values = pivot.loc[name]
        col.markdown(f"**{METRIK_ADLARI[name]}**")
        for strategy in values.index:
            delta = None
            if strategy != "A" and "A" in values.index:
                delta = f"{values[strategy] - values['A']:+.2f}"
            col.metric(
                strategy,
                f"{values[strategy]:.2f}",
                delta,
                delta_color="normal" if name == "katilan_hasta" else "inverse",
            )

    chosen = st.multiselect(
        "Grafik metrikleri",
        list(pivot.index),
        default=[
            m
            for m in ["bos_doktor_dk", "ortalama_bekleme_dk", "demo_maliyet"]
            if m in pivot.index
        ],
        format_func=lambda m: METRIK_ADLARI.get(m, m),
    )
    if chosen:
        data = metrics[metrics["metrik"].isin(chosen)].copy()
        data["metrik_ad"] = data["metrik"].map(lambda m: METRIK_ADLARI.get(m, m))
        data["alt"] = data["ortalama"] - 1.96 * data["mc_standart_hata"]
        data["ust"] = data["ortalama"] + 1.96 * data["mc_standart_hata"]
        bars = (
            alt.Chart()
            .mark_bar()
            .encode(
                x=alt.X("strateji:N", title=None),
                y=alt.Y("ortalama:Q", title=None),
                color=alt.Color(
                    "strateji:N",
                    scale=alt.Scale(
                        domain=["A", "B", "C"], range=["#78909c", "#1e88e5", "#8e24aa"]
                    ),
                ),
                tooltip=[
                    "strateji",
                    alt.Tooltip("ortalama:Q", format=".2f"),
                    alt.Tooltip("gun_p05:Q", format=".2f"),
                    alt.Tooltip("gun_p95:Q", format=".2f"),
                ],
            )
        )
        errors = (
            alt.Chart().mark_errorbar().encode(x="strateji:N", y="alt:Q", y2="ust:Q")
        )
        st.altair_chart(
            alt.layer(bars, errors, data=data)
            .properties(width=180, height=220)
            .facet(column=alt.Column("metrik_ad:N", title=None))
            .resolve_scale(y="independent"),
        )

    st.subheader("Planlar")
    state, _ = independent_day(float(risk_offset))
    timeline = []
    for booking in state.bookings:
        if booking.cancelled:
            continue
        for strategy in ("A", "B", "C"):
            timeline.append(
                {
                    "strateji": strategy,
                    "start": booking.window.start,
                    "end": booking.window.end,
                    "tür": f"Mevcut (p={booking.risk.probability:.2f})",
                    "grup": "Mevcut randevu",
                }
            )
    for plan in result["planning"]:
        for p in plan["proposals"]:
            start = datetime.fromisoformat(p["window"]["start"]).replace(tzinfo=None)
            end = datetime.fromisoformat(p["window"]["end"]).replace(tzinfo=None)
            timeline.append(
                {
                    "strateji": plan["strategy"],
                    "start": start,
                    "end": end,
                    "tür": f"{p['request_id']} {p['kind']}",
                    "grup": "Normal öneri"
                    if p["kind"] == "NORMAL"
                    else "Yedek taslağı",
                }
            )
    tl = pd.DataFrame(timeline)
    st.altair_chart(
        alt.Chart(tl)
        .mark_bar(stroke="white", strokeWidth=1)
        .encode(
            x=alt.X("start:T", title="Saat", axis=alt.Axis(format="%H:%M")),
            x2="end:T",
            y=alt.Y("strateji:N", title=None),
            yOffset=alt.YOffset(
                "grup:N", sort=["Mevcut randevu", "Normal öneri", "Yedek taslağı"]
            ),
            color=alt.Color(
                "grup:N",
                scale=alt.Scale(
                    domain=["Mevcut randevu", "Normal öneri", "Yedek taslağı"],
                    range=["#cfd8dc", "#43a047", "#ff7043"],
                ),
                title=None,
            ),
            tooltip=["strateji", "tür", alt.Tooltip("start:T", format="%H:%M")],
        )
        .properties(height=260),
        use_container_width=True,
    )
    summary = pd.DataFrame(
        [
            {
                "strateji": plan["strategy"],
                "normal": sum(p["kind"] == "NORMAL" for p in plan["proposals"]),
                "yedek taslağı": sum(
                    p["kind"] == "YEDEK_SIMULASYON" for p in plan["proposals"]
                ),
                "atanamayan": plan["unassigned_count"],
            }
            for plan in result["planning"]
        ]
    )
    st.dataframe(summary, hide_index=True)
    with st.expander("Monte Carlo farkları (strateji - A, %95 MC aralığı)"):
        st.dataframe(
            pd.DataFrame(result["differences"]),
            hide_index=True,
            use_container_width=True,
        )
    with st.expander("Varsayımlar"):
        for item in result["assumptions"]:
            st.markdown(f"- {item}")


# ---------------------------------------------------------------------------
# 6) Uçtan uca akış
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Bağımsız fixture kuruluyor ve model çalıştırılıyor...")
def e2e_demo() -> dict:
    from mhrs_noshow.demo.service import build_demo

    return build_demo(get_service()).model_dump(mode="json")


def page_e2e() -> None:
    st.title("🔗 Uçtan uca akış: model → risk → öneri")
    st.markdown(
        "Kohortlardan kopyalanmamış bağımsız fixture (`independent-e2e-v1`) geçici "
        "bir SQLite'a kurulur; **kayıtlı model** gerçek tahmin üretir ve bu risk "
        "çizelgeleme motoruna aktarılır. Kaynak veritabanı değişmez."
    )
    demo = run_api(e2e_demo)
    if demo is None:
        return
    flow = demo["independent_model_flow"]
    pred = flow["prediction"]
    st.subheader("1 · Özellikler (tahmin kesimi: 24 saat önce)")
    c1, c2 = st.columns([3, 2])
    c1.dataframe(
        pd.DataFrame(
            flow["feature_values"].items(), columns=["özellik", "değer"]
        ).astype(str),
        hide_index=True,
        use_container_width=True,
        height=300,
    )
    with c2:
        st.subheader("2 · Model tahmini")
        risk_badge(pred["probability"], pred["risk_level"])
        st.caption(
            f"Hedef randevu 07.01.2030 09:00 · tahmin anı "
            f"{pred['prediction_time'][:16].replace('T', ' ')} · sürüm "
            f"`{pred['model_version']}`"
        )
    st.subheader("3 · Çizelgeleme motorunun gördüğü riskler")
    risks = pd.DataFrame(
        [
            {
                "randevu": r["appointment_id"],
                "olasılık": r["probability"],
                "risk": RISK_ETIKET.get(r["risk_level"], r["risk_level"]),
            }
            for r in flow["engine_input_risks"]
        ]
    )
    st.dataframe(risks, hide_index=True)
    st.subheader("4 · Klasik vs risk-duyarlı öneri")
    c1, c2 = st.columns(2)
    for col, key, title in (
        (c1, "chronological_recommendation", "A · Kronolojik (ilk boş)"),
        (c2, "risk_aware_recommendation", "B · Risk-duyarlı (düşük komşu yükü)"),
    ):
        rec = flow[key]
        with col:
            st.markdown(f"**{title}**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "saat": p["window"]["start"][11:16],
                            "komşu yükü": p["pressure"],
                            "gerekçe": p["reason"],
                        }
                        for p in rec["proposals"]
                    ]
                ),
                hide_index=True,
                use_container_width=True,
            )
    st.subheader("5 · Reddedilen saatler (sert kısıtlar)")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "saat": c["window"]["start"][11:16],
                    "red kodları": ", ".join(c["rejection_codes"]),
                }
                for c in flow["conflicts"]
            ]
        ),
        hide_index=True,
    )
    st.info(flow["handoff_explanation"])
    with st.expander("Tam demo yanıtı (JSON)"):
        st.json(demo, expanded=False)


# ---------------------------------------------------------------------------
# 7) Model değerlendirme
# ---------------------------------------------------------------------------
def page_evaluation() -> None:
    st.title("📈 Model değerlendirme")
    report_path = ROOT / "reports" / "egitim.json"
    if not report_path.exists():
        st.warning("reports/egitim.json bulunamadı.")
        return
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report_version = report.get("metadata", {}).get("model_version")
    if report_version != metadata.get("model_version"):
        st.caption(
            f"Not: rapor sürümü `{report_version}`, yüklü model sürümü "
            f"`{metadata.get('model_version')}` (aynı kod ve tohumla yerelde eğitildi)."
        )
    split = report.get("dis_ayrim", {})
    st.markdown(
        f"Kronolojik ayrım: son ~%20 test · seçim kuralı: *{report.get('secim_kurali')}* "
        f"· seçilen: **{report['metadata']['selected_model']}**"
    )
    if split:
        with st.expander("Ayrım ayrıntıları"):
            st.json(split)
    tests = report["test_metrikleri"]
    names = {
        "roc_auc": "ROC-AUC",
        "pr_auc_ap": "PR-AUC (AP)",
        "brier_score": "Brier",
        "precision": "Precision@0.50",
        "recall": "Recall@0.50",
        "f1": "F1@0.50",
    }
    table = pd.DataFrame(
        {model: {names[k]: v[k] for k in names} for model, v in tests.items()}
    )
    a, b = st.columns([3, 2])
    a.dataframe(table.style.format("{:.3f}"), use_container_width=True)
    with b:
        selected = report["metadata"]["selected_model"]
        (tn, fp), (fn, tp) = tests[selected]["confusion_matrix"]
        cm = pd.DataFrame(
            [
                ["Geldi", "Geldi", tn],
                ["Geldi", "Gelmedi", fp],
                ["Gelmedi", "Geldi", fn],
                ["Gelmedi", "Gelmedi", tp],
            ],
            columns=["gerçek", "tahmin", "adet"],
        )
        base = alt.Chart(
            cm, title=f"Karışıklık matrisi ({selected}, eşik 0.50)"
        ).encode(x="tahmin:N", y="gerçek:N")
        st.altair_chart(
            base.mark_rect().encode(
                color=alt.Color("adet:Q", legend=None, scale=alt.Scale(scheme="blues"))
            )
            + base.mark_text(fontSize=18).encode(text="adet:Q"),
            use_container_width=True,
        )
    st.caption(
        f"Test pozitif oranı %{100 * report['test_pozitif_orani']:.1f}; sabit oran "
        f"Brier'i {report['test_sabit_olasilik_brier']:.4f}. Model sıralama yapıyor "
        "(ROC-AUC ~0.70) fakat 0.50 eşiği operasyon için uygun değil; risk bantları "
        "klinik doğrulaması olmayan demo ayarlarıdır."
    )
    images = sorted((ROOT / "reports" / "degerlendirme" / "grafikler").glob("*.png"))
    if images:
        st.subheader("Kalibrasyon ve risk grupları")
        cols = st.columns(2)
        for i, image in enumerate(images):
            cols[i % 2].image(
                str(image),
                caption=image.stem.replace("_", " "),
                use_container_width=True,
            )


PAGES = {
    SAYFALAR[0]: page_overview,
    SAYFALAR[1]: page_data,
    SAYFALAR[2]: page_risk,
    SAYFALAR[3]: page_schedule,
    SAYFALAR[4]: page_simulation,
    SAYFALAR[5]: page_e2e,
    SAYFALAR[6]: page_evaluation,
}
PAGES[page]()
