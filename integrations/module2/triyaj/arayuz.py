"""MHRS Ön Değerlendirme ve Poliklinik Yönlendirme Asistanı.

Çalıştırma:
    streamlit run triyaj/arayuz.py
"""

from __future__ import annotations

from dataclasses import dataclass
import datetime as dt
import sys
from pathlib import Path

_PROJE_KOKU = str(Path(__file__).resolve().parent.parent)
if _PROJE_KOKU not in sys.path:
    sys.path.insert(0, _PROJE_KOKU)

import pandas as pd
import streamlit as st

from triyaj.servis import TriyajServisi
from triyaj.veri import brans_ozetlerini_getir, ornek_hastalari_getir

st.set_page_config(
    page_title="MHRS | Ön Değerlendirme",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        html, body, [class*="css"] {
            font-size: 15.5px;
            color: #17212B;
        }
        .stApp {
            background-color: #EAECEF;
        }
        header[data-testid="stHeader"] {
            background-color: transparent !important;
            height: 2.2rem !important;
        }
        div[data-testid="stElementContainer"]:has(style) {
            display: none !important;
        }
        .block-container {
            padding-top: 1.2rem !important;
            padding-bottom: 1.5rem !important;
            padding-left: 2.2rem !important;
            padding-right: 2.2rem !important;
            max-width: 1020px !important;
            margin-left: auto !important;
            margin-right: auto !important;
        }
        div[data-testid="stBottom"],
        div[data-testid="stBottomBlockContainer"] {
            background-color: #EAECEF !important;
        }
        div[data-testid="stBottomBlockContainer"] {
            max-width: 1020px !important;
            margin-left: auto !important;
            margin-right: auto !important;
            padding-left: 2.2rem !important;
            padding-right: 2.2rem !important;
            padding-top: 0.4rem !important;
            padding-bottom: 1.1rem !important;
        }

        /* =========================================================
           SIDEBAR: 3 AYRI CONTAINER (BRAND / NAV / BOTTOM)
           ========================================================= */
        section[data-testid="stSidebar"] {
            background-color: #E1E5EA;
            border-right: 1px solid #CDD4DC;
        }
        section[data-testid="stSidebar"] > div {
            height: 100vh;
            display: flex;
            flex-direction: column;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
            flex: 1;
            display: flex;
            flex-direction: column;
            padding: 1.4rem 1.1rem 1.4rem 1.1rem !important;
        }
        /* Yalnızca en dış dikey blok 100% yüksekliğe uzanır; iç bloklar doğal yükseklikte kalır */
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div {
            height: 100%;
            display: flex;
            flex-direction: column;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {
            height: 100%;
            display: flex;
            flex-direction: column;
            gap: 1.1rem !important;
        }
        .st-key-sb_brand {
            padding: 0.15rem 0.35rem 0.25rem 0.35rem;
        }
        .sb-org {
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
            color: #46586B;
            margin: 0 0 0.15rem 0;
        }
        .sb-title {
            font-size: 1.18rem;
            font-weight: 700;
            color: #111C27;
            margin: 0;
            letter-spacing: -0.015em;
        }
        .st-key-sb_nav [data-testid="stVerticalBlock"] {
            gap: 0.42rem !important;
        }
        .st-key-sb_bottom {
            margin-top: auto !important;
            padding-top: 0.75rem;
        }
        section[data-testid="stSidebar"] .stButton > button {
            width: 100%;
            display: flex !important;
            justify-content: flex-start !important;
            align-items: center !important;
            border-radius: 9px !important;
            padding: 0.6rem 0.85rem !important;
            min-height: 2.55rem !important;
            font-size: 0.93rem !important;
            font-family: inherit !important;
            box-shadow: none !important;
            margin: 0 !important;
            transition: background-color 0.14s ease, color 0.14s ease;
        }
        section[data-testid="stSidebar"] .stButton > button > div {
            width: 100% !important;
            text-align: left !important;
            justify-content: flex-start !important;
        }
        section[data-testid="stSidebar"] .stButton > button p {
            text-align: left !important;
            margin: 0 !important;
        }
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {
            background-color: transparent !important;
            border: 1px solid transparent !important;
            color: #263646 !important;
            font-weight: 500 !important;
        }
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
            background-color: #D2DAE3 !important;
            color: #0F172A !important;
        }
        .st-key-nav_aktif button {
            background-color: #C9D3DF !important;
            color: #0F172A !important;
            font-weight: 600 !important;
        }
        .st-key-sb_bottom button {
            background-color: #1F3A52 !important;
            border: 1px solid #1F3A52 !important;
            color: #F2F5F8 !important;
            font-weight: 600 !important;
            justify-content: center !important;
        }
        .st-key-sb_bottom button > div,
        .st-key-sb_bottom button p {
            width: auto !important;
            text-align: center !important;
        }
        .st-key-sb_bottom button:hover {
            background-color: #172C3F !important;
        }

        /* =========================================================
           ÜST BAĞLAM ŞERİDİ
           ========================================================= */
        .ctx-bar {
            font-size: 0.89rem;
            font-weight: 500;
            color: #243444;
            padding: 0.15rem 0;
        }
        .ctx-divider {
            border: none;
            border-top: 1px solid #CFD6DE;
            margin: 0.35rem 0 0.75rem 0;
        }
        .stMain div[data-testid="stPopover"] > button {
            width: 100%;
            justify-content: center !important;
            background-color: transparent !important;
            border: 1px solid #C0CAD5 !important;
            border-radius: 999px !important;
            padding: 0.36rem 0.9rem !important;
            font-size: 0.85rem !important;
            font-weight: 500 !important;
            color: #17212B !important;
            box-shadow: none !important;
        }
        .stMain div[data-testid="stPopover"] > button:hover {
            background-color: #DFE5EC !important;
            border-color: #9EB0C2 !important;
        }

        /* =========================================================
           SOHBET ÖNCESİ ORTALANMIŞ KARŞILAMA + 2 SATIRLI PILL SLIDER
           ========================================================= */
        .welcome-center {
            text-align: center;
            padding: 9vh 1rem 2.2rem 1rem;
        }
        .welcome-title {
            font-size: 2.15rem;
            font-weight: 700;
            color: #111C27;
            margin: 0 auto 0.65rem auto;
            letter-spacing: -0.025em;
            line-height: 1.22;
            max-width: 720px;
        }
        .welcome-sub {
            font-size: 0.98rem;
            color: #3E4E5E;
            margin: 0 auto;
            max-width: 620px;
            line-height: 1.55;
        }
        .slider-label {
            font-size: 0.84rem;
            font-weight: 600;
            color: #1E2B38;
            padding-top: 0.35rem;
        }
        .slider-page-ind {
            font-size: 0.82rem;
            font-weight: 600;
            color: #4A5A6A;
            text-align: center;
            padding-top: 0.38rem;
        }
        /* Slider Prev / Next yuvarlak kontroller */
        .st-key-slider_controls button {
            border-radius: 999px !important;
            min-height: 2rem !important;
            height: 2rem !important;
            padding: 0 !important;
            background-color: #E1E6EC !important;
            border: 1px solid #C2CCD7 !important;
            color: #17212B !important;
            font-size: 1rem !important;
            font-weight: 700 !important;
            box-shadow: none !important;
        }
        .st-key-slider_controls button:hover {
            background-color: #D2DBE4 !important;
            border-color: #9EB0C2 !important;
        }
        /* 2 satırlı tam yuvarlak uzun pill badge semptomlar */
        .st-key-pill_slider [data-testid="stVerticalBlock"] {
            gap: 0.65rem !important;
        }
        .st-key-pill_slider button {
            width: 100%;
            display: flex !important;
            justify-content: center !important;
            align-items: center !important;
            background-color: #E2E7ED !important;
            border: 1px solid #C4CED9 !important;
            border-radius: 999px !important;
            padding: 0.68rem 1.25rem !important;
            min-height: 2.85rem !important;
            font-size: 0.91rem !important;
            font-weight: 500 !important;
            color: #15222E !important;
            box-shadow: none !important;
            transition: background-color 0.14s ease, border-color 0.14s ease, transform 0.12s ease;
        }
        .st-key-pill_slider button:hover {
            background-color: #D6DFE8 !important;
            border-color: #1F3A52 !important;
            color: #0F172A !important;
            transform: translateY(-1px);
        }
        .st-key-pill_slider button p {
            margin: 0 !important;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        /* =========================================================
           TAM SOHBET AKIŞI & KARAR PANELİ
           ========================================================= */
        div[data-testid="stChatMessage"] {
            background-color: #E3E8EE;
            border: 1px solid #CBD3DC;
            border-radius: 12px;
            padding: 1rem 1.25rem;
            margin-bottom: 0.85rem;
            box-shadow: none;
        }
        .decision-panel {
            padding: 0.15rem 0 0.75rem 0;
            border-bottom: 1px solid #C9D2DC;
            margin-bottom: 0.85rem;
        }
        .tag-oncelikli {
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            color: #7A450A;
            background: #EFE0B9;
            padding: 0.2rem 0.55rem;
            border-radius: 999px;
            margin-bottom: 0.4rem;
        }
        .tag-rutin {
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            color: #1F3A52;
            background: #D2DFE9;
            padding: 0.2rem 0.55rem;
            border-radius: 999px;
            margin-bottom: 0.4rem;
        }
        .decision-branch {
            font-size: 1.5rem;
            font-weight: 700;
            color: #111C27;
            margin: 0.1rem 0 0.3rem 0;
            letter-spacing: -0.015em;
        }
        .decision-desc {
            font-size: 0.95rem;
            color: #2B3B4B;
            margin: 0;
            line-height: 1.55;
        }
        .emergency-panel {
            background-color: #F3E2E2;
            border: 1px solid #D9ACAC;
            border-radius: 10px;
            padding: 1.15rem 1.35rem;
            margin: 0.2rem 0 0.6rem 0;
        }
        .emergency-tag {
            display: inline-block;
            background-color: #9E1F18;
            color: #F9F5F5;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.06em;
            padding: 0.22rem 0.65rem;
            border-radius: 999px;
            margin-bottom: 0.5rem;
        }
        .emergency-msg {
            font-size: 1.2rem;
            font-weight: 700;
            color: #6B1712;
            margin: 0.15rem 0 0.35rem 0;
        }
        .emergency-meta {
            font-size: 0.92rem;
            color: #572421;
            margin: 0;
        }
        .section-heading {
            font-size: 0.86rem;
            font-weight: 700;
            color: #17212B;
            margin: 0.6rem 0 0.35rem 0;
        }
        div[data-testid="stMetric"] {
            background-color: #EAECEF;
            border: 1px solid #CBD3DC;
            border-radius: 10px;
            padding: 0.75rem 0.95rem;
        }
        div[data-testid="stChatInput"] {
            background-color: #F2F4F7 !important;
            border: 1px solid #B5C1CE !important;
            border-radius: 999px !important;
            box-shadow: none !important;
            padding-left: 0.5rem !important;
        }
        div[data-testid="stChatInput"]:focus-within {
            border-color: #1F3A52 !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def _servisi_yukle() -> TriyajServisi:
    return TriyajServisi()


@st.cache_data(ttl=60)
def _brans_ozeti_yukle() -> list[dict]:
    return brans_ozetlerini_getir()


@st.cache_data(ttl=60)
def _hastalari_yukle() -> list[dict]:
    return ornek_hastalari_getir(limit=30)


def _sonuc_karti_ciz(sonuc_dict: dict) -> None:
    """Asistan mesajı içinde yalın, kurumsal yönlendirme sonucunu çizer."""
    if sonuc_dict["acil_mi"]:
        st.markdown(
            f"""
            <div class="emergency-panel">
                <span class="emergency-tag">ACİL DEĞERLENDİRME · 112</span>
                <p class="emergency-msg">{sonuc_dict['acil_uyari']}</p>
                <p class="emergency-meta">{sonuc_dict['aciklama']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if sonuc_dict.get("doktor_ozeti"):
            st.markdown(f"**Hekim Özeti:** {sonuc_dict['doktor_ozeti']}")
        st.caption("Acil bulgu saptandığı için poliklinik randevusu önerilmez; en yakın acil servise başvurunuz.")
        return

    aciliyet = sonuc_dict["aciliyet"]
    tag_cls = "tag-oncelikli" if aciliyet == "ONCELIKLI" else "tag-rutin"
    tag_txt = "ÖNCELİKLİ BAŞVURU" if aciliyet == "ONCELIKLI" else "RUTİN BAŞVURU"
    onerilen = sonuc_dict["onerilen_brans"]
    brans_adi = onerilen["brans_adi"] if onerilen else "-"

    st.markdown(
        f"""
        <div class="decision-panel">
            <span class="{tag_cls}">{tag_txt}</span>
            <p class="decision-branch">{brans_adi}</p>
            <p class="decision-desc">{sonuc_dict['aciklama']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Öncelik Düzeyi", f"{sonuc_dict['aciliyet_puani']} / 5")
    m2.metric("Eşleşme Güveni", f"%{sonuc_dict['guven_skoru'] * 100:.1f}")
    alt = sonuc_dict.get("alternatif_brans")
    m3.metric("Alternatif Poliklinik", alt["brans_adi"] if alt else "Yok")

    if sonuc_dict.get("doktor_ozeti"):
        st.markdown(f"**Hekim Özeti:** {sonuc_dict['doktor_ozeti']}")

    if sonuc_dict.get("kisit_uyarilari"):
        for uyari in sonuc_dict["kisit_uyarilari"]:
            st.info(f"Poliklinik kısıt kontrolü: {uyari}")

    doktorlar = sonuc_dict.get("uygun_doktorlar") or []
    if doktorlar:
        st.markdown('<div class="section-heading">Uygun Aktif Hekimler</div>', unsafe_allow_html=True)
        doktor_df = pd.DataFrame(
            [
                {
                    "Hekim": f"{d['unvan']} {d['ad_soyad']}",
                    "Hastane": d["hastane_adi"],
                    "Konum": f"{d['ilce']} / {d['il']}",
                }
                for d in doktorlar
            ]
        )
        st.dataframe(doktor_df, use_container_width=True, hide_index=True)


# Genişletilebilir modüler sayfa kaydı: ileride yeni MHRS modülleri tek satırla eklenebilir.
@dataclass(frozen=True)
class SayfaTanimi:
    id: str
    baslik: str
    ikon: str


SAYFA_KAYITLARI: tuple[SayfaTanimi, ...] = (
    SayfaTanimi(id="danisma", baslik="Danışma Asistanı", ikon=":material/medical_services:"),
    SayfaTanimi(id="poliklinik", baslik="Poliklinik Rehberi", ikon=":material/local_hospital:"),
)

# 12 örnek semptom → 3 sayfa × (üstte 2 + altta 2 pill badge)
ORNEK_SEMPTOMLAR: tuple[str, ...] = (
    "Gözlerimde kararma var, merdiven çıkarken göğsüm sıkışıyor",
    "Sol kolum uyuştu, şiddetli göğüs ağrım var",
    "Nefes alamıyorum, dudaklarım morardı",
    "Burnum sürekli tıkalı, nefes alamıyorum",
    "Çocuğumun ateşi düşmüyor ve öksürüyor",
    "Belimden bacağıma vuran ağrı var",
    "Gözlerim kızarıyor, yanma ve batma var",
    "İdrar yaparken yanma oluyor, böğrüm ağrıyor",
    "Şiddetli baş ağrılarım var, bulantı da yapıyor",
    "Haftalardır geçmeyen öksürüğüm ve hırıltım var",
    "Cildimde kaşıntılı kızarıklıklar çıktı",
    "Şekerim yüksek çıktı, çok su içiyorum",
)

# Oturum durumu
_GECERLI_SAYFALAR = {s.id for s in SAYFA_KAYITLARI}
if st.session_state.get("aktif_sayfa") not in _GECERLI_SAYFALAR:
    st.session_state["aktif_sayfa"] = "danisma"
if "mesajlar" not in st.session_state:
    st.session_state["mesajlar"] = []
if "bekleyen_soru" not in st.session_state:
    st.session_state["bekleyen_soru"] = None
if "slider_sayfa" not in st.session_state:
    st.session_state["slider_sayfa"] = 0
if "profil_modu" not in st.session_state:
    st.session_state["profil_modu"] = "Belirtmeden Devam Et"
if "manuel_yas" not in st.session_state:
    st.session_state["manuel_yas"] = 35
if "manuel_cinsiyet" not in st.session_state:
    st.session_state["manuel_cinsiyet"] = "Belirtilmedi"
if "manuel_il" not in st.session_state:
    st.session_state["manuel_il"] = "Eskişehir"
if "secili_hasta_id" not in st.session_state:
    st.session_state["secili_hasta_id"] = None

# ---------------------------------------------------------------------------
# SOL KENAR ÇUBUĞU: 3 AYRI CONTAINER (BRAND / NAV / BOTTOM)
# ---------------------------------------------------------------------------
with st.sidebar:
    with st.container(key="sb_brand"):
        st.markdown(
            """
            <p class="sb-org">MHRS</p>
            <p class="sb-title">Ön Değerlendirme</p>
            """,
            unsafe_allow_html=True,
        )

    with st.container(key="sb_nav"):
        for kayit in SAYFA_KAYITLARI:
            secili = st.session_state["aktif_sayfa"] == kayit.id
            kapsayici = st.container(key="nav_aktif") if secili else st.container()
            with kapsayici:
                if st.button(
                    kayit.baslik,
                    key=f"nav_{kayit.id}",
                    icon=kayit.ikon,
                    type="secondary",
                    use_container_width=True,
                ):
                    st.session_state["aktif_sayfa"] = kayit.id
                    st.rerun()

    with st.container(key="sb_bottom"):
        if st.button("Yeni Görüşme", icon=":material/add:", type="primary", use_container_width=True):
            st.session_state["mesajlar"] = []
            st.session_state["bekleyen_soru"] = None
            st.session_state["aktif_sayfa"] = "danisma"
            st.rerun()

sayfa = st.session_state["aktif_sayfa"]

# ---------------------------------------------------------------------------
# 1. GÖRÜNÜM: DANIŞMA ASİSTANI
# ---------------------------------------------------------------------------
if sayfa == "danisma":
    hastalar = _hastalari_yukle()
    hasta_id = None
    yas = None
    cinsiyet = None
    il = "Eskişehir"
    baglam_ozet = "Genel değerlendirme · Eskişehir"

    ust_sol, ust_sag = st.columns([3.8, 1.15], vertical_alignment="center")
    with ust_sag:
        with st.popover("Hasta Bilgisi", use_container_width=True):
            mod = st.radio(
                "Bilgi giriş yöntemi",
                ["Belirtmeden Devam Et", "Kayıtlı Hasta Seç", "Manuel Giriş"],
                key="profil_modu",
            )
            if mod == "Kayıtlı Hasta Seç" and hastalar:
                secenekler = {
                    f"#{h['hasta_id']} — {h['ad_soyad']} ({h['yas']} yaş, {h['cinsiyet']})": h
                    for h in hastalar
                }
                secilen_etiket = st.selectbox("Hasta profili", list(secenekler.keys()), key="kayitli_hasta_secim")
                st.session_state["secili_hasta_id"] = secenekler[secilen_etiket]["hasta_id"]
            elif mod == "Manuel Giriş":
                st.number_input("Yaş", min_value=0, max_value=120, key="manuel_yas")
                st.selectbox("Cinsiyet", ["Belirtilmedi", "K", "E"], key="manuel_cinsiyet")
                st.text_input("İl", key="manuel_il")

    if st.session_state["profil_modu"] == "Kayıtlı Hasta Seç" and hastalar:
        hedef_id = st.session_state.get("secili_hasta_id") or hastalar[0]["hasta_id"]
        h = next((x for x in hastalar if x["hasta_id"] == hedef_id), hastalar[0])
        hasta_id = h["hasta_id"]
        yas = h["yas"]
        cinsiyet = h["cinsiyet"]
        il = h["il"]
        baglam_ozet = f"{h['ad_soyad']} · {yas} yaş · {cinsiyet} · {h['ilce']}/{il}"
    elif st.session_state["profil_modu"] == "Manuel Giriş":
        yas = int(st.session_state["manuel_yas"])
        c_val = st.session_state["manuel_cinsiyet"]
        cinsiyet = None if c_val == "Belirtilmedi" else c_val
        il = st.session_state["manuel_il"].strip() or None
        baglam_ozet = f"{yas} yaş · {cinsiyet or 'Cinsiyet belirtilmedi'} · {il or 'Tüm iller'}"

    with ust_sol:
        st.markdown(f'<div class="ctx-bar">{baglam_ozet}</div>', unsafe_allow_html=True)
    st.markdown('<hr class="ctx-divider"/>', unsafe_allow_html=True)

    # Sohbet henüz başlamadıysa: ekranın ortasında karşılama + 2 satırlı pill badge slider
    if not st.session_state["mesajlar"]:
        st.markdown(
            """
            <div class="welcome-center">
                <h1 class="welcome-title">Şikayetinizi anlatın, doğru polikliniğe yönlendirelim.</h1>
                <p class="welcome-sub">
                    Belirtilerinizi günlük dilde aşağıya yazın veya örnek semptomlardan birini seçin.
                    Acil bulgular anında denetlenir, uygun poliklinik ve aktif hekimler önerilir.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        sayfa_boyutu = 4  # Üstte 2 + Altta 2 tam yuvarlak uzun badge
        toplam_sayfa = (len(ORNEK_SEMPTOMLAR) + sayfa_boyutu - 1) // sayfa_boyutu
        aktif_slayt = st.session_state["slider_sayfa"] % toplam_sayfa
        bas = aktif_slayt * sayfa_boyutu
        slayt_ogeleri = ORNEK_SEMPTOMLAR[bas : bas + sayfa_boyutu]

        with st.container(key="slider_controls"):
            h_sol, h_prev, h_ind, h_next = st.columns([7.5, 0.55, 0.9, 0.55], vertical_alignment="center")
            with h_sol:
                st.markdown('<div class="slider-label">Örnek Semptomlar</div>', unsafe_allow_html=True)
            with h_prev:
                if st.button("‹", key="sl_prev", use_container_width=True):
                    st.session_state["slider_sayfa"] = (aktif_slayt - 1) % toplam_sayfa
                    st.rerun()
            with h_ind:
                st.markdown(
                    f'<div class="slider-page-ind">{aktif_slayt + 1} / {toplam_sayfa}</div>',
                    unsafe_allow_html=True,
                )
            with h_next:
                if st.button("›", key="sl_next", use_container_width=True):
                    st.session_state["slider_sayfa"] = (aktif_slayt + 1) % toplam_sayfa
                    st.rerun()

        with st.container(key="pill_slider"):
            # 1. Satır (üst blok: 2 uzun pill badge)
            r1_c1, r1_c2 = st.columns(2, gap="small")
            if len(slayt_ogeleri) > 0:
                with r1_c1:
                    if st.button(slayt_ogeleri[0], key=f"pill_{bas}_0", use_container_width=True):
                        st.session_state["bekleyen_soru"] = slayt_ogeleri[0]
                        st.rerun()
            if len(slayt_ogeleri) > 1:
                with r1_c2:
                    if st.button(slayt_ogeleri[1], key=f"pill_{bas}_1", use_container_width=True):
                        st.session_state["bekleyen_soru"] = slayt_ogeleri[1]
                        st.rerun()

            # 2. Satır (alt blok: 2 uzun pill badge)
            r2_c1, r2_c2 = st.columns(2, gap="small")
            if len(slayt_ogeleri) > 2:
                with r2_c1:
                    if st.button(slayt_ogeleri[2], key=f"pill_{bas}_2", use_container_width=True):
                        st.session_state["bekleyen_soru"] = slayt_ogeleri[2]
                        st.rerun()
            if len(slayt_ogeleri) > 3:
                with r2_c2:
                    if st.button(slayt_ogeleri[3], key=f"pill_{bas}_3", use_container_width=True):
                        st.session_state["bekleyen_soru"] = slayt_ogeleri[3]
                        st.rerun()

    # Sohbet başladıysa tam sohbet konumunda mesaj akışı
    for msg in st.session_state["mesajlar"]:
        if msg["rol"] == "hasta":
            with st.chat_message("user"):
                st.markdown(msg["metin"])
                st.caption(msg["zaman"])
        else:
            with st.chat_message("assistant"):
                _sonuc_karti_ciz(msg["sonuc"])

    girilen = st.chat_input("Şikayetinizi yazın...")
    aktif_metin = st.session_state.pop("bekleyen_soru", None) or girilen

    if aktif_metin:
        temiz = aktif_metin.strip()
        if len(temiz) < 3:
            st.warning("Lütfen en az 3 karakterlik bir şikayet açıklaması yazın.")
        else:
            saat = dt.datetime.now().strftime("%H:%M")
            st.session_state["mesajlar"].append({"rol": "hasta", "metin": temiz, "zaman": saat})
            try:
                servis = _servisi_yukle()
                sonuc = servis.analiz_et(
                    metin=temiz,
                    yas=yas,
                    cinsiyet=cinsiyet,
                    hasta_id=hasta_id,
                    il=il,
                )
                st.session_state["mesajlar"].append({"rol": "asistan", "sonuc": sonuc.to_dict()})
                st.rerun()
            except FileNotFoundError as exc:
                st.error(str(exc))

# ---------------------------------------------------------------------------
# 2. GÖRÜNÜM: POLİKLİNİK REHBERİ
# ---------------------------------------------------------------------------
else:
    st.markdown(
        """
        <div style="padding: 0.2rem 0 1rem 0;">
            <h1 style="font-size: 1.75rem; font-weight: 700; color: #111C27; margin: 0 0 0.35rem 0;">Poliklinik Rehberi</h1>
            <p style="font-size: 0.96rem; color: #3E4E5E; margin: 0;">Sistemde tanımlı 16 polikliniğin yaş, cinsiyet, ortalama muayene süresi ve aktif hekim bilgileri.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    ozetler = _brans_ozeti_yukle()
    arama = st.text_input("Poliklinik ara", placeholder="Örn: Kardiyoloji, Çocuk, Göz...")
    df_brans = pd.DataFrame(ozetler).drop(columns=["brans_id"])
    if arama.strip():
        df_brans = df_brans[df_brans["Poliklinik"].str.contains(arama.strip(), case=False, na=False)]
    st.dataframe(df_brans, use_container_width=True, hide_index=True, height=580)
