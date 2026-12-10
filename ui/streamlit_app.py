"""MHRS Akıllı Otomasyon — Modül 3 Streamlit Canlı Demo Arayüzü.

Çalıştırma (iki ayrı terminalde, proje kökünde):
    Terminal 1 (FastAPI Demo):
        .\\.venv\\Scripts\\python.exe -m uvicorn mhrs_noshow.demo.app:create_demo_app
            --factory --host 127.0.0.1 --port 8000 --workers 1

    Terminal 2 (Streamlit UI):
        .\\.venv\\Scripts\\python.exe -m streamlit run ui/streamlit_app.py
            --server.address 127.0.0.1 --server.port 8501

Önemli mimari kurallar:
- Yalnızca FastAPI HTTP uç noktalarına bağlanır (varsayılan http://127.0.0.1:8000,
  MHRS_API_BASE_URL ortam değişkeni desteklenir).
- Model yüklemez, tahmin hesaplamaz, SQLite veritabanına doğrudan bağlanmaz.
- API erişilemediğinde sahte veya sabit demo verisi göstermez.
"""

from __future__ import annotations

import html
import sys
from datetime import date
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

# `streamlit run ui/streamlit_app.py` çağrısında proje kökünü import yoluna ekle.
_PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from ui.api_client import ApiClientError, ApiResult, MhrsApiClient, resolve_api_base_url  # noqa: E402
from ui.e2e_flow import render_unified_e2e_tab  # noqa: E402
from ui.formatters import (  # noqa: E402
    SLOT_STATUS_DISPLAY,
    compute_appointment_time_from_prediction,
    extract_simulation_rows,
    format_datetime_tr,
    format_probability_pct,
    format_probability_raw,
    format_rejection_code,
    format_risk_label,
    format_time_window,
)
from ui.presentation import (  # noqa: E402
    DEMO_API_ENDPOINTS,
    PRESENTATION_SECTIONS,
    PresenterSection,
)
from ui.training_summary import load_training_summary  # noqa: E402
from ui.triyaj_client import (  # noqa: E402
    MhrsTriyajClient,
    resolve_module2_ui_url,
    resolve_triyaj_api_base_url,
)

# Kurumsal yüksek kontrastlı renk paleti (WCAG AA+ uyumlu)
NAVY_DARK = "#0B2545"
NAVY_PRIMARY = "#0F3460"
NAVY_ACCENT = "#1D4E89"
TEXT_PRIMARY = "#0F172A"
TEXT_SECONDARY = "#2D3E55"
BORDER_COLOR = "#B8C7D9"
SURFACE_WHITE = "#FFFFFF"
SURFACE_BG = "#F4F7FB"

GREEN_TEXT = "#14532D"
GREEN_BG = "#ECFDF5"
GREEN_BORDER = "#15803D"

AMBER_TEXT = "#7C2D12"
AMBER_BG = "#FFF7ED"
AMBER_BORDER = "#C2410C"

RED_TEXT = "#7F1D1D"
RED_BG = "#FEF2F2"
RED_BORDER = "#B91C1C"

INFO_TEXT = "#0B2545"
INFO_BG = "#EAF2FB"
INFO_BORDER = "#1D4E89"

st.set_page_config(
    page_title="MHRS Akıllı Otomasyon — Modül 3",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)


def inject_styles() -> None:
    """Açık tema, koyu lacivert kurumsal kimlik ve yüksek okunabilirlik stilleri."""
    st.markdown(
        f"""
        <style>
        /* Genel sayfa ve temel tipografi (1366x768 sunum odaklı) */
        html, body, .stApp {{
            background-color: {SURFACE_BG};
            color: {TEXT_PRIMARY};
            font-size: 16px;
            line-height: 1.55;
        }}
        .block-container {{
            padding-top: 1.25rem;
            padding-bottom: 2.2rem;
            max-width: 1320px;
        }}

        /* Başlık hiyerarşisi */
        .stApp h2 {{
            font-size: 24px !important;
            font-weight: 700 !important;
            color: {NAVY_DARK} !important;
            margin-top: 0.4rem !important;
            margin-bottom: 0.7rem !important;
            line-height: 1.3 !important;
        }}
        .stApp h3 {{
            font-size: 20px !important;
            font-weight: 700 !important;
            color: {NAVY_PRIMARY} !important;
            margin-top: 0.75rem !important;
            margin-bottom: 0.45rem !important;
        }}
        .stApp h4 {{
            font-size: 18px !important;
            font-weight: 700 !important;
            color: {NAVY_PRIMARY} !important;
            margin-top: 0.7rem !important;
            margin-bottom: 0.4rem !important;
        }}
        .stApp p, .stApp li {{
            font-size: 16px;
            color: {TEXT_PRIMARY};
            line-height: 1.55;
        }}

        /* Yardımcı metinler (caption): en az 14px ve yüksek kontrast */
        div[data-testid="stCaptionContainer"],
        div[data-testid="stCaptionContainer"] p {{
            font-size: 14px !important;
            color: {TEXT_SECONDARY} !important;
            line-height: 1.5 !important;
            opacity: 1 !important;
        }}

        /* Üst kurumsal başlık banner'ı */
        .mhrs-header {{
            background: linear-gradient(95deg, {NAVY_DARK} 0%, {NAVY_PRIMARY} 100%);
            color: #FFFFFF;
            padding: 1.25rem 1.5rem;
            border-radius: 10px;
            margin-bottom: 1.1rem;
            border: 1px solid #081C36;
            box-shadow: 0 2px 8px rgba(11, 37, 69, 0.14);
        }}
        .mhrs-header h1 {{
            margin: 0;
            font-size: 30px;
            font-weight: 800;
            letter-spacing: 0.015em;
            color: #FFFFFF;
            line-height: 1.22;
        }}
        .mhrs-header p {{
            margin: 0.35rem 0 0 0;
            font-size: 18px;
            font-weight: 500;
            color: #EBF3FC;
            line-height: 1.4;
        }}
        .mhrs-badge-row {{
            margin-top: 0.75rem;
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
        }}
        .mhrs-badge {{
            display: inline-block;
            background-color: #1B4978;
            border: 1px solid #6EA0D6;
            color: #FFFFFF;
            padding: 0.28rem 0.75rem;
            border-radius: 999px;
            font-size: 14px;
            font-weight: 600;
            line-height: 1.3;
        }}

        /* Bilgi, uyarı, başarı ve hata kutuları */
        .mhrs-banner {{
            border-radius: 8px;
            padding: 0.95rem 1.15rem;
            margin-bottom: 1rem;
            font-size: 15.5px;
            line-height: 1.55;
        }}
        .mhrs-banner strong {{
            font-weight: 700;
        }}
        .mhrs-banner code {{
            background: rgba(11, 37, 69, 0.09);
            color: inherit;
            padding: 0.12rem 0.35rem;
            border-radius: 4px;
            font-size: 14.5px;
            font-weight: 600;
        }}
        .mhrs-banner-info {{
            background-color: {INFO_BG};
            border: 1px solid #9DC0E6;
            border-left: 5px solid {INFO_BORDER};
            color: {INFO_TEXT};
        }}
        .mhrs-banner-warn {{
            background-color: {AMBER_BG};
            border: 1px solid #FDBA74;
            border-left: 5px solid {AMBER_BORDER};
            color: {AMBER_TEXT};
        }}
        .mhrs-banner-success {{
            background-color: {GREEN_BG};
            border: 1px solid #86EFAC;
            border-left: 5px solid {GREEN_BORDER};
            color: {GREEN_TEXT};
        }}
        .mhrs-banner-error {{
            background-color: {RED_BG};
            border: 1px solid #FCA5A5;
            border-left: 5px solid {RED_BORDER};
            color: {RED_TEXT};
        }}

        /* İçerik ve vurgu kartları */
        .mhrs-card {{
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-radius: 10px;
            padding: 1.1rem 1.25rem;
            margin-bottom: 0.95rem;
            color: {TEXT_PRIMARY};
        }}
        .mhrs-card-navy {{
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-left: 5px solid {NAVY_PRIMARY};
            border-radius: 10px;
            padding: 1.1rem 1.25rem;
            margin-bottom: 0.95rem;
            color: {TEXT_PRIMARY};
        }}
        .mhrs-card-title {{
            font-size: 14.5px;
            font-weight: 700;
            color: {TEXT_SECONDARY};
            text-transform: uppercase;
            letter-spacing: 0.03em;
            margin-bottom: 0.35rem;
        }}
        .mhrs-big-value {{
            font-size: 32px;
            font-weight: 800;
            color: {NAVY_DARK};
            line-height: 1.2;
            word-break: break-word;
        }}
        .mhrs-time-value {{
            font-size: 22px;
            font-weight: 700;
            color: {NAVY_DARK};
            line-height: 1.3;
            word-break: break-word;
        }}
        .mhrs-sub-note {{
            font-size: 14.5px;
            color: {TEXT_SECONDARY};
            margin-top: 0.4rem;
            line-height: 1.5;
        }}

        /* KPI kartları (st.metric) */
        div[data-testid="stMetric"] {{
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-top: 3px solid {NAVY_PRIMARY};
            border-radius: 8px;
            padding: 0.85rem 1rem;
        }}
        div[data-testid="stMetricLabel"] p {{
            font-size: 15px !important;
            font-weight: 700 !important;
            color: {TEXT_SECONDARY} !important;
            line-height: 1.3 !important;
        }}
        div[data-testid="stMetricValue"] {{
            font-size: 28px !important;
            font-weight: 800 !important;
            color: {NAVY_DARK} !important;
            line-height: 1.2 !important;
        }}

        /* Sekmeler: 6 sekme 1366x768 ekranda tek satıra sığar, aktif/pasif net */
        div[data-baseweb="tab-list"] {{
            gap: 0.3rem;
            border-bottom: 2px solid {BORDER_COLOR};
            padding-bottom: 0.15rem;
            flex-wrap: nowrap;
        }}
        button[data-baseweb="tab"] {{
            font-size: 15px !important;
            font-weight: 700 !important;
            color: {TEXT_SECONDARY} !important;
            background-color: #E8EFF7 !important;
            border: 1px solid {BORDER_COLOR} !important;
            border-bottom: none !important;
            border-radius: 8px 8px 0 0 !important;
            padding: 0.48rem 0.52rem !important;
            margin-bottom: -2px !important;
            white-space: nowrap !important;
        }}
        button[data-baseweb="tab"]:hover {{
            background-color: #D7E4F3 !important;
            color: {NAVY_DARK} !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            background-color: {NAVY_PRIMARY} !important;
            color: #FFFFFF !important;
            border-color: {NAVY_PRIMARY} !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] p {{
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }}
        button[data-baseweb="tab"] p {{
            font-size: 15px !important;
            margin: 0 !important;
        }}
        button[data-baseweb="tab"]:focus-visible {{
            outline: 3px solid {NAVY_ACCENT} !important;
            outline-offset: 2px !important;
        }}

        /* Butonlar: normal ve form submit birincil butonlarda saf beyaz yazı */
        .stButton button,
        .stFormSubmitButton button {{
            font-size: 15px !important;
            font-weight: 700 !important;
            min-height: 2.75rem !important;
            border-radius: 8px !important;
            padding: 0.45rem 0.9rem !important;
        }}
        button[data-testid="stBaseButton-primary"],
        button[data-testid="stBaseButton-primary"] *,
        button[data-testid="stBaseButton-primaryFormSubmit"],
        button[data-testid="stBaseButton-primaryFormSubmit"] *,
        .stButton button[kind="primary"],
        .stButton button[kind="primary"] *,
        .stFormSubmitButton button[kind="primary"],
        .stFormSubmitButton button[kind="primary"] * {{
            background-color: {NAVY_PRIMARY} !important;
            color: #FFFFFF !important;
        }}
        button[data-testid="stBaseButton-primary"],
        button[data-testid="stBaseButton-primaryFormSubmit"],
        .stButton button[kind="primary"],
        .stFormSubmitButton button[kind="primary"] {{
            border: 1px solid {NAVY_DARK} !important;
        }}
        button[data-testid="stBaseButton-primary"]:hover,
        button[data-testid="stBaseButton-primary"]:hover *,
        button[data-testid="stBaseButton-primaryFormSubmit"]:hover,
        button[data-testid="stBaseButton-primaryFormSubmit"]:hover *,
        .stButton button[kind="primary"]:hover,
        .stButton button[kind="primary"]:hover *,
        .stFormSubmitButton button[kind="primary"]:hover,
        .stFormSubmitButton button[kind="primary"]:hover * {{
            background-color: {NAVY_ACCENT} !important;
            color: #FFFFFF !important;
        }}
        button[data-testid="stBaseButton-secondary"],
        button[data-testid="stBaseButton-secondary"] *,
        button[data-testid="stBaseButton-secondaryFormSubmit"],
        button[data-testid="stBaseButton-secondaryFormSubmit"] *,
        .stButton button[kind="secondary"],
        .stButton button[kind="secondary"] * {{
            background-color: {SURFACE_WHITE} !important;
            color: {NAVY_DARK} !important;
        }}
        button[data-testid="stBaseButton-secondary"],
        button[data-testid="stBaseButton-secondaryFormSubmit"],
        .stButton button[kind="secondary"] {{
            border: 1.5px solid {NAVY_PRIMARY} !important;
        }}
        button[data-testid="stBaseButton-secondary"]:hover,
        button[data-testid="stBaseButton-secondary"]:hover *,
        button[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
        button[data-testid="stBaseButton-secondaryFormSubmit"]:hover *,
        .stButton button[kind="secondary"]:hover,
        .stButton button[kind="secondary"]:hover * {{
            background-color: #E8EFF7 !important;
            color: {NAVY_DARK} !important;
        }}
        .stButton button:focus-visible,
        .stFormSubmitButton button:focus-visible {{
            outline: 3px solid {NAVY_ACCENT} !important;
            outline-offset: 2px !important;
        }}

        /* Form etiketleri ve girdi alanları */
        label,
        div[data-testid="stWidgetLabel"] p {{
            font-size: 15.5px !important;
            font-weight: 700 !important;
            color: {NAVY_DARK} !important;
        }}
        input, textarea, select {{
            font-size: 15.5px !important;
            color: {TEXT_PRIMARY} !important;
        }}
        input::placeholder, textarea::placeholder {{
            color: #52637A !important;
            opacity: 1 !important;
        }}

        /* Sidebar okunabilirliği */
        section[data-testid="stSidebar"] {{
            background-color: #E8EFF7;
            border-right: 1px solid {BORDER_COLOR};
        }}
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3 {{
            color: {NAVY_DARK} !important;
        }}
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] li {{
            font-size: 15px !important;
            color: {TEXT_PRIMARY} !important;
        }}

        /* Streamlit yerel uyarı / hata / başarı kutuları */
        div[data-testid="stAlert"] {{
            border-radius: 8px !important;
            padding: 0.9rem 1.05rem !important;
        }}
        div[data-testid="stAlert"] p {{
            font-size: 15.5px !important;
            line-height: 1.5 !important;
        }}

        /* Expander ve JSON görünümü */
        details summary {{
            font-size: 15.5px !important;
            font-weight: 700 !important;
            color: {NAVY_DARK} !important;
        }}
        div[data-testid="stJson"] {{
            font-size: 14px !important;
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-radius: 8px;
            padding: 0.65rem;
        }}

        /* Sunum odaklı okunaklı HTML tablolar */
        .mhrs-table-wrap {{
            width: 100%;
            overflow-x: auto;
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-radius: 8px;
            margin-bottom: 0.9rem;
        }}
        table.mhrs-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 15px;
            color: {TEXT_PRIMARY};
        }}
        table.mhrs-table thead th {{
            background-color: {NAVY_PRIMARY};
            color: #FFFFFF;
            font-weight: 700;
            text-align: left;
            padding: 0.7rem 0.9rem;
            border-bottom: 2px solid {NAVY_DARK};
            white-space: normal;
            line-height: 1.35;
        }}
        table.mhrs-table tbody td {{
            padding: 0.65rem 0.85rem;
            border-bottom: 1px solid #D9E2EC;
            vertical-align: top;
            white-space: normal;
            overflow-wrap: anywhere;
            line-height: 1.45;
        }}
        table.mhrs-table tbody tr:nth-child(even) {{
            background-color: #F8FAFD;
        }}
        table.mhrs-table tbody tr:last-child td {{
            border-bottom: none;
        }}
        table.mhrs-table td.num,
        table.mhrs-table th.num {{
            text-align: right;
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
        }}
        .unit-pill {{
            display: inline-block;
            background-color: #E2ECF7;
            color: {NAVY_DARK};
            border: 1px solid #B8C7D9;
            border-radius: 6px;
            padding: 0.1rem 0.5rem;
            font-size: 13.5px;
            font-weight: 700;
            white-space: nowrap;
        }}
        .status-pill-free {{
            display: inline-block;
            background-color: {GREEN_BG};
            color: {GREEN_TEXT};
            border: 1px solid {GREEN_BORDER};
            border-radius: 6px;
            padding: 0.12rem 0.55rem;
            font-weight: 700;
            font-size: 14px;
        }}
        .status-pill-occ {{
            display: inline-block;
            background-color: {INFO_BG};
            color: {NAVY_DARK};
            border: 1px solid {NAVY_ACCENT};
            border-radius: 6px;
            padding: 0.12rem 0.55rem;
            font-weight: 700;
            font-size: 14px;
        }}
        .presenter-box {{
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-left: 5px solid {NAVY_PRIMARY};
            border-radius: 10px;
            padding: 0.9rem 1.15rem;
            margin-bottom: 1rem;
        }}
        .presenter-head {{
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 0.5rem;
            margin-bottom: 0.45rem;
        }}
        .presenter-name {{
            font-size: 16px;
            font-weight: 800;
            color: {NAVY_DARK};
        }}
        .data-badge {{
            display: inline-block;
            border-radius: 999px;
            padding: 0.2rem 0.7rem;
            font-size: 13.5px;
            font-weight: 700;
        }}
        .data-badge-historical {{
            background-color: #E2ECF7;
            color: {NAVY_DARK};
            border: 1px solid #9DC0E6;
        }}
        .data-badge-synthetic {{
            background-color: {AMBER_BG};
            color: {AMBER_TEXT};
            border: 1px solid #FDBA74;
        }}
        .data-badge-live {{
            background-color: {GREEN_BG};
            color: {GREEN_TEXT};
            border: 1px solid #86EFAC;
        }}
        .data-badge-sim {{
            background-color: #F3E8FF;
            color: #581C87;
            border: 1px solid #D8B4FE;
        }}
        .presenter-grid {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.75rem;
            font-size: 14.5px;
            color: {TEXT_PRIMARY};
            line-height: 1.45;
        }}
        .flow-strip {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.45rem;
            background-color: {SURFACE_WHITE};
            border: 1px solid {BORDER_COLOR};
            border-radius: 10px;
            padding: 0.95rem 1rem;
            margin: 0.7rem 0 1rem 0;
        }}
        .flow-node {{
            background-color: #E8EFF7;
            color: {NAVY_DARK};
            border: 1.5px solid {NAVY_ACCENT};
            border-radius: 8px;
            padding: 0.45rem 0.75rem;
            font-size: 14.5px;
            font-weight: 700;
        }}
        .flow-node-active {{
            background-color: {NAVY_PRIMARY};
            color: #FFFFFF;
            border: 1.5px solid {NAVY_DARK};
        }}
        .flow-arrow {{
            font-size: 18px;
            font-weight: 800;
            color: {NAVY_ACCENT};
        }}
        .hero-kpi {{
            background-color: {SURFACE_WHITE};
            border: 1.5px solid {BORDER_COLOR};
            border-top: 5px solid {NAVY_PRIMARY};
            border-radius: 10px;
            padding: 1.05rem 1.2rem;
            margin-bottom: 0.85rem;
        }}
        .hero-kpi-label {{
            font-size: 15.5px;
            font-weight: 700;
            color: {TEXT_SECONDARY};
        }}
        .hero-kpi-val {{
            font-size: 36px;
            font-weight: 800;
            color: {NAVY_DARK};
            line-height: 1.15;
            margin: 0.25rem 0;
        }}
        .hero-kpi-desc {{
            font-size: 14.5px;
            color: {TEXT_SECONDARY};
            line-height: 1.45;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_altair_chart(chart: alt.Chart | alt.LayerChart) -> alt.Chart | alt.LayerChart:
    """Tüm Altair grafiklerine yüksek kontrastlı eksen, başlık ve legend uygula."""
    return (
        chart.configure_title(
            fontSize=16,
            fontWeight="bold",
            color=NAVY_DARK,
            anchor="start",
            offset=10,
        )
        .configure_axis(
            labelFontSize=13,
            titleFontSize=14,
            labelColor=TEXT_PRIMARY,
            titleColor=NAVY_DARK,
            titleFontWeight="bold",
            gridColor="#D5DFEB",
            domainColor="#7B91AA",
            tickColor="#7B91AA",
            labelLimit=240,
        )
        .configure_legend(
            labelFontSize=13.5,
            titleFontSize=14,
            labelColor=TEXT_PRIMARY,
            titleColor=NAVY_DARK,
            titleFontWeight="bold",
            symbolSize=140,
        )
        .configure_view(stroke="#CBD5E1", fill=SURFACE_WHITE)
    )


def render_readable_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    numeric_cols: set[int] | None = None,
    unit_col: int | None = None,
) -> None:
    """Uzun metinleri kesmeyen, 15px yüksek kontrastlı HTML sunum tablosu."""
    num_indices = numeric_cols or set()
    head_cells = "".join(
        f"<th class='{'num' if i in num_indices else ''}'>{html.escape(h)}</th>"
        for i, h in enumerate(headers)
    )
    body_rows: list[str] = []
    for row in rows:
        cells: list[str] = []
        for idx, value in enumerate(row):
            escaped = html.escape(str(value))
            if unit_col is not None and idx == unit_col:
                cell_html = f"<span class='unit-pill'>{escaped}</span>"
            else:
                cell_html = escaped
            cls = " class='num'" if idx in num_indices else ""
            cells.append(f"<td{cls}>{cell_html}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")

    table_html = (
        "<div class='mhrs-table-wrap'>"
        "<table class='mhrs-table'>"
        f"<thead><tr>{head_cells}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_api_error(error: ApiClientError, *, context: str = "") -> None:
    """API bağlantı veya HTTP hatalarını kullanıcı dostu Türkçe mesajla göster."""
    prefix = f"**{context}** — " if context else ""
    if error.is_connection_error:
        st.error(
            f"{prefix}{error.message}\n\n"
            "FastAPI demo servisini ayrı bir terminalde şu komutla başlatabilirsiniz:\n"
            "`.venv\\Scripts\\python.exe -m uvicorn "
            "mhrs_noshow.demo.app:create_demo_app --factory "
            "--host 127.0.0.1 --port 8000 --workers 1`"
        )
        return

    status_part = (
        f"HTTP {error.status_code}" if error.status_code is not None else "Hata"
    )
    code_part = f" · `{error.error_code}`" if error.error_code else ""
    st.error(f"{prefix}**{status_part}{code_part}** — {error.message}")
    if error.details:
        with st.expander("Hata ayrıntıları"):
            st.json(error.details)


def render_raw_json_expander(title: str, result: ApiResult) -> None:
    """Ham HTTP JSON yanıtını isteğe bağlı genişletilebilir alanda göster."""
    with st.expander(f"{title} (HTTP {result.status_code})"):
        st.caption(f"Uç nokta: `{result.url}`")
        st.json(result.data)


def fetch_health_and_model(client: MhrsApiClient) -> None:
    """GET /health ve GET /api/v1/model/info sonuçlarını oturum durumuna kaydet."""
    try:
        health_res = client.get_health()
        st.session_state["health_result"] = health_res
        st.session_state["health_error"] = None
    except ApiClientError as exc:
        st.session_state["health_result"] = None
        st.session_state["health_error"] = exc
        st.session_state["model_info_result"] = None
        st.session_state["model_info_error"] = None
        return

    try:
        info_res = client.get_model_info()
        st.session_state["model_info_result"] = info_res
        st.session_state["model_info_error"] = None
    except ApiClientError as exc:
        st.session_state["model_info_result"] = None
        st.session_state["model_info_error"] = exc


def fetch_e2e_demo(client: MhrsApiClient) -> None:
    """GET /api/v1/demo/e2e çağrısını gerçekleştir ve oturum durumuna yaz."""
    try:
        demo_res = client.get_e2e_demo()
        st.session_state["e2e_demo_result"] = demo_res
        st.session_state["e2e_demo_error"] = None
    except ApiClientError as exc:
        st.session_state["e2e_demo_result"] = None
        st.session_state["e2e_demo_error"] = exc


def fetch_demo_cases(client: MhrsApiClient) -> None:
    """GET /api/v1/demo/cases çağrısını gerçekleştir ve oturum durumuna yaz."""
    try:
        res = client.get_demo_cases()
        st.session_state["demo_cases_result"] = res
        st.session_state["demo_cases_error"] = None
    except ApiClientError as exc:
        st.session_state["demo_cases_result"] = None
        st.session_state["demo_cases_error"] = exc


def fetch_demo_case_detail(
    client: MhrsApiClient,
    case_id: str,
    *,
    state_prefix: str = "selected_case",
) -> None:
    """GET /api/v1/demo/cases/{case_id} çağrısını gerçekleştir."""
    try:
        res = client.get_demo_case(case_id)
        st.session_state[f"{state_prefix}_result"] = res
        st.session_state[f"{state_prefix}_error"] = None
        st.session_state[f"{state_prefix}_id"] = case_id
    except ApiClientError as exc:
        st.session_state[f"{state_prefix}_result"] = None
        st.session_state[f"{state_prefix}_error"] = exc


def fetch_demo_performance(client: MhrsApiClient) -> None:
    """GET /api/v1/demo/model-performance çağrısını gerçekleştir."""
    try:
        res = client.get_demo_model_performance()
        st.session_state["perf_result"] = res
        st.session_state["perf_error"] = None
    except ApiClientError as exc:
        st.session_state["perf_result"] = None
        st.session_state["perf_error"] = exc


def render_sidebar() -> tuple[MhrsApiClient, MhrsTriyajClient]:
    """Yan menü: Modül 3 & Modül 2 API adresleri, bağlantı kontrolü ve Sunum Modu."""
    default_url = resolve_api_base_url()
    if "api_base_url" not in st.session_state:
        st.session_state["api_base_url"] = default_url
    default_m2_url = resolve_triyaj_api_base_url()
    if "triyaj_api_base_url" not in st.session_state:
        st.session_state["triyaj_api_base_url"] = default_m2_url

    with st.sidebar:
        st.markdown("### 🏥 MHRS Modül 3")
        st.caption("Canlı Demo İstemcisi (Salt Okunur HTTP)")
        st.divider()

        api_url = st.text_input(
            "FastAPI Sunucu Adresi",
            value=st.session_state["api_base_url"],
            help=(
                "Varsayılan: http://127.0.0.1:8000 (MHRS_API_BASE_URL ortam değişkeni)"
            ),
        )
        cleaned_url = resolve_api_base_url(api_url)
        if cleaned_url != st.session_state["api_base_url"]:
            st.session_state["api_base_url"] = cleaned_url
            for key in (
                "health_result",
                "health_error",
                "model_info_result",
                "model_info_error",
                "schedule_result",
                "schedule_error",
                "risk_result",
                "risk_error",
                "e2e_demo_result",
                "e2e_demo_error",
                "demo_cases_result",
                "demo_cases_error",
                "selected_case_result",
                "selected_case_error",
                "bonus_case_result",
                "bonus_case_error",
                "perf_result",
                "perf_error",
                "sim_result",
                "sim_error",
            ):
                st.session_state.pop(key, None)

        client = MhrsApiClient(base_url=cleaned_url)

        m2_url = st.text_input(
            "Modül 2 Triyaj API Adresi",
            value=st.session_state["triyaj_api_base_url"],
            help=(
                "Varsayılan: http://127.0.0.1:8001 "
                "(MHRS_TRIYAJ_API_BASE_URL ortam değişkeni)"
            ),
        )
        cleaned_m2_url = resolve_triyaj_api_base_url(m2_url)
        if cleaned_m2_url != st.session_state["triyaj_api_base_url"]:
            st.session_state["triyaj_api_base_url"] = cleaned_m2_url
            for key in (
                "m2_health_res",
                "m2_health_err",
                "m2_patients_res",
                "m2_patients_err",
                "unified_triyaj_res",
                "unified_triyaj_err",
            ):
                st.session_state.pop(key, None)
        triyaj_client = MhrsTriyajClient(base_url=cleaned_m2_url)

        if st.button("Bağlantıyı Yenile", use_container_width=True):
            with st.spinner("API durumu kontrol ediliyor..."):
                fetch_health_and_model(client)

        health_res: ApiResult | None = st.session_state.get("health_result")
        health_err: ApiClientError | None = st.session_state.get("health_error")
        if health_res is not None:
            status = health_res.data.get("status", "unknown")
            if status == "ok":
                st.markdown(
                    f"<div class='mhrs-banner mhrs-banner-success'>"
                    f"<strong>API Bağlı</strong> (HTTP {health_res.status_code} · ok)"
                    "</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"<div class='mhrs-banner mhrs-banner-warn'>"
                    f"<strong>API Kısıtlı</strong> "
                    f"(HTTP {health_res.status_code} · {html.escape(str(status))})"
                    "</div>",
                    unsafe_allow_html=True,
                )
        elif health_err is not None:
            st.markdown(
                "<div class='mhrs-banner mhrs-banner-error'>"
                "<strong>API Erişilemiyor</strong></div>",
                unsafe_allow_html=True,
            )
        else:
            st.info("API durumu kontrol edilmedi")

        st.divider()
        st.toggle(
            "Sunum Modu (5 Dakikalık Akış)",
            key="presentation_mode",
            help=(
                "Etkinleştirildiğinde 5 ekip üyesinin bölümü sırayla, "
                "Önceki/Sonraki butonları ve konuşmacı notlarıyla gösterilir."
            ),
        )
        st.markdown("#### 5 Ekip Üyesi Sunum Akışı")
        st.markdown(
            "1. **Atakan** — Veri Seti & Model Eğitimi\n"
            "2. **Zeynep** — Hasta Risk Tahmini\n"
            "3. **Duru** — Streamlit / FastAPI Akışı\n"
            "4. **Ebrar** — %70 Yedek Kontenjan Taslağı\n"
            "5. **Bedirhan** — Model Performansı"
        )
        st.divider()
        st.caption(
            "Bu arayüz yalnızca Modül 3 FastAPI yanıtlarını gösterir. "
            "Gerçek hasta verisi, gerçek MHRS bağlantısı, randevu oluşturma "
            "veya otomatik onay içermez."
        )

    return client, triyaj_client


def render_header(base_url: str) -> None:
    """Üst başlık banner'ı ve Modül 2'ye dönüş navigasyonu."""
    safe_url = html.escape(base_url)
    module2_ui_url = html.escape(resolve_module2_ui_url())
    btn_style = (
        "display:inline-flex;align-items:center;gap:6px;padding:0.55rem 1rem;"
        "border-radius:8px;background:#FFFFFF;color:#0F294A;font-weight:700;"
        "font-size:14.5px;text-decoration:none;border:1.5px solid #CBD5E1;"
        "white-space:nowrap;"
    )
    row_style = (
        "display:flex;align-items:center;justify-content:space-between;"
        "gap:12px;flex-wrap:wrap;margin-bottom:0.55rem;"
    )
    st.markdown(
        f"""
        <div class="mhrs-header">
            <div style="{row_style}">
                <div>
                    <h1 style="margin:0;">MHRS AKILLI OTOMASYON — MODÜL 3</h1>
                    <p style="margin:0.25rem 0 0 0;">
                        Randevuya Gelmeme Riski (No-Show) ve Akıllı Randevu Planlama
                    </p>
                </div>
                <a href="{module2_ui_url}" target="_self" style="{btn_style}">
                    ← Modül 2 — AI Triyaj'a dön
                </a>
            </div>
            <div class="mhrs-badge-row">
                <span class="mhrs-badge">HTTP API: {safe_url}</span>
                <span class="mhrs-badge">Yalnızca Sentetik Veri</span>
                <span class="mhrs-badge">Salt Okunur Demo · Otomatik Onay Yok</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# BÖLÜM 1 — GENEL DURUM
# ---------------------------------------------------------------------------
def render_tab_overview(client: MhrsApiClient) -> None:
    col_title, col_btn = st.columns([4.5, 1.5])
    with col_title:
        st.header("1. Genel Durum ve Model Bilgisi")
    with col_btn:
        if st.button(
            "Durumu Yenile",
            key="btn_refresh_overview",
            type="secondary",
            use_container_width=True,
        ):
            with st.spinner("API sağlık ve model bilgileri alınıyor..."):
                fetch_health_and_model(client)

    health_err: ApiClientError | None = st.session_state.get("health_error")
    health_res: ApiResult | None = st.session_state.get("health_result")
    info_err: ApiClientError | None = st.session_state.get("model_info_error")
    info_res: ApiResult | None = st.session_state.get("model_info_result")

    if health_err is not None:
        render_api_error(health_err, context="GET /health başarısız")
        return

    if health_res is None:
        st.info("API durumu henüz sorgulanmadı. 'Durumu Yenile' butonuna basın.")
        return

    health = health_res.data
    info = info_res.data if info_res is not None else None

    api_status = (
        "Bağlı (ok)"
        if health.get("status") == "ok"
        else f"Kısıtlı ({health.get('status')})"
    )
    model_loaded = "Yüklü" if health.get("model_loaded") else "Yüklenemedi"
    db_ready = "Hazır" if health.get("database_ready") else "Hazır Değil"
    model_version = info.get("model_version", "-") if info else "-"
    feature_count = len(info.get("supported_features", [])) if info else "-"

    # İki satırlı dengeli KPI düzeni: 1366x768 ekranda uzun sürüm adı kesilmez.
    kpi_top = st.columns(3)
    kpi_top[0].metric(
        "API Bağlantı Durumu",
        api_status,
        help=f"HTTP {health_res.status_code}",
    )
    kpi_top[1].metric("Model Yüklenme Durumu", model_loaded)
    kpi_top[2].metric("Veritabanı Durumu", db_ready)

    kpi_bottom = st.columns([2, 1])
    kpi_bottom[0].metric("Model Sürümü", str(model_version))
    kpi_bottom[1].metric("Desteklenen Özellik Sayısı", str(feature_count))

    t1, t2 = st.columns(2)
    with t1:
        snap_text = html.escape(format_datetime_tr(health.get("data_snapshot_time")))
        st.markdown(
            f"""
            <div class="mhrs-card-navy">
                <div class="mhrs-card-title">
                    Sentetik Veri Anı (data_snapshot_time)
                </div>
                <div class="mhrs-time-value">{snap_text}</div>
                <div class="mhrs-sub-note">
                    Sentetik SQLite veritabanının sabit referans anıdır;
                    sistem saatinden bağımsızdır.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with t2:
        sys_text = html.escape(format_datetime_tr(health.get("system_time")))
        tz_label = html.escape(str(health.get("timezone", "-")))
        st.markdown(
            f"""
            <div class="mhrs-card">
                <div class="mhrs-card-title">Sistem Zamanı (system_time)</div>
                <div class="mhrs-time-value">{sys_text}</div>
                <div class="mhrs-sub-note">
                    FastAPI sunucusunun anlık bilgisayar saatidir
                    (Saat dilimi: {tz_label}).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if info_err is not None:
        render_api_error(info_err, context="GET /api/v1/model/info başarısız")
    elif info is not None:
        left, right = st.columns([3, 2])
        with left:
            st.markdown("#### Model Özeti")
            risk_labels = info.get("risk_labels", {})
            low_t = risk_labels.get("low_threshold", "-")
            high_t = risk_labels.get("high_threshold", "-")
            low_l = risk_labels.get("low_label", "-")
            med_l = risk_labels.get("medium_label", "-")
            high_l = risk_labels.get("high_label", "-")
            clin_text = (
                "Hayır (yalnızca demo ayarları)"
                if risk_labels.get("clinically_validated") is False
                else str(risk_labels.get("clinically_validated"))
            )
            render_readable_table(
                ["Alan", "Değer"],
                [
                    ["Model Adı", str(info.get("model_name", "-"))],
                    ["Model Sürümü", str(info.get("model_version", "-"))],
                    [
                        "Tahmin Ufku",
                        f"{info.get('prediction_horizon_hours', '-')} saat",
                    ],
                    [
                        "Demo Risk Eşikleri",
                        f"< {low_t} ({low_l}) · < {high_t} ({med_l}) · "
                        f">= {high_t} ({high_l})",
                    ],
                    ["Klinik Doğrulama", clin_text],
                    ["Değerlendirme Tarihi", str(info.get("evaluation_date") or "-")],
                    ["Sözleşme Durumu", str(info.get("contract_status", "-"))],
                    [
                        "Veri Kaynağı",
                        str(info.get("provenance", {}).get("data_source", "-")),
                    ],
                ],
            )

            limitations = info.get("limitations", [])
            if limitations:
                with st.expander("Model ve Sistem Sınırlamaları"):
                    for item in limitations:
                        st.markdown(f"- {item}")

        with right:
            features = info.get("supported_features", [])
            st.markdown(f"#### Desteklenen Özellikler ({len(features)})")
            render_readable_table(
                ["Sıra", "Özellik Adı"],
                [[str(idx), str(name)] for idx, name in enumerate(features, start=1)],
                numeric_cols={0},
            )

    c_raw1, c_raw2 = st.columns(2)
    with c_raw1:
        render_raw_json_expander("Ham JSON — /health", health_res)
    with c_raw2:
        if info_res is not None:
            render_raw_json_expander("Ham JSON — /api/v1/model/info", info_res)


# ---------------------------------------------------------------------------
# BÖLÜM 2 — DOKTOR TAKVİMİ
# ---------------------------------------------------------------------------
def render_tab_schedule(client: MhrsApiClient) -> None:
    st.header("2. Doktor Takvimi (Sentetik SQLite)")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Veri Kaynağı:</strong> <code>sqlite_sentetik</code> — Bu takvim
            eğitim/simülasyon amaçlı sentetik SQLite veritabanından okunur; gerçek
            hasta verisi veya gerçek MHRS takvimi değildir.
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("schedule_form"):
        c1, c2, c3 = st.columns([1.8, 1.8, 2.0])
        doctor_id = c1.number_input(
            "Doktor ID",
            min_value=1,
            max_value=100000,
            value=int(st.session_state.get("schedule_doctor_id", 15)),
            step=1,
        )
        schedule_date = c2.date_input(
            "Tarih",
            value=st.session_state.get("schedule_date", date(2026, 11, 9)),
        )
        c3.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        submitted = c3.form_submit_button(
            "Takvimi Getir / Yenile",
            type="primary",
            use_container_width=True,
        )

    if submitted or (
        "schedule_result" not in st.session_state
        and "schedule_error" not in st.session_state
    ):
        st.session_state["schedule_doctor_id"] = int(doctor_id)
        st.session_state["schedule_date"] = schedule_date
        with st.spinner("Doktor takvimi API üzerinden getiriliyor..."):
            try:
                res = client.get_doctor_schedule(int(doctor_id), schedule_date)
                st.session_state["schedule_result"] = res
                st.session_state["schedule_error"] = None
            except ApiClientError as exc:
                st.session_state["schedule_result"] = None
                st.session_state["schedule_error"] = exc

    sched_err: ApiClientError | None = st.session_state.get("schedule_error")
    sched_res: ApiResult | None = st.session_state.get("schedule_result")

    if sched_err is not None:
        render_api_error(
            sched_err,
            context=f"GET /api/v1/doctors/{int(doctor_id)}/schedule başarısız",
        )
        return

    if sched_res is None:
        return

    data = sched_res.data
    capacity = data.get("capacity", {})
    hours = data.get("hours", {})
    breaks = data.get("breaks", [])
    provenance = data.get("provenance", {})

    breaks_text = (
        ", ".join(format_time_window(b) for b in breaks) if breaks else "Mola yok"
    )
    occupancy = capacity.get("scheduled_occupancy")
    occupancy_text = (
        f"%{occupancy * 100:.1f}" if occupancy is not None else "Bilinmiyor"
    )

    kpi1 = st.columns(3)
    kpi1[0].metric(
        "Toplam Kapasite",
        f"{capacity.get('computed_slots', 0)} slot",
        help=f"Slot süresi: {data.get('slot_minutes', '-')} dk",
    )
    kpi1[1].metric("Aktif Randevu", f"{capacity.get('active_bookings', 0)} adet")
    kpi1[2].metric("Boş Slot", f"{capacity.get('free_slots', 0)} adet")

    kpi2 = st.columns(2)
    kpi2[0].metric(
        "İptal Edilen Randevu", f"{capacity.get('cancelled_bookings', 0)} adet"
    )
    kpi2[1].metric(
        "Plan Doluluğu",
        occupancy_text,
        help=(
            "Aktif randevu / toplam slot oranı; gerçek hekim hizmet kullanımı değildir."
        ),
    )

    slot_min = data.get("slot_minutes", "-")
    render_readable_table(
        ["Çalışma Saatleri", "Mola Saatleri", "Veri Kaynağı", "Sentetik Veri Anı"],
        [
            [
                f"{format_time_window(hours)} ({slot_min} dk slot)",
                breaks_text,
                str(provenance.get("data_source", "-")),
                format_datetime_tr(provenance.get("data_time")),
            ]
        ],
    )

    slots = data.get("slots", [])
    if slots:
        slot_rows: list[dict[str, Any]] = []
        for idx, slot in enumerate(slots, start=1):
            raw_status = str(slot.get("status", ""))
            slot_rows.append(
                {
                    "Sıra": idx,
                    "Başlangıç": slot.get("start"),
                    "Bitiş": slot.get("end"),
                    "Saat Aralığı": format_time_window(slot),
                    "Durum": SLOT_STATUS_DISPLAY.get(raw_status, raw_status),
                    "Randevu Sayısı": int(slot.get("booking_count", 0)),
                    "Rezervasyona Uygun": (
                        "Evet" if slot.get("available_for_booking") else "Hayır"
                    ),
                }
            )
        slot_df = pd.DataFrame(slot_rows)

        chart_df = pd.DataFrame(
            {
                "start": [str(s)[:19] for s in slot_df["Başlangıç"]],
                "end": [str(s)[:19] for s in slot_df["Bitiş"]],
                "Durum": slot_df["Durum"],
                "Saat Aralığı": slot_df["Saat Aralığı"],
                "Takvim": f"Doktor #{data.get('doctor_id')}",
            }
        )
        timeline = style_altair_chart(
            alt.Chart(chart_df, title="Günlük Slot Zaman Çizelgesi")
            .mark_bar(size=44, stroke="#FFFFFF", strokeWidth=1.5, cornerRadius=2)
            .encode(
                x=alt.X("start:T", title="Saat", axis=alt.Axis(format="%H:%M")),
                x2="end:T",
                y=alt.Y("Takvim:N", title=None),
                color=alt.Color(
                    "Durum:N",
                    scale=alt.Scale(
                        domain=["Boş", "Dolu", "Geçmiş"],
                        range=[GREEN_BORDER, NAVY_ACCENT, "#94A3B8"],
                    ),
                    legend=alt.Legend(orient="top", title="Slot Durumu"),
                ),
                tooltip=["Saat Aralığı", "Durum"],
            )
            .properties(height=alt.Step(64))
        )
        st.altair_chart(timeline, use_container_width=True)

        st.markdown("#### Slot Listesi")

        def _highlight_slot_status(val: str) -> str:
            if val == "Boş":
                return (
                    f"background-color: {GREEN_BG}; color: {GREEN_TEXT}; "
                    "font-weight: 700;"
                )
            if val == "Dolu":
                return (
                    f"background-color: {INFO_BG}; color: {NAVY_DARK}; "
                    "font-weight: 700;"
                )
            return f"background-color: #EDF2F7; color: {TEXT_SECONDARY};"

        display_df = slot_df[
            ["Sıra", "Saat Aralığı", "Durum", "Randevu Sayısı", "Rezervasyona Uygun"]
        ]
        st.dataframe(
            display_df.style.map(_highlight_slot_status, subset=["Durum"]),
            hide_index=True,
            use_container_width=True,
            height=340,
        )
    else:
        st.warning("Bu doktor ve tarih için slot listesi boş döndü.")

    if data.get("reason"):
        st.caption(f"API Notu: {data['reason']}")

    render_raw_json_expander("Ham JSON — Doktor Takvimi", sched_res)


# ---------------------------------------------------------------------------
# BÖLÜM 3 — NO-SHOW MODEL DEMOSU (SEÇİLEBİLİR SENTETİK HASTA + E2E)
# ---------------------------------------------------------------------------
def render_tab_model_demo(client: MhrsApiClient) -> None:
    st.header("3. No-Show Model Demosu (Seçilebilir Sentetik Hasta)")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-warn">
            <strong>
                Bağımsız sentetik demo — gerçek hasta verisi kullanılmaz.
            </strong><br>
            Aşağıdaki sentetik demo hastaları bağımsız fixture üzerinden mevcut
            eğitilmiş LogisticRegression pipeline'ı ile gerçek zamanlı tahmin
            üretir. Olasılıklar elle yazılmaz; risk etiketi doğrudan API'den alınır.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### Seçilebilir Sentetik Hasta / Randevu Tahmini")
    if "demo_cases_result" not in st.session_state:
        c_load, c_note = st.columns([2.2, 3.8])
        with c_load:
            if st.button(
                "Sentetik Vakaları Yükle",
                key="btn_load_demo_cases_tab3",
                type="primary",
                use_container_width=True,
            ):
                with st.spinner("Seçilebilir sentetik demo vakaları alınıyor..."):
                    fetch_demo_cases(client)
        with c_note:
            st.caption(
                "Farklı sentetik hastalar arasından seçim yapmak için "
                "`GET /api/v1/demo/cases` listesini yükleyin."
            )

    cases_err: ApiClientError | None = st.session_state.get("demo_cases_error")
    cases_res: ApiResult | None = st.session_state.get("demo_cases_result")

    if cases_err is not None:
        render_api_error(cases_err, context="GET /api/v1/demo/cases başarısız")
        if cases_err.status_code == 404:
            st.warning(
                "Not: `/api/v1/demo/cases` yalnızca demo factory "
                "(`mhrs_noshow.demo.app:create_demo_app`) ile başlatılan "
                "sunucuda aktiftir."
            )
    elif cases_res is not None:
        case_items = cases_res.data.get("cases", [])
        if case_items:
            case_map = {item["case_id"]: item for item in case_items}
            case_ids = list(case_map.keys())
            c_sel, c_go, c_ref = st.columns([3.4, 1.8, 1.0])
            with c_sel:
                chosen_id = st.selectbox(
                    "Sentetik Demo Hastası / Randevu Seçin",
                    options=case_ids,
                    format_func=lambda cid: str(case_map[cid]["label"]),
                    key="demo_case_selector",
                )
            with c_go:
                st.markdown(
                    "<div style='height: 1.85rem;'></div>", unsafe_allow_html=True
                )
                predict_clicked = st.button(
                    "Tahmini Getir",
                    key="btn_fetch_selected_case",
                    type="primary",
                    use_container_width=True,
                )
            with c_ref:
                st.markdown(
                    "<div style='height: 1.85rem;'></div>", unsafe_allow_html=True
                )
                if st.button(
                    "Yenile",
                    key="btn_refresh_cases",
                    type="secondary",
                    use_container_width=True,
                ):
                    with st.spinner("Vaka listesi yenileniyor..."):
                        fetch_demo_cases(client)

            if predict_clicked:
                with st.spinner("Seçilen sentetik vaka API üzerinden sorgulanıyor..."):
                    fetch_demo_case_detail(
                        client, chosen_id, state_prefix="selected_case"
                    )

            sel_err: ApiClientError | None = st.session_state.get("selected_case_error")
            sel_res: ApiResult | None = st.session_state.get("selected_case_result")

            if sel_err is not None:
                render_api_error(
                    sel_err,
                    context=f"GET /api/v1/demo/cases/{chosen_id} başarısız",
                )
            elif sel_res is None:
                st.markdown(
                    """
                    <div class="mhrs-banner mhrs-banner-info">
                        Bir sentetik hasta seçip <strong>Tahmini Getir</strong>
                        butonuna basın; gerçek model olasılığı ve risk etiketi
                        API yanıtından okunacaktır.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                cdata = sel_res.data
                cpred = cdata.get("prediction", {})
                cprov = cpred.get("provenance", {})
                cprob = cpred.get("probability")
                crisk = cpred.get("risk_level")
                cstatus = str(cpred.get("status", "-"))

                st.caption(f"Senaryo Açıklaması: {cdata.get('description', '-')}")

                left, right = st.columns([2, 3])
                with left:
                    card_color = (
                        RED_TEXT
                        if crisk == "yuksek"
                        else (AMBER_TEXT if crisk == "orta" else NAVY_DARK)
                    )
                    st.markdown(
                        f"""
                        <div class="mhrs-card-navy">
                            <div class="mhrs-card-title">
                                No-Show Olasılığı (Durum: {html.escape(cstatus)})
                            </div>
                            <div
                                class="mhrs-big-value"
                                style="color:{card_color};"
                            >
                                {html.escape(format_probability_pct(cprob))}
                            </div>
                            <div class="mhrs-sub-note">
                                Ham olasılık:
                                <code>{html.escape(format_probability_raw(cprob))}</code><br>
                                API Risk Etiketi:
                                <strong>{html.escape(format_risk_label(crisk))}</strong>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if cstatus == "risk_unknown":
                        st.markdown(
                            """
                            <div class="mhrs-banner mhrs-banner-warn">
                                <strong>Bilinmeyen risk sıfır risk değildir.</strong>
                                24 saatlik tahmin penceresine ulaşılmadığı için
                                <code>probability = null</code> döndürülmüştür.
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    else:
                        st.caption(
                            "Risk etiketi doğrudan API yanıtından alınır; "
                            "arayüzde yeniden hesaplanmaz."
                        )

                with right:
                    render_readable_table(
                        ["Alan", "API Yanıtı"],
                        [
                            ["Hasta ID", str(cdata.get("patient_id", "-"))],
                            ["Randevu ID", str(cpred.get("appointment_id", "-"))],
                            ["Doktor ID", str(cdata.get("doctor_id", "-"))],
                            [
                                "Tahmin Zamanı (24 saat kesimi)",
                                format_datetime_tr(cpred.get("prediction_time")),
                            ],
                            [
                                "Randevu Zamanı",
                                format_datetime_tr(cdata.get("appointment_time")),
                            ],
                            [
                                "No-Show Olasılığı",
                                f"{format_probability_pct(cprob)} "
                                f"({format_probability_raw(cprob)})",
                            ],
                            ["Risk Etiketi", format_risk_label(crisk)],
                            ["Model Sürümü", str(cpred.get("model_version", "-"))],
                            ["Veri Kaynağı", str(cprov.get("data_source", "-"))],
                            ["Tahmin Kaynağı", str(cprov.get("source", "-"))],
                            ["Gerekçe", str(cpred.get("reason", "-"))],
                        ],
                    )

                c_feat_vals = cdata.get("feature_values", {})
                if c_feat_vals:
                    with st.expander(
                        "Seçili Vaka Model Girdi Özellikleri (14 Özellik)"
                    ):
                        render_readable_table(
                            ["Özellik", "Değer"],
                            [[str(k), str(v)] for k, v in c_feat_vals.items()],
                        )

                render_raw_json_expander(
                    f"Ham JSON — /api/v1/demo/cases/{cdata.get('case_id')}",
                    sel_res,
                )

    st.divider()
    st.markdown("### Klasik Bağımsız E2E Demo Akışı (`GET /api/v1/demo/e2e` — #9001)")
    c_btn, c_info = st.columns([2.2, 3.8])
    with c_btn:
        run_clicked = st.button(
            "Uçtan Uca Demo Başlat",
            key="btn_run_e2e_demo",
            type="secondary",
            use_container_width=True,
        )
    with c_info:
        st.caption(
            "Mevcut `/api/v1/demo/e2e` uç noktası (#9001) geriye dönük uyumlu "
            "olarak korunmuştur."
        )

    if run_clicked:
        with st.spinner("Bağımsız uçtan uca demo yanıtı API'den alınıyor..."):
            fetch_e2e_demo(client)

    demo_err: ApiClientError | None = st.session_state.get("e2e_demo_error")
    demo_res: ApiResult | None = st.session_state.get("e2e_demo_result")

    if demo_err is not None:
        render_api_error(demo_err, context="GET /api/v1/demo/e2e başarısız")
        return

    if demo_res is None:
        return

    flow = demo_res.data.get("independent_model_flow", {})
    prediction = flow.get("prediction", {})
    prov = prediction.get("provenance", {})

    probability = prediction.get("probability")
    risk_level = prediction.get("risk_level")
    prediction_time = prediction.get("prediction_time")
    appointment_time = compute_appointment_time_from_prediction(prediction_time, 24)

    left, right = st.columns([2, 3])
    with left:
        prob_pct = html.escape(format_probability_pct(probability))
        prob_raw = html.escape(format_probability_raw(probability))
        risk_txt = html.escape(format_risk_label(risk_level))
        st.markdown(
            f"""
            <div class="mhrs-card-navy">
                <div class="mhrs-card-title">
                    E2E #9001 No-Show Olasılığı
                </div>
                <div class="mhrs-big-value">{prob_pct}</div>
                <div class="mhrs-sub-note">
                    Ham olasılık: <code>{prob_raw}</code><br>
                    API Risk Etiketi: <strong>{risk_txt}</strong>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right:
        render_readable_table(
            ["Alan", "API Yanıtı"],
            [
                ["Randevu ID", str(prediction.get("appointment_id", "-"))],
                [
                    "Tahmin Zamanı (24 saat kesimi)",
                    format_datetime_tr(prediction_time),
                ],
                ["Randevu Zamanı", format_datetime_tr(appointment_time)],
                [
                    "No-Show Olasılığı",
                    f"{format_probability_pct(probability)} "
                    f"({format_probability_raw(probability)})",
                ],
                ["Risk Etiketi", format_risk_label(risk_level)],
                ["Model Sürümü", str(prediction.get("model_version", "-"))],
                ["Veri Kaynağı", str(prov.get("data_source", "-"))],
                ["Tahmin Kaynağı", str(prov.get("source", "-"))],
                ["Fixture Kimliği", str(flow.get("fixture_id", "-"))],
            ],
        )

    render_raw_json_expander("Ham JSON — /api/v1/demo/e2e", demo_res)


# ---------------------------------------------------------------------------
# BÖLÜM 4 — BİLİNMEYEN RİSK ÖRNEĞİ
# ---------------------------------------------------------------------------
def render_tab_unknown_risk(client: MhrsApiClient) -> None:
    st.header("4. Bilinmeyen Risk Örneği (24 Saat Tahmin Penceresi Kuralı)")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-warn">
            <strong>Bilinmeyen risk sıfır risk değildir.</strong><br>
            Randevunun 24 saatlik tahmin kesimine henüz ulaşılmamışsa model geleceği
            varsaymaz; <code>status = risk_unknown</code>,
            <code>probability = null</code> ve <code>risk_level = null</code>
            döndürür. <code>null</code> değeri hiçbir zaman %0 olarak sunulmaz.
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("unknown_risk_form"):
        c1, c2 = st.columns([3, 1.6])
        appointment_id = c1.number_input(
            "Randevu ID (Sentetik SQLite)",
            min_value=1,
            max_value=10000000,
            value=int(st.session_state.get("risk_appointment_id", 5512)),
            step=1,
        )
        c2.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        submitted = c2.form_submit_button(
            "Risk Sorgula / Yenile",
            type="primary",
            use_container_width=True,
        )

    if submitted or (
        "risk_result" not in st.session_state and "risk_error" not in st.session_state
    ):
        st.session_state["risk_appointment_id"] = int(appointment_id)
        with st.spinner("Randevu riski API üzerinden sorgulanıyor..."):
            try:
                res = client.get_appointment_risk(int(appointment_id))
                st.session_state["risk_result"] = res
                st.session_state["risk_error"] = None
            except ApiClientError as exc:
                st.session_state["risk_result"] = None
                st.session_state["risk_error"] = exc

    risk_err: ApiClientError | None = st.session_state.get("risk_error")
    risk_res: ApiResult | None = st.session_state.get("risk_result")

    col_sqlite, col_e2e = st.columns(2)

    with col_sqlite:
        st.markdown("#### Normal SQLite Risk Sorgusu")
        st.caption(f"Randevu #{int(appointment_id)} · Kaynak: `sqlite_sentetik`")
        if risk_err is not None:
            render_api_error(risk_err, context="Risk sorgusu başarısız")
        elif risk_res is not None:
            rdata = risk_res.data
            rprov = rdata.get("provenance", {})
            prob = rdata.get("probability")
            rlevel = rdata.get("risk_level")
            status = str(rdata.get("status", "-"))

            st.markdown(
                f"""
                <div class="mhrs-card-navy">
                    <div class="mhrs-card-title">Durum: {html.escape(status)}</div>
                    <div class="mhrs-big-value">
                        {html.escape(format_probability_pct(prob))}
                    </div>
                    <div class="mhrs-sub-note">
                        Risk Etiketi:
                        <strong>{html.escape(format_risk_label(rlevel))}</strong><br>
                        Neden Kodu:
                        <code>{html.escape(str(rdata.get("reason_code", "-")))}</code>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            render_readable_table(
                ["Alan", "Değer"],
                [
                    ["Randevu ID", str(rdata.get("appointment_id", "-"))],
                    ["Durum (status)", status],
                    ["Olasılık (probability)", format_probability_raw(prob)],
                    ["Risk Etiketi (risk_level)", format_risk_label(rlevel)],
                    ["Neden Kodu (reason_code)", str(rdata.get("reason_code", "-"))],
                    ["Açıklama", str(rdata.get("reason", "-"))],
                    [
                        "Tahmin Kesim Zamanı",
                        format_datetime_tr(rdata.get("prediction_time")),
                    ],
                    ["Sentetik Veri Anı", format_datetime_tr(rprov.get("data_time"))],
                    ["Veri Kaynağı", str(rprov.get("data_source", "-"))],
                    ["Tahmin Kaynağı", str(rprov.get("source", "-"))],
                ],
            )

    with col_e2e:
        st.markdown("#### Bağımsız E2E Demo Tahmini")
        st.caption("Fixture · Kaynak: `bagimsiz_fixture`")
        demo_res: ApiResult | None = st.session_state.get("e2e_demo_result")
        if demo_res is None:
            st.markdown(
                """
                <div class="mhrs-banner mhrs-banner-info">
                    Bağımsız E2E demo henüz çalıştırılmadı. Yan yana karşılaştırma için
                    <strong>3. No-Show Model Demosu</strong> sekmesinden
                    <strong>Uçtan Uca Demo Başlat</strong> butonuna basın.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            pred = demo_res.data.get("independent_model_flow", {}).get("prediction", {})
            dprov = pred.get("provenance", {})
            dprob = pred.get("probability")
            dlevel = pred.get("risk_level")
            dstatus = str(pred.get("status", "-"))

            st.markdown(
                f"""
                <div class="mhrs-card">
                    <div class="mhrs-card-title">Durum: {html.escape(dstatus)}</div>
                    <div
                        class="mhrs-big-value"
                        style="color:{GREEN_TEXT};"
                    >
                        {html.escape(format_probability_pct(dprob))}
                    </div>
                    <div class="mhrs-sub-note">
                        Risk Etiketi:
                        <strong>{html.escape(format_risk_label(dlevel))}</strong><br>
                        Neden Kodu:
                        <code>{html.escape(str(pred.get("reason_code", "-")))}</code>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            render_readable_table(
                ["Alan", "Değer"],
                [
                    ["Randevu ID", str(pred.get("appointment_id", "-"))],
                    ["Durum (status)", dstatus],
                    ["Olasılık (probability)", format_probability_raw(dprob)],
                    ["Risk Etiketi (risk_level)", format_risk_label(dlevel)],
                    ["Neden Kodu (reason_code)", str(pred.get("reason_code", "-"))],
                    ["Açıklama", str(pred.get("reason", "-"))],
                    [
                        "Tahmin Kesim Zamanı",
                        format_datetime_tr(pred.get("prediction_time")),
                    ],
                    ["Fixture Veri Anı", format_datetime_tr(dprov.get("data_time"))],
                    ["Veri Kaynağı", str(dprov.get("data_source", "-"))],
                    ["Tahmin Kaynağı", str(dprov.get("source", "-"))],
                ],
            )

    if risk_res is not None:
        render_raw_json_expander("Ham JSON — Randevu Risk Sorgusu", risk_res)


# ---------------------------------------------------------------------------
# BÖLÜM 5 — AKILLI ÇİZELGELEME + BONUS 1 (%70 ÜZERİ YEDEK KONTENJAN TASLAĞI)
# ---------------------------------------------------------------------------
def _render_bonus_backup_section(client: MhrsApiClient) -> None:
    st.markdown("### Bonus 1 — %70 Üzeri Riskte Deneysel Yedek Kontenjan Taslağı")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Kural:</strong> <code>BONUS_BACKUP_THRESHOLD = 0.70</code>
            (kesin koşul: <code>probability &gt; 0.70</code>; <code>0.7000</code>
            tetiklenmez, <code>0.7001</code> tetiklenir). Bu kural
            <code>0.30 / 0.65</code> risk etiketlerinden ve <code>0.19</code>
            değerlendirme eşiğinden bağımsızdır. Yalnız simülasyon taslağıdır;
            insan onayı zorunludur ve otomatik onay verilmez.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "demo_cases_result" not in st.session_state:
        c_load_b, c_note_b = st.columns([2.4, 3.6])
        with c_load_b:
            if st.button(
                "Yedek Senaryolarını Yükle",
                key="btn_load_demo_cases_tab5",
                type="primary",
                use_container_width=True,
            ):
                with st.spinner("Sentetik demo vakaları API'den alınıyor..."):
                    fetch_demo_cases(client)
        with c_note_b:
            st.caption(
                "Yüksek riskli (>%70) senaryoyu değerlendirmek için "
                "`GET /api/v1/demo/cases` listesini yükleyin."
            )

    cases_err: ApiClientError | None = st.session_state.get("demo_cases_error")
    cases_res: ApiResult | None = st.session_state.get("demo_cases_result")

    if cases_err is not None:
        render_api_error(cases_err, context="GET /api/v1/demo/cases başarısız")
        return

    if cases_res is None:
        return

    case_items = cases_res.data.get("cases", [])
    if not case_items:
        return

    case_map = {item["case_id"]: item for item in case_items}
    case_ids = list(case_map.keys())
    default_idx = (
        case_ids.index("case-9021-yuksek-bonus")
        if "case-9021-yuksek-bonus" in case_ids
        else 0
    )

    c_sel, c_btn = st.columns([3.8, 2.2])
    with c_sel:
        bonus_case_id = st.selectbox(
            "Yedek Kuralı Değerlendirilecek Sentetik Vaka",
            options=case_ids,
            index=default_idx,
            format_func=lambda cid: str(case_map[cid]["label"]),
            key="bonus_case_selector",
        )
    with c_btn:
        st.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        eval_clicked = st.button(
            "Yedek Kuralını Değerlendir",
            key="btn_eval_bonus_backup",
            type="primary",
            use_container_width=True,
        )

    if eval_clicked:
        with st.spinner("Gerçek model tahmini ve %70 yedek kuralı sorgulanıyor..."):
            fetch_demo_case_detail(client, bonus_case_id, state_prefix="bonus_case")

    b_err: ApiClientError | None = st.session_state.get("bonus_case_error")
    b_res: ApiResult | None = st.session_state.get("bonus_case_result")

    if b_err is not None:
        render_api_error(
            b_err, context=f"GET /api/v1/demo/cases/{bonus_case_id} başarısız"
        )
        return

    if b_res is None:
        st.caption(
            "Canlı göstermek için bir vaka seçip **Yedek Kuralını Değerlendir** "
            "butonuna basın (varsayılan yüksek riskli senaryo: #9021)."
        )
        return

    cdata = b_res.data
    bonus = cdata.get("bonus_backup", {})
    status_label = str(bonus.get("status_label", "-"))
    p_prob = bonus.get("primary_probability")
    threshold = float(bonus.get("threshold", 0.70))
    proposal = bonus.get("proposal")

    banner_cls = (
        "mhrs-banner-success"
        if "OLUŞTURULDU" in status_label
        else (
            "mhrs-banner-warn"
            if "BİLİNMİYOR" in status_label or "BULUNAMADI" in status_label
            else "mhrs-banner-info"
        )
    )
    st.markdown(
        f"""
        <div class="mhrs-banner {banner_cls}">
            <strong>Sonuç: {html.escape(status_label)}</strong><br>
            {html.escape(str(bonus.get("reason", "")))}
        </div>
        """,
        unsafe_allow_html=True,
    )

    bkpi = st.columns(3)
    bkpi[0].metric(
        "Birincil Randevu ID",
        f"#{bonus.get('primary_appointment_id', '-')}",
    )
    bkpi[1].metric(
        "Gerçek Model Olasılığı",
        format_probability_pct(p_prob),
    )
    bkpi[2].metric(
        "Bonus Eşik Değeri",
        f"> %{threshold * 100:.0f}",
        help="Kesin koşul: probability > 0.70",
    )

    if proposal is not None:
        pair = proposal.get("pair_analysis") or {}
        st.markdown(
            """
            <div class="mhrs-banner mhrs-banner-warn">
                <strong>Önemli Ayrım (Deneysel Yedek Kontenjan):</strong>
                Bu taslak boş bir normal randevu saatine yerleştirilen kayıt
                değildir. Deneysel olarak mevcut randevuyla <strong>aynı zaman
                aralığına</strong> önerilen yedek kontenjandır. Gerçek randevu
                kaydı oluşturulmaz ve otomatik onay verilmez.
            </div>
            """,
            unsafe_allow_html=True,
        )

        # İki adayın (YEDEK-9051 vs YEDEK-9050) yan yana net karşılaştırması
        checks_by_id = {
            str(ch.get("candidate_request_id")): ch
            for ch in bonus.get("conflict_checks", [])
        }
        c_rej, c_ok = st.columns(2)
        with c_rej:
            ch_9051 = checks_by_id.get("YEDEK-9051")
            rej_codes = (
                ", ".join(ch_9051.get("rejection_codes", []))
                if ch_9051
                else "HASTA_CAKISMASI"
            )
            rej_note = (
                str(ch_9051.get("note", ""))
                if ch_9051
                else "Hasta çakışması nedeniyle reddedildi."
            )
            st.markdown(
                f"""
                <div class="mhrs-banner mhrs-banner-error">
                    <strong>YEDEK-9051 (Hasta #9051) — Reddedildi</strong><br>
                    Ret kodu: <code>{html.escape(rej_codes)}</code><br>
                    {html.escape(rej_note)}
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_ok:
            slot_txt = format_time_window(proposal.get("window"))
            b_prob = bonus.get("backup_model_probability")
            b_prob_line = (
                f"<br>Yedek adayın kendi model olasılığı: "
                f"<strong>{html.escape(format_probability_pct(b_prob))}</strong>"
                if b_prob is not None
                else ""
            )
            st.markdown(
                f"""
                <div class="mhrs-banner mhrs-banner-success">
                    <strong>YEDEK-9050 (Hasta #{bonus.get("backup_patient_id")}) —
                    Taslak Oluşturuldu</strong><br>
                    Aralık: <strong>{html.escape(slot_txt)}</strong> · Tür:
                    <code>{html.escape(str(proposal.get("kind", "-")))}</code>
                    {b_prob_line}<br>
                    <code>simulation_only=true</code> ·
                    <code>requires_human_approval=true</code> ·
                    <code>automatically_approved=false</code>
                </div>
                """,
                unsafe_allow_html=True,
            )

        render_readable_table(
            ["Yedek Taslağı Alanı", "API Yanıtı"],
            [
                ["Birincil Randevu ID", f"#{bonus.get('primary_appointment_id')}"],
                [
                    "Seçilen Yedek Hasta / Talep",
                    f"Hasta #{bonus.get('backup_patient_id')} · "
                    f"{bonus.get('backup_request_id')}",
                ],
                [
                    "Yedek Aday Gerçek Model Olasılığı",
                    format_probability_pct(bonus.get("backup_model_probability")),
                ],
                ["Önerilen Zaman Aralığı", format_time_window(proposal.get("window"))],
                ["Öneri Türü", str(proposal.get("kind", "-"))],
                [
                    "Birlikte Gelme Olasılığı (both_show / joint_upper)",
                    f"%{float(pair.get('both_show', 0)) * 100:.2f} / "
                    f"üst sınır %{float(pair.get('joint_upper', 0)) * 100:.2f}",
                ],
                [
                    "Beklenen Demo Maliyeti / Fark (puan — TL değil)",
                    f"{float(pair.get('expected_cost', 0)):.2f} puan "
                    f"(fark: {float(pair.get('cost_difference', 0)):+.2f} puan)",
                ],
                ["Taslağın Gerekçesi", str(proposal.get("reason", "-"))],
                [
                    "Güvenlik ve Onay Bayrakları",
                    "simulation_only=true · requires_human_approval=true · "
                    "automatically_approved=false",
                ],
            ],
        )

    with st.expander("Eşik Sınır Davranışları (Kesin Kural: probability > 0.70)"):
        render_readable_table(
            ["Örnek Olasılık", "Kural Sonucu", "Açıklama"],
            [
                ["0.6999", "Tetiklenmez", "0.70 eşiğinin altında"],
                ["0.7000", "Tetiklenmez", "Kesin büyük (>) koşulu sağlanmaz"],
                ["0.7001", "Tetiklenir", "0.70 eşiği aşıldı — aday kontrolü başlar"],
                ["null", "Değerlendirilemez", "Risk bilinmiyor; asla %0 sayılmaz"],
            ],
        )

    checks = bonus.get("conflict_checks", [])
    if checks:
        st.markdown("#### Yedek Aday Çakışma ve Uygunluk Kontrolleri")
        render_readable_table(
            ["Aday Talep", "Hasta ID", "Uygunluk", "Ret Kodları", "Açıklama"],
            [
                [
                    str(ch.get("candidate_request_id", "-")),
                    str(ch.get("patient_id", "-")),
                    "Uygun" if ch.get("eligible") else "Reddedildi",
                    ", ".join(ch.get("rejection_codes", [])) or "Yok",
                    str(ch.get("note", "-")),
                ]
                for ch in checks
            ],
            numeric_cols={1},
        )

    render_raw_json_expander("Ham JSON — %70 Bonus Yedek Değerlendirmesi", b_res)


def render_tab_scheduling(client: MhrsApiClient) -> None:
    st.header("5. Akıllı Çizelgeleme ve %70 Yedek Kontenjan Taslağı")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-warn">
            <strong>Öneriler yalnızca taslaktır.</strong> Gerçek randevu oluşturma,
            taşıma, iptal veya otomatik onay işlemi yapılmaz
            (<code>requires_human_approval = true</code>,
            <code>automatically_approved = false</code>,
            <code>simulation_only = true</code>).
        </div>
        """,
        unsafe_allow_html=True,
    )

    _render_bonus_backup_section(client)

    st.divider()
    st.markdown("### Bağımsız E2E Çizelgeleme Karşılaştırması (Strateji A vs B)")
    col_btn, col_note = st.columns([2.4, 3.6])
    with col_btn:
        if st.button(
            "Çizelgeleme Çıktısını Yenile",
            key="btn_refresh_scheduling",
            type="secondary",
            use_container_width=True,
        ):
            with st.spinner("Bağımsız E2E çizelgeleme çıktısı API'den alınıyor..."):
                fetch_e2e_demo(client)
    with col_note:
        st.caption(
            "Bu bölüm `GET /api/v1/demo/e2e` yanıtındaki A (kronolojik) ve "
            "B (komşu beklenen katılım yüküne dayalı) alternatiflerini gösterir."
        )

    demo_err: ApiClientError | None = st.session_state.get("e2e_demo_error")
    demo_res: ApiResult | None = st.session_state.get("e2e_demo_result")

    if demo_err is not None:
        render_api_error(demo_err, context="GET /api/v1/demo/e2e başarısız")
        return

    if demo_res is None:
        st.markdown(
            """
            <div class="mhrs-banner mhrs-banner-info">
                Çizelgeleme önerilerini görmek için
                <strong>Çizelgeleme Çıktısını Yenile</strong> butonuna veya
                Bölüm 3'teki <strong>Uçtan Uca Demo Başlat</strong> butonuna basın.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    flow = demo_res.data.get("independent_model_flow", {})
    chrono = flow.get("chronological_recommendation", {})
    risk_aware = flow.get("risk_aware_recommendation", {})
    conflicts = flow.get("conflicts", [])
    alt_prob = flow.get("alternative_probability")
    alt_reason = flow.get("alternative_risk_reason", "")
    handoff = flow.get("handoff_explanation", "")

    chrono_proposals = chrono.get("proposals", [])
    risk_proposals = risk_aware.get("proposals", [])

    top_a = chrono_proposals[0] if chrono_proposals else None
    top_b = risk_proposals[0] if risk_proposals else None

    kpi_r1 = st.columns(2)
    kpi_r1[0].metric(
        "Strateji A (Kronolojik İlk Alternatif)",
        format_time_window(top_a.get("window")) if top_a else "-",
    )
    kpi_r1[1].metric(
        "Strateji B (Önerilen Alternatif)",
        format_time_window(top_b.get("window")) if top_b else "-",
        help="Komşu randevuların beklenen katılım yükü en düşük uygun saat.",
    )

    kpi_r2 = st.columns(2)
    kpi_r2[0].metric(
        "Önerilen Slot Komşu Yükü",
        f"{top_b['pressure']:.4f} kişi eşd."
        if top_b and top_b.get("pressure") is not None
        else "-",
        help=(
            "Komşu randevuların beklenen katılım toplamıdır; "
            "adayın kendi olasılığı değildir."
        ),
    )
    kpi_r2[1].metric(
        "Yeni Alternatifin Kendi Riski",
        format_probability_pct(alt_prob),
        help="09:00 randevusunun No-Show olasılığı yeni saate aktarılmaz.",
    )

    st.markdown(
        f"""
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Yeni Alternatif Risk Politikası:</strong>
            {html.escape(str(alt_reason))}
            09:00 randevusunun No-Show olasılığı 09:30 alternatifine aktarılmaz;
            yeni alternatif için kendi model tahmini olmadığından riski
            <strong>bilinmiyor (<code>null</code>)</strong> olarak bırakılır.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### Strateji A — Kronolojik Sıralama")
    if chrono_proposals:
        render_readable_table(
            [
                "Sıra",
                "Saat Aralığı",
                "Tür",
                "Komşu Yükü",
                "İnsan Onayı",
                "Otomatik Onay",
            ],
            [
                [
                    str(idx),
                    format_time_window(p.get("window")),
                    str(p.get("kind", "-")),
                    "-" if p.get("pressure") is None else f"{p['pressure']:.4f}",
                    "Gerekli" if p.get("requires_human_approval") else "Hayır",
                    "Hayır" if p.get("automatically_approved") is False else "Evet",
                ]
                for idx, p in enumerate(chrono_proposals, start=1)
            ],
            numeric_cols={0, 3},
        )
        st.caption(f"Gerekçe: {chrono_proposals[0].get('reason', '-')}")

    st.markdown("#### Strateji B — Komşu Katılım Yüküne Dayalı")
    if risk_proposals:
        render_readable_table(
            [
                "Sıra",
                "Saat Aralığı",
                "Tür",
                "Komşu Yükü (kişi eşd.)",
                "İnsan Onayı",
                "Otomatik Onay",
            ],
            [
                [
                    str(idx),
                    format_time_window(p.get("window")),
                    str(p.get("kind", "-")),
                    "-" if p.get("pressure") is None else f"{p['pressure']:.4f}",
                    "Gerekli" if p.get("requires_human_approval") else "Hayır",
                    "Hayır" if p.get("automatically_approved") is False else "Evet",
                ]
                for idx, p in enumerate(risk_proposals, start=1)
            ],
            numeric_cols={0, 3},
        )
        st.caption(f"Gerekçe: {risk_proposals[0].get('reason', '-')}")

    # Komşu yükü karşılaştırma grafiği (ayrı satırlar, çakışmayan değer etiketleri)
    pressure_rows = [
        {
            "Saat Aralığı": format_time_window(p.get("window")),
            "Yük": float(p["pressure"]),
            "Etiket": f"{float(p['pressure']):.4f} kişi eşd.",
            "Seçim": "Önerilen (En Düşük Yük)" if i == 0 else "Diğer Uygun Slot",
        }
        for i, p in enumerate(risk_proposals)
        if p.get("pressure") is not None
    ]
    if pressure_rows:
        st.markdown("#### Uygun Alternatiflerin Komşu Katılım Yükü Karşılaştırması")
        p_df = pd.DataFrame(pressure_rows)
        max_p = max(r["Yük"] for r in pressure_rows) * 1.38
        bars = (
            alt.Chart(p_df)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=32)
            .encode(
                x=alt.X(
                    "Yük:Q",
                    title="Komşu Beklenen Katılım Yükü (kişi eşdeğeri)",
                    scale=alt.Scale(domain=[0, max_p]),
                ),
                y=alt.Y("Saat Aralığı:N", sort="x", title=None),
                color=alt.Color(
                    "Seçim:N",
                    scale=alt.Scale(
                        domain=["Önerilen (En Düşük Yük)", "Diğer Uygun Slot"],
                        range=[GREEN_BORDER, NAVY_ACCENT],
                    ),
                    legend=alt.Legend(orient="top", title="Alternatif Durumu"),
                ),
                tooltip=[
                    "Saat Aralığı",
                    alt.Tooltip("Yük:Q", format=".4f", title="Komşu Yükü (kişi eşd.)"),
                    "Seçim",
                ],
            )
        )
        labels = (
            alt.Chart(p_df)
            .mark_text(
                align="left",
                baseline="middle",
                dx=10,
                fontSize=14,
                fontWeight="bold",
                color=NAVY_DARK,
            )
            .encode(
                x="Yük:Q",
                y=alt.Y("Saat Aralığı:N", sort="x"),
                text="Etiket:N",
            )
        )
        st.altair_chart(
            style_altair_chart((bars + labels).properties(height=alt.Step(62))),
            use_container_width=True,
        )

    st.markdown("#### Çakışma Kontrolleri — Reddedilen Saatler")
    if conflicts:
        render_readable_table(
            [
                "Reddedilen Saat Aralığı",
                "Ret Kodları",
                "Açıklama (Hasta / Doktor Çakışma Kontrolü)",
            ],
            [
                [
                    format_time_window(item.get("window")),
                    ", ".join(item.get("rejection_codes", [])),
                    " · ".join(
                        format_rejection_code(c)
                        for c in item.get("rejection_codes", [])
                    ),
                ]
                for item in conflicts
            ],
        )
    else:
        st.caption("Reddedilen çakışma kaydı bildirilmedi.")

    if handoff:
        st.markdown("#### Öneri Gerekçesi ve Aktarım Özeti")
        st.markdown(
            f"<div class='mhrs-card-navy'>{html.escape(str(handoff))}</div>",
            unsafe_allow_html=True,
        )

    render_raw_json_expander("Ham JSON — Akıllı Çizelgeleme (E2E Yanıtı)", demo_res)


# ---------------------------------------------------------------------------
# BÖLÜM 6 — A/B/C SİMÜLASYONU
# ---------------------------------------------------------------------------
def render_tab_simulation(client: MhrsApiClient) -> None:
    st.header("6. A/B/C Strateji Karşılaştırması (Monte Carlo Simülasyonu)")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Senaryo Kaynağı:</strong> Bağımsız sentetik fixture
            (<code>independent-day-v1</code>, <code>source = senaryo</code>,
            <code>data_source = bagimsiz_fixture</code>). Bu sonuçlar klinik
            iyileşme veya gerçek hastane performansı ölçümü değildir.
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("simulation_form"):
        c1, c2, c3 = st.columns([2.2, 1.4, 2.0])
        repeats = c1.slider(
            "Tekrar Sayısı (Simüle Gün)",
            min_value=100,
            max_value=1000,
            value=int(st.session_state.get("sim_repeats", 1000)),
            step=50,
        )
        seed = c2.number_input(
            "Rastgelelik Tohumu (seed)",
            min_value=0,
            max_value=4294967295,
            value=int(st.session_state.get("sim_seed", 42)),
            step=1,
        )
        c3.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        run_sim = c3.form_submit_button(
            "Simülasyonu Çalıştır",
            type="primary",
            use_container_width=True,
        )

        with st.expander("Gelişmiş Senaryo Parametreleri (OpenAPI Varsayılanları)"):
            g1, g2, g3, g4 = st.columns(4)
            capacity = g1.selectbox(
                "Sanal Kapasite (capacity)", options=[1, 2], index=0
            )
            risk_offset = g2.slider("Risk Kaydırma (risk_offset)", -1.0, 1.0, 0.0, 0.05)
            common_shock = g3.slider("Ortak Şok (common_shock)", 0.0, 1.0, 0.0, 0.05)
            service_scale = g4.slider(
                "Hizmet Süresi Çarpanı (service_scale)", 0.5, 2.0, 1.0, 0.1
            )

    if run_sim:
        st.session_state["sim_repeats"] = int(repeats)
        st.session_state["sim_seed"] = int(seed)
        with st.spinner(
            f"Monte Carlo simülasyonu ({int(repeats)} tekrar) FastAPI üzerinde "
            "hesaplanıyor, lütfen bekleyin..."
        ):
            try:
                res = client.run_simulation_compare(
                    scenario_id="independent-day-v1",
                    seed=int(seed),
                    repeats=int(repeats),
                    risk_offset=float(risk_offset),
                    capacity=int(capacity),
                    common_shock=float(common_shock),
                    service_scale=float(service_scale),
                )
                st.session_state["sim_result"] = res
                st.session_state["sim_error"] = None
            except ApiClientError as exc:
                st.session_state["sim_result"] = None
                st.session_state["sim_error"] = exc

    sim_err: ApiClientError | None = st.session_state.get("sim_error")
    sim_res: ApiResult | None = st.session_state.get("sim_result")

    if sim_err is not None:
        render_api_error(sim_err, context="POST /api/v1/simulations/compare başarısız")
        return

    if sim_res is None:
        st.markdown(
            """
            <div class="mhrs-banner mhrs-banner-info">
                A, B ve C stratejilerini karşılaştırmak için
                <strong>Simülasyonu Çalıştır</strong> butonuna basın.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    sdata = sim_res.data
    rows = extract_simulation_rows(sdata.get("metrics", []))
    table_df = pd.DataFrame(rows)

    st.caption(
        f"Senaryo: `{sdata.get('scenario_id')}` · Seed: `{sdata.get('seed')}` · "
        f"Tekrar: `{sdata.get('repeats')}` · Kapasite: `{sdata.get('capacity')}` · "
        f"Veri Kaynağı: `{sdata.get('provenance', {}).get('data_source', '-')}` · "
        f"Risk Kaynağı: `{sdata.get('provenance', {}).get('source', '-')}`"
    )

    st.markdown("#### Strateji Metrikleri Karşılaştırma Tablosu (A / B / C)")
    render_readable_table(
        [
            "Metrik",
            "Birim",
            "A (Klasik)",
            "B (Risk-Duyarlı)",
            "C (Yedek Taslağı)",
        ],
        [
            [
                str(r["Metrik"]),
                str(r["Birim"]),
                f"{r['A']:.2f}" if r["A"] is not None else "-",
                f"{r['B']:.2f}" if r["B"] is not None else "-",
                f"{r['C']:.2f}" if r["C"] is not None else "-",
            ]
            for r in rows
        ],
        numeric_cols={2, 3, 4},
        unit_col=1,
    )
    st.caption(
        "Not: `demo_maliyet` doğrulanmamış soyut demo maliyet puanıdır; TL veya para "
        "birimi değildir."
    )

    # Karşılaştırmalı Grafikler (2x2 düzenli ızgara, yüksek kontrastlı eksenler)
    strategy_colors = alt.Scale(
        domain=["A", "B", "C"],
        range=[NAVY_ACCENT, GREEN_BORDER, AMBER_BORDER],
    )

    def _grouped_bar(
        metric_codes: list[str],
        title: str,
        y_title: str,
    ) -> alt.Chart | alt.LayerChart:
        subset = table_df[table_df["metrik_kodu"].isin(metric_codes)].melt(
            id_vars=["Metrik", "Birim"],
            value_vars=["A", "B", "C"],
            var_name="Strateji",
            value_name="Değer",
        )
        subset["Etiket"] = subset["Değer"].map(
            lambda v: f"{v:.1f}" if pd.notna(v) else ""
        )
        max_val = float(subset["Değer"].max() or 1.0) * 1.18
        bars = (
            alt.Chart(subset, title=title)
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X(
                    "Metrik:N",
                    title=None,
                    axis=alt.Axis(labelAngle=0, labelLimit=220, labelOverlap=False),
                ),
                xOffset="Strateji:N",
                y=alt.Y(
                    "Değer:Q",
                    title=y_title,
                    scale=alt.Scale(domain=[0, max_val]),
                ),
                color=alt.Color(
                    "Strateji:N",
                    scale=strategy_colors,
                    legend=alt.Legend(orient="top", title="Strateji"),
                ),
                tooltip=[
                    "Metrik",
                    "Strateji",
                    alt.Tooltip("Değer:Q", format=".2f"),
                    "Birim",
                ],
            )
        )
        text = (
            alt.Chart(subset)
            .mark_text(
                dy=-6,
                fontSize=12.5,
                fontWeight="bold",
                color=NAVY_DARK,
            )
            .encode(
                x=alt.X("Metrik:N"),
                xOffset="Strateji:N",
                y="Değer:Q",
                text="Etiket:N",
            )
        )
        return style_altair_chart((bars + text).properties(height=275))

    ch1, ch2 = st.columns(2)
    with ch1:
        st.altair_chart(
            _grouped_bar(
                ["kapasite_kullanim_orani"],
                "Kapasite Kullanımı (%)",
                "Oran (%)",
            ),
            use_container_width=True,
        )
    with ch2:
        st.altair_chart(
            _grouped_bar(
                ["demo_maliyet"],
                "Soyut Demo Maliyeti (puan — TL değildir)",
                "Demo Maliyet Puanı (puan)",
            ),
            use_container_width=True,
        )

    st.altair_chart(
        _grouped_bar(
            ["bos_doktor_dk", "ortalama_bekleme_dk", "fazla_mesai_dk"],
            "Süre Metrikleri Karşılaştırması (dk)",
            "Dakika (dk)",
        ),
        use_container_width=True,
    )

    st.altair_chart(
        _grouped_bar(
            ["cakisma_sayisi", "atanamayan_talep", "yedek_oneri_sayisi"],
            "Olay ve Atama Sayıları Karşılaştırması (adet)",
            "Adet",
        ),
        use_container_width=True,
    )

    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-warn">
            <strong>Temel Senaryo Değerlendirme Notları:</strong>
            <ul style="margin: 0.4rem 0 0 1.25rem; padding: 0;">
                <li>
                    B stratejisinin A'ya üstünlüğü mevcut temel senaryoda
                    gösterilememiştir.
                </li>
                <li>
                    C kapasite kullanımını artırmış, ancak hasta bekleme
                    süresini ve soyut demo maliyetini de artırmıştır.
                </li>
                <li>
                    Bu sonuçlar klinik iyileşme veya gerçek hastane
                    performansı olarak sunulamaz.
                </li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    planning = sdata.get("planning", [])
    if planning:
        with st.expander("Strateji Planlama Özeti (Normal ve Yedek Taslaklar)"):
            plan_rows: list[list[str]] = []
            for p in planning:
                proposals = p.get("proposals", [])
                normal_count = sum(
                    1 for item in proposals if item.get("kind") == "NORMAL"
                )
                standby_count = sum(
                    1 for item in proposals if item.get("kind") == "YEDEK_SIMULASYON"
                )
                plan_rows.append(
                    [
                        str(p.get("strategy", "-")),
                        str(normal_count),
                        str(standby_count),
                        str(p.get("unassigned_count", 0)),
                        "Evet" if sdata.get("requires_human_approval") else "Hayır",
                        "Hayır"
                        if sdata.get("automatically_approved") is False
                        else "Evet",
                    ]
                )
            render_readable_table(
                [
                    "Strateji",
                    "Normal Öneri (adet)",
                    "Yedek Taslağı (adet)",
                    "Atanamayan Aday (adet)",
                    "İnsan Onayı Gerekli",
                    "Otomatik Onay",
                ],
                plan_rows,
                numeric_cols={1, 2, 3},
            )

    differences = sdata.get("differences", [])
    if differences:
        with st.expander("Eşlenik Monte Carlo Farkları (B-A, C-A, C-B)"):
            st.dataframe(
                pd.DataFrame(differences),
                hide_index=True,
                use_container_width=True,
            )

    render_raw_json_expander("Ham JSON — A/B/C Simülasyonu", sim_res)


# ---------------------------------------------------------------------------
# BÖLÜM 7 — BONUS 2: MODEL PERFORMANSI (ACCURACY / F1 GRAFİĞİ)
# ---------------------------------------------------------------------------
def render_tab_model_performance(client: MhrsApiClient) -> None:
    col_t, col_b = st.columns([4.0, 2.0])
    with col_t:
        st.header("7. Model Performansı (Kilitli Test Değerlendirmesi)")
    with col_b:
        if st.button(
            "Performans Raporunu Getir",
            key="btn_refresh_perf",
            type="primary",
            use_container_width=True,
        ):
            with st.spinner("Kilitli değerlendirme sonuçları API'den alınıyor..."):
                fetch_demo_performance(client)

    perf_err: ApiClientError | None = st.session_state.get("perf_error")
    perf_res: ApiResult | None = st.session_state.get("perf_result")

    if perf_err is not None:
        render_api_error(
            perf_err, context="GET /api/v1/demo/model-performance başarısız"
        )
        return

    if perf_res is None:
        st.markdown(
            """
            <div class="mhrs-banner mhrs-banner-info">
                Kilitli değerlendirme raporlarındaki Accuracy (%77.15), F1-Score
                (%40.76) ve Confusion Matrix sonuçlarını görüntülemek için
                <strong>Performans Raporunu Getir</strong> butonuna basın.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    p = perf_res.data
    report_ver = str(p.get("report_model_version", "-"))
    active_ver = p.get("active_model_version")
    versions_match = bool(p.get("model_versions_match"))

    if versions_match:
        st.markdown(
            f"""
            <div class="mhrs-banner mhrs-banner-success">
                <strong>Model Sürümü Eşleşiyor:</strong> Kilitli değerlendirme raporu
                ve çalışan API modeli aynı sürümdedir
                (<code>{html.escape(report_ver)}</code>).
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"""
            <div class="mhrs-banner mhrs-banner-warn">
                <strong>Tarihsel / Kilitli Değerlendirme Uyarısı:</strong>
                Rapor model sürümü (<code>{html.escape(report_ver)}</code>) ile
                şu an çalışan API model sürümü
                (<code>{html.escape(str(active_ver or "-"))}</code>) farklıdır.
                Bu metrikler yeniden eğitim yapılmadan kilitli rapordan okunmuştur;
                farklı sürümler aynı artifact olarak sunulmaz.
            </div>
            """,
            unsafe_allow_html=True,
        )

    acc_pct = float(p.get("accuracy", 0.0)) * 100.0
    f1_pct = float(p.get("f1", 0.0)) * 100.0
    prec_pct = float(p.get("precision", 0.0)) * 100.0
    rec_pct = float(p.get("recall", 0.0)) * 100.0
    roc_auc = float(p.get("roc_auc", 0.0))
    pr_auc = float(p.get("pr_auc_ap", 0.0))
    brier = float(p.get("brier_score", 0.0))
    test_n = int(p.get("test_count", 0))
    eval_thr = float(p.get("evaluation_threshold", 0.19))

    # Ana metrikler: büyük vurgu kartları + KPI'lar
    hero1, hero2 = st.columns(2)
    with hero1:
        st.markdown(
            f"""
            <div class="hero-kpi">
                <div class="hero-kpi-label">
                    Accuracy (Genel Doğruluk — Eşik: {eval_thr:.2f})
                </div>
                <div class="hero-kpi-val">%{acc_pct:.2f}</div>
                <div class="hero-kpi-desc">
                    814 test randevusunun doğru sınıflandırılma oranı
                    ((TN + TP) / Toplam).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hero2:
        st.markdown(
            f"""
            <div class="hero-kpi" style="border-top-color:{GREEN_BORDER};">
                <div class="hero-kpi-label">
                    F1-Score (Denge Ölçüsü — Eşik: {eval_thr:.2f})
                </div>
                <div class="hero-kpi-val" style="color:{GREEN_TEXT};">
                    %{f1_pct:.2f}
                </div>
                <div class="hero-kpi-desc">
                    Gelmeme sınıfı için Precision (%36.57) ve Recall (%46.04)
                    değerlerinin harmonik ortalaması.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    k1 = st.columns(4)
    k1[0].metric("Accuracy", f"%{acc_pct:.2f}")
    k1[1].metric("F1-Score", f"%{f1_pct:.2f}")
    k1[2].metric("Precision", f"%{prec_pct:.2f}")
    k1[3].metric("Recall", f"%{rec_pct:.2f}")

    st.markdown(
        f"""
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Önemli Eşik Ayrımı:</strong><br>
            • <strong>Accuracy, Precision, Recall, F1 ve Confusion Matrix</strong>
            değerleri <code>{eval_thr:.2f}</code> sınıflandırma eşiğinde
            hesaplanmıştır.<br>
            • <strong>ROC-AUC ({roc_auc:.4f}), Average Precision ({pr_auc:.4f})
            ve Brier Score ({brier:.4f})</strong> ham olasılık skorları üzerinden
            hesaplanır; <code>{eval_thr:.2f}</code> eşiğine bağlı değildir.
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Diğer Test Metrikleri (Eşikten Bağımsız Olasılık Ölçüleri)"):
        k2 = st.columns(4)
        k2[0].metric("ROC-AUC", f"{roc_auc:.4f}")
        k2[1].metric("Average Precision (AP)", f"{pr_auc:.4f}")
        k2[2].metric("Brier Score", f"{brier:.4f}")
        k2[3].metric("Test Kayıt Sayısı", f"{test_n} adet")
        render_readable_table(
            ["Metrik", "Değer", "Kısa Anlam"],
            [
                [
                    "ROC-AUC",
                    f"{roc_auc:.4f}",
                    "Gelmeme ve gelme sınıflarını ayırt etme gücü (eşikten bağımsız).",
                ],
                [
                    "Average Precision (AP)",
                    f"{pr_auc:.4f}",
                    "Dengesiz sınıfta yakalama/kesinlik alanı (eşikten bağımsız).",
                ],
                [
                    "Brier Score",
                    f"{brier:.4f}",
                    "Tahmin olasılıklarının ortalama karesel hatası (düşük daha iyi).",
                ],
                [
                    "Precision / Recall",
                    f"%{prec_pct:.2f} / %{rec_pct:.2f}",
                    "0.19 eşiğinde uyarı isabet oranı ve yakalanan gelmeme oranı.",
                ],
            ],
        )

    # Ana Grafik: Accuracy vs F1-Score (0-100 eksenli, net yüzde etiketli)
    perf_df = pd.DataFrame(
        [
            {
                "Metrik": "Accuracy",
                "Yüzde": acc_pct,
                "Etiket": f"%{acc_pct:.2f}",
                "Grup": "Accuracy",
            },
            {
                "Metrik": "F1-Score",
                "Yüzde": f1_pct,
                "Etiket": f"%{f1_pct:.2f}",
                "Grup": "F1-Score",
            },
        ]
    )
    chart_title = (
        f"Nihai Test Performansı — Accuracy ve F1-Score (Eşik: {eval_thr:.2f})"
    )
    bars = (
        alt.Chart(perf_df, title=chart_title)
        .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5, size=86)
        .encode(
            x=alt.X(
                "Metrik:N",
                title=None,
                axis=alt.Axis(labelAngle=0, labelFontSize=15),
            ),
            y=alt.Y(
                "Yüzde:Q",
                title="Performans (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            color=alt.Color(
                "Grup:N",
                scale=alt.Scale(
                    domain=["Accuracy", "F1-Score"],
                    range=[NAVY_PRIMARY, GREEN_BORDER],
                ),
                legend=None,
            ),
            tooltip=["Metrik", alt.Tooltip("Yüzde:Q", format=".2f", title="Değer (%)")],
        )
    )
    bar_labels = (
        alt.Chart(perf_df)
        .mark_text(
            dy=-10,
            fontSize=16,
            fontWeight="bold",
            color=NAVY_DARK,
        )
        .encode(x="Metrik:N", y="Yüzde:Q", text="Etiket:N")
    )

    aux_df = pd.DataFrame(
        [
            {"Metrik": "Precision", "Yüzde": prec_pct, "Etiket": f"%{prec_pct:.2f}"},
            {"Metrik": "Recall", "Yüzde": rec_pct, "Etiket": f"%{rec_pct:.2f}"},
            {
                "Metrik": "ROC-AUC (x100)",
                "Yüzde": roc_auc * 100.0,
                "Etiket": f"{roc_auc:.4f}",
            },
            {
                "Metrik": "PR-AUC (x100)",
                "Yüzde": pr_auc * 100.0,
                "Etiket": f"{pr_auc:.4f}",
            },
        ]
    )
    aux_bars = (
        alt.Chart(aux_df, title="Yardımcı Test Metrikleri")
        .mark_bar(
            cornerRadiusTopLeft=4,
            cornerRadiusTopRight=4,
            size=56,
            color=NAVY_ACCENT,
        )
        .encode(
            x=alt.X(
                "Metrik:N",
                title=None,
                axis=alt.Axis(labelAngle=0, labelOverlap=False),
            ),
            y=alt.Y(
                "Yüzde:Q",
                title="Ölçek (0–100)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            tooltip=["Metrik", "Etiket"],
        )
    )
    aux_labels = (
        alt.Chart(aux_df)
        .mark_text(dy=-8, fontSize=13.5, fontWeight="bold", color=NAVY_DARK)
        .encode(x="Metrik:N", y="Yüzde:Q", text="Etiket:N")
    )

    g1, g2 = st.columns(2)
    with g1:
        st.altair_chart(
            style_altair_chart((bars + bar_labels).properties(height=300)),
            use_container_width=True,
        )
    with g2:
        st.altair_chart(
            style_altair_chart((aux_bars + aux_labels).properties(height=300)),
            use_container_width=True,
        )

    st.markdown(
        f"""
        <div class="mhrs-banner mhrs-banner-info">
            {html.escape(str(p.get("threshold_disclaimer", "")))}
        </div>
        """,
        unsafe_allow_html=True,
    )

    cm = p.get("confusion_matrix", [[0, 0], [0, 0]])
    tn, fp = int(cm[0][0]), int(cm[0][1])
    fn, tp = int(cm[1][0]), int(cm[1][1])

    c_cm, c_meta = st.columns(2)
    with c_cm:
        st.markdown("#### Confusion Matrix (Test Kümesi, n=814)")
        render_readable_table(
            ["Gerçek Sınıf", "Tahmin: GELDİ (0)", "Tahmin: GELMEDİ (1)"],
            [
                ["Gerçek: GELDİ (0)", f"TN = {tn}", f"FP = {fp}"],
                ["Gerçek: GELMEDİ (1)", f"FN = {fn}", f"TP = {tp}"],
            ],
            numeric_cols={1, 2},
        )
        st.caption(
            f"Accuracy doğrulaması: (TN + TP) / Toplam = "
            f"({tn} + {tp}) / {test_n} = %{acc_pct:.2f}"
        )
    with c_meta:
        st.markdown("#### Değerlendirme Kaynağı ve Sürüm Bilgisi")
        render_readable_table(
            ["Alan", "Değer"],
            [
                ["Model Adı", str(p.get("model_name", "-"))],
                ["Rapor Model Sürümü", report_ver],
                ["Çalışan API Model Sürümü", str(active_ver or "-")],
                ["Değerlendirme Eşiği", f"{eval_thr:.2f} (yalnız değerlendirme)"],
                ["Birincil Kaynak", str(p.get("evaluation_source", "-"))],
                ["İkincil Kaynak", str(p.get("secondary_source", "-"))],
            ],
        )

    render_raw_json_expander("Ham JSON — /api/v1/demo/model-performance", perf_res)


# ---------------------------------------------------------------------------
# 5 EKİP ÜYESİ SUNUM REHBERİ VE YENİ BÖLÜM SARICILARI
# ---------------------------------------------------------------------------
def _badge_class(badge_text: str) -> str:
    if "Tarihsel" in badge_text:
        return "data-badge-historical"
    if "Canlı" in badge_text:
        return "data-badge-live"
    if "Simülasyon" in badge_text:
        return "data-badge-sim"
    return "data-badge-synthetic"


def render_presenter_guide(
    section: PresenterSection,
    *,
    presentation_mode: bool = False,
) -> None:
    """Her bölümün başında sunucu, amaç, işlem ve beklenen sonuç rehberi."""
    badge_cls = _badge_class(section.data_badge)
    st.markdown(
        f"""
        <div class="presenter-box">
            <div class="presenter-head">
                <span class="presenter-name">
                    Sunan: {html.escape(section.presenter)} ·
                    {html.escape(section.full_title)}
                </span>
                <span class="data-badge {badge_cls}">
                    {html.escape(section.data_badge)}
                </span>
            </div>
            <div class="presenter-grid">
                <div><strong>Amaç:</strong> {html.escape(section.purpose)}</div>
                <div><strong>İşlem:</strong> {html.escape(section.user_action)}</div>
                <div>
                    <strong>Sonuç:</strong> {html.escape(section.expected_result)}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if presentation_mode:
        st.markdown(
            f"""
            <div class="mhrs-banner mhrs-banner-success">
                <strong>Konuşmacı Notu ({html.escape(section.presenter)}):</strong>
                {html.escape(section.speaker_cue)}
            </div>
            """,
            unsafe_allow_html=True,
        )


def _fmt_int_tr(value: int) -> str:
    return f"{value:,}".replace(",", ".")


# BÖLÜM 1 — VERİ SETİ VE MODEL EĞİTİMİ (ATAKAN MERGEN)
def render_section_atakan(
    client: MhrsApiClient,
    *,
    presentation_mode: bool = False,
) -> None:
    render_presenter_guide(
        PRESENTATION_SECTIONS[0], presentation_mode=presentation_mode
    )
    st.header("Bölüm 1 — Veri Seti ve Model Eğitimi (Atakan)")

    try:
        summary = load_training_summary()
    except Exception as exc:
        st.error(f"Kilitli veri/eğitim raporları okunamadı: {exc}")
        return

    k = st.columns(3)
    k[0].metric("Sentetik Hasta", f"{_fmt_int_tr(summary.synthetic_patients)} hasta")
    k[1].metric("Toplam Randevu", f"{_fmt_int_tr(summary.total_appointments)} adet")
    k[2].metric(
        "Modelleme İçin Kullanılabilir",
        f"{_fmt_int_tr(summary.usable_records)} kayıt",
    )

    st.caption(
        f"Kaynaklar: {', '.join(summary.sources)} · Şema v1.2 "
        f"(user_version={summary.schema_version}) · Veri anı: "
        f"{summary.data_snapshot_time} · Bu ekranda yeniden eğitim yapılmaz."
    )

    col_dist, col_model = st.columns(2)

    with col_dist:
        st.markdown("#### Randevu Durumu Dağılımı (Toplam: 5.696)")
        total = summary.total_appointments
        dist_rows = [
            {
                "Durum": label,
                "Adet": count,
                "Oran": (count / total * 100.0) if total else 0.0,
                "Etiket": f"{_fmt_int_tr(count)} (%{(count / total * 100.0):.1f})",
            }
            for label, count in summary.status_distribution.items()
        ]
        dist_df = pd.DataFrame(dist_rows)
        max_c = max(r["Adet"] for r in dist_rows) * 1.24
        bars = (
            alt.Chart(dist_df, title="Randevu Durumu Dağılımı (Adet ve %)")
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=56)
            .encode(
                x=alt.X(
                    "Durum:N",
                    sort=["GELDI", "IPTAL", "GELMEDI", "BEKLIYOR"],
                    title=None,
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y(
                    "Adet:Q",
                    title="Randevu Sayısı (adet)",
                    scale=alt.Scale(domain=[0, max_c]),
                ),
                color=alt.Color(
                    "Durum:N",
                    scale=alt.Scale(
                        domain=["GELDI", "IPTAL", "GELMEDI", "BEKLIYOR"],
                        range=[GREEN_BORDER, "#64748B", RED_BORDER, AMBER_BORDER],
                    ),
                    legend=None,
                ),
                tooltip=[
                    "Durum",
                    "Adet",
                    alt.Tooltip("Oran:Q", format=".2f", title="Oran (%)"),
                ],
            )
        )
        labels = (
            alt.Chart(dist_df)
            .mark_text(dy=-8, fontSize=13, fontWeight="bold", color=NAVY_DARK)
            .encode(
                x=alt.X("Durum:N", sort=["GELDI", "IPTAL", "GELMEDI", "BEKLIYOR"]),
                y="Adet:Q",
                text="Etiket:N",
            )
        )
        st.altair_chart(
            style_altair_chart((bars + labels).properties(height=280)),
            use_container_width=True,
        )

    with col_model:
        st.markdown("#### Model Karşılaştırması (İç Doğrulama PR-AUC / AP)")
        cmp_df = pd.DataFrame(
            [
                {
                    "Model": "LogisticRegression (Seçilen)",
                    "AP": summary.logreg_val_ap,
                    "Etiket": f"{summary.logreg_val_ap:.6f}",
                    "Durum": "Seçilen Model",
                },
                {
                    "Model": "RandomForestClassifier",
                    "AP": summary.rf_val_ap,
                    "Etiket": f"{summary.rf_val_ap:.6f}",
                    "Durum": "Aday Model",
                },
            ]
        )
        m_bars = (
            alt.Chart(cmp_df, title="İç Doğrulama Average Precision (AP)")
            .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5, size=76)
            .encode(
                x=alt.X("Model:N", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y(
                    "AP:Q",
                    title="Average Precision (AP)",
                    scale=alt.Scale(domain=[0, 0.42]),
                ),
                color=alt.Color(
                    "Durum:N",
                    scale=alt.Scale(
                        domain=["Seçilen Model", "Aday Model"],
                        range=[NAVY_PRIMARY, "#94A3B8"],
                    ),
                    legend=alt.Legend(orient="top", title=None),
                ),
                tooltip=["Model", alt.Tooltip("AP:Q", format=".6f")],
            )
        )
        m_labels = (
            alt.Chart(cmp_df)
            .mark_text(dy=-9, fontSize=14, fontWeight="bold", color=NAVY_DARK)
            .encode(x="Model:N", y="AP:Q", text="Etiket:N")
        )
        st.altair_chart(
            style_altair_chart((m_bars + m_labels).properties(height=280)),
            use_container_width=True,
        )

    st.markdown(
        f"""
        <div class="mhrs-banner mhrs-banner-success">
            <strong>Seçilen Model: {html.escape(summary.selected_model)}</strong> —
            Seçim kuralı: {html.escape(summary.selection_rule)}.
            LogisticRegression AP (<strong>{summary.logreg_val_ap:.6f}</strong>) &gt;
            RandomForest AP (<strong>{summary.rf_val_ap:.6f}</strong>).
            Modelde <strong>{summary.feature_count} özellik</strong> kullanılmıştır.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### Zaman Bazlı Veri Ayrımı (Toplam: 4.066 Kullanılabilir Kayıt)")
    sk = st.columns(3)
    sk[0].metric("Eğitim Kümesi", f"{_fmt_int_tr(summary.outer_train)} kayıt")
    sk[1].metric("Test Kümesi", f"{_fmt_int_tr(summary.outer_test)} kayıt")
    sk[2].metric("24 Saat Boşluk (Gap)", f"{_fmt_int_tr(summary.outer_gap)} kayıt")

    c_exp1, c_exp2 = st.columns(2)
    with c_exp1:
        with st.expander("İç Doğrulama Ayrımı Detayı (2.553 / 647 / 31)"):
            render_readable_table(
                ["Bölüm", "Kayıt Sayısı"],
                [
                    ["İç Eğitim", _fmt_int_tr(summary.inner_train)],
                    ["İç Doğrulama", _fmt_int_tr(summary.inner_val)],
                    ["İç Gap (24 saat boşluk)", _fmt_int_tr(summary.inner_gap)],
                    [
                        "Toplam (Dış Eğitim)",
                        _fmt_int_tr(
                            summary.inner_train + summary.inner_val + summary.inner_gap
                        ),
                    ],
                ],
                numeric_cols={1},
            )
    with c_exp2:
        with st.expander(f"Kullanılan {summary.feature_count} Model Özelliği"):
            render_readable_table(
                ["Sıra", "Özellik Adı"],
                [
                    [str(idx), name]
                    for idx, name in enumerate(summary.features, start=1)
                ],
                numeric_cols={0},
            )

    with st.expander("Ek Görünüm — Sentetik SQLite Doktor Takvimi (Dr. #15)"):
        render_tab_schedule(client)


# BÖLÜM 2 — HASTA RİSK TAHMİNİ (ZEYNEP BERRA ÜRÜN)
def render_section_zeynep(
    client: MhrsApiClient,
    *,
    presentation_mode: bool = False,
) -> None:
    render_presenter_guide(
        PRESENTATION_SECTIONS[1], presentation_mode=presentation_mode
    )
    render_tab_model_demo(client)
    with st.expander("Ek Görünüm — Kaynak SQLite Bilinmeyen Risk Örneği (#5512)"):
        render_tab_unknown_risk(client)


# BÖLÜM 3 — STREAMLIT / FASTAPI ENTEGRASYONU (DURU RENÇBER)
def render_section_duru(
    client: MhrsApiClient,
    *,
    presentation_mode: bool = False,
) -> None:
    render_presenter_guide(
        PRESENTATION_SECTIONS[2], presentation_mode=presentation_mode
    )
    render_tab_overview(client)

    st.divider()
    st.markdown("### Canlı HTTP İstek / Yanıt İletişim Kanıtı")
    st.caption(
        "Aşağıdaki butonla Streamlit üzerinden api_client.py aracılığıyla "
        "FastAPI'ye gerçek HTTP GET isteği gönderilir; süre (ms) ve HTTP "
        "durum kodu yalnızca gerçek ölçümden gösterilir."
    )

    c_case, c_send = st.columns([3.5, 2.5])
    demo_case_options = [
        "case-9001-dusuk",
        "case-9002-cok-dusuk",
        "case-9010-orta",
        "case-9021-yuksek-bonus",
        "case-9030-bilinmiyor",
    ]
    with c_case:
        probe_case = st.selectbox(
            "Test Edilecek Demo Vakası (GET /api/v1/demo/cases/{case_id})",
            options=demo_case_options,
            index=3,
            key="duru_probe_case",
        )
    with c_send:
        st.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        send_clicked = st.button(
            "Canlı HTTP İsteği Gönder",
            key="btn_duru_send_http",
            type="primary",
            use_container_width=True,
        )

    if send_clicked:
        with st.spinner("FastAPI servisine gerçek HTTP isteği gönderiliyor..."):
            fetch_demo_case_detail(client, probe_case, state_prefix="duru_probe")

    probe_err: ApiClientError | None = st.session_state.get("duru_probe_error")
    probe_res: ApiResult | None = st.session_state.get("duru_probe_result")

    active_cls = "flow-node flow-node-active" if probe_res is not None else "flow-node"
    st.markdown(
        f"""
        <div class="flow-strip">
            <span class="{active_cls}">Streamlit UI</span>
            <span class="flow-arrow">→</span>
            <span class="{active_cls}">ui/api_client.py</span>
            <span class="flow-arrow">→</span>
            <span class="{active_cls}">HTTP GET</span>
            <span class="flow-arrow">→</span>
            <span class="{active_cls}">FastAPI ({html.escape(client.base_url)})</span>
            <span class="flow-arrow">→</span>
            <span class="{active_cls}">Model / Prediction</span>
            <span class="flow-arrow">→</span>
            <span class="{active_cls}">HTTP JSON Yanıtı</span>
            <span class="flow-arrow">→</span>
            <span class="{active_cls}">Streamlit</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if probe_err is not None:
        render_api_error(probe_err, context="Canlı HTTP isteği başarısız")
    elif probe_res is not None:
        pred = probe_res.data.get("prediction", {})
        pk = st.columns(4)
        pk[0].metric("HTTP Durum Kodu", f"HTTP {probe_res.status_code}")
        pk[1].metric(
            "Ölçülen Yanıt Süresi",
            f"{probe_res.elapsed_ms:.1f} ms"
            if probe_res.elapsed_ms is not None
            else "Ölçülmedi",
        )
        pk[2].metric(
            "Dönen Olasılık",
            format_probability_pct(pred.get("probability")),
        )
        pk[3].metric("API Risk Etiketi", format_risk_label(pred.get("risk_level")))

        req_col, resp_col = st.columns(2)
        with req_col:
            st.markdown("#### Gönderilen HTTP İsteği")
            st.json(
                {
                    "method": "GET",
                    "url": probe_res.url,
                    "headers": {"Accept": "application/json"},
                }
            )
        with resp_col:
            st.markdown("#### FastAPI Yanıt Özeti (JSON)")
            st.json(
                {
                    "http_status": probe_res.status_code,
                    "elapsed_ms": probe_res.elapsed_ms,
                    "case_id": probe_res.data.get("case_id"),
                    "patient_id": probe_res.data.get("patient_id"),
                    "prediction": {
                        "appointment_id": pred.get("appointment_id"),
                        "status": pred.get("status"),
                        "probability": pred.get("probability"),
                        "risk_level": pred.get("risk_level"),
                        "model_version": pred.get("model_version"),
                    },
                }
            )

    with st.expander("Kullanılan Demo FastAPI Endpoint Kataloğu"):
        render_readable_table(
            ["Yöntem", "Uç Nokta", "İşlev"],
            [[m, p, d] for m, p, d in DEMO_API_ENDPOINTS],
        )


# BÖLÜM 4 — DENEYSEL YEDEK KONTENJAN (EBRAR YAPICI)
def render_section_ebrar(
    client: MhrsApiClient,
    *,
    presentation_mode: bool = False,
) -> None:
    render_presenter_guide(
        PRESENTATION_SECTIONS[3], presentation_mode=presentation_mode
    )
    render_tab_scheduling(client)
    with st.expander("Ek Görünüm — A/B/C Monte Carlo Strateji Simülasyonu"):
        render_tab_simulation(client)


# BÖLÜM 5 — MODEL PERFORMANSI (BEDİRHAN ÇETİN)
def render_section_bedirhan(
    client: MhrsApiClient,
    *,
    presentation_mode: bool = False,
) -> None:
    render_presenter_guide(
        PRESENTATION_SECTIONS[4], presentation_mode=presentation_mode
    )
    render_tab_model_performance(client)


# ---------------------------------------------------------------------------
# ANA AKIŞ
# ---------------------------------------------------------------------------
def main() -> None:
    inject_styles()

    # İlk açılışta sidebar'dan önce /health ve /api/v1/model/info durumunu al.
    initial_url = resolve_api_base_url(st.session_state.get("api_base_url"))
    if (
        "health_result" not in st.session_state
        and "health_error" not in st.session_state
    ):
        with st.spinner("FastAPI bağlantısı kontrol ediliyor..."):
            fetch_health_and_model(MhrsApiClient(base_url=initial_url))

    client, triyaj_client = render_sidebar()
    render_header(client.base_url)

    presentation_mode = bool(st.session_state.get("presentation_mode", False))
    renderers = [
        render_section_atakan,
        render_section_zeynep,
        render_section_duru,
        render_section_ebrar,
        render_section_bedirhan,
    ]

    if presentation_mode:
        if "presentation_step" not in st.session_state:
            st.session_state["presentation_step"] = 0

        def _go_prev() -> None:
            cur = int(st.session_state.get("presentation_step", 0))
            st.session_state["presentation_step"] = max(0, cur - 1)

        def _go_next() -> None:
            cur = int(st.session_state.get("presentation_step", 0))
            st.session_state["presentation_step"] = min(
                len(PRESENTATION_SECTIONS) - 1, cur + 1
            )

        step = max(
            0,
            min(
                int(st.session_state["presentation_step"]),
                len(PRESENTATION_SECTIONS) - 1,
            ),
        )

        nav1, nav2, nav3 = st.columns([1.4, 3.2, 1.4])
        with nav1:
            st.button(
                "← Önceki Bölüm",
                key="btn_pres_prev",
                type="secondary",
                disabled=step == 0,
                on_click=_go_prev,
                use_container_width=True,
            )
        with nav2:
            st.selectbox(
                "Sunum Bölümü",
                options=list(range(len(PRESENTATION_SECTIONS))),
                format_func=lambda i: (
                    f"{i + 1}/5 · {PRESENTATION_SECTIONS[i].tab_label}"
                ),
                key="presentation_step",
                label_visibility="collapsed",
            )
        with nav3:
            st.button(
                "Sonraki Bölüm →",
                key="btn_pres_next",
                type="primary",
                disabled=step == len(PRESENTATION_SECTIONS) - 1,
                on_click=_go_next,
                use_container_width=True,
            )

        current_step = int(st.session_state["presentation_step"])
        renderers[current_step](client, presentation_mode=True)
        return

    main_tabs = st.tabs(
        [
            "Randevu Planlama (Uçtan Uca)",
            "Teknik Sunum / Geliştirici Paneli",
        ]
    )
    with main_tabs[0]:
        render_unified_e2e_tab(client, triyaj_client)
    with main_tabs[1]:
        st.caption(
            "Beş ekip üyesinin veri hazırlama, model tahmini, API entegrasyonu, "
            "%70 yedek simülasyonu ve model değerlendirme sunum bölümleri."
        )
        tech_tabs = st.tabs([sec.tab_label for sec in PRESENTATION_SECTIONS])
        for tab, renderer in zip(tech_tabs, renderers, strict=True):
            with tab:
                renderer(client, presentation_mode=False)


if __name__ == "__main__":
    main()
