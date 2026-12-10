"""Birleşik Uçtan Uca Hasta Akışı — Modül 2 (AI Triyaj) + Modül 3 (Çizelgeleme).

- Modül 2 `guven_skoru` (şikâyet sınıflandırma güveni) ile Modül 3 No-Show
  `probability` (randevuya gelmeme olasılığı) kesinlikle ayrı tutulur.
- ACIL tespitinde Modül 3 randevu planlaması tamamen durdurulur.
- `decision_time` asla sabit yazılmaz; Modül 3 `/health` yanıtındaki
  `data_snapshot_time` değerinden (+03:00 ofsetiyle) alınır.
- Hiçbir aşamada gerçek randevu kaydı oluşturulmaz veya otomatik onay verilmez.
"""

from __future__ import annotations

import html
from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from ui.api_client import ApiClientError, ApiResult, MhrsApiClient
from ui.formatters import (
    SLOT_STATUS_DISPLAY,
    format_datetime_tr,
    format_time_window,
    parse_iso_datetime,
)
from ui.triyaj_client import (
    MhrsTriyajClient,
    TriyajApiResult,
    TriyajClientError,
)


def _render_triyaj_error(error: TriyajClientError, *, context: str = "") -> None:
    prefix = f"**{context}** — " if context else ""
    if error.is_connection_error:
        st.error(
            f"{prefix}{error.message}\n\n"
            "Modül 2 servisini Docker Compose ile başlatmak için: "
            "`.\\scripts\\docker_up.ps1`"
        )
        return
    status_part = (
        f"HTTP {error.status_code}" if error.status_code is not None else "Hata"
    )
    st.error(f"{prefix}**{status_part}** — {error.message}")


def _render_module3_error(error: ApiClientError, *, context: str = "") -> None:
    prefix = f"**{context}** — " if context else ""
    if error.is_connection_error:
        st.error(f"{prefix}{error.message}")
        return
    status_part = (
        f"HTTP {error.status_code}" if error.status_code is not None else "Hata"
    )
    code_part = f" · `{error.error_code}`" if error.error_code else ""
    st.error(f"{prefix}**{status_part}{code_part}** — {error.message}")


def _default_schedule_date_from_health() -> date:
    health_res: ApiResult | None = st.session_state.get("health_result")
    if health_res is not None:
        snap = parse_iso_datetime(health_res.data.get("data_snapshot_time"))
        if snap is not None:
            return (snap + timedelta(days=3)).date()
    return date(2026, 11, 9)


def _snapshot_decision_time(client: MhrsApiClient) -> str | None:
    health_res: ApiResult | None = st.session_state.get("health_result")
    if health_res is None:
        try:
            health_res = client.get_health()
            st.session_state["health_result"] = health_res
            st.session_state["health_error"] = None
        except ApiClientError:
            return None
    snap = health_res.data.get("data_snapshot_time")
    return str(snap) if snap else None


def render_unified_e2e_tab(
    module3_client: MhrsApiClient,
    triyaj_client: MhrsTriyajClient,
) -> None:
    """Modül 2 Triyaj → Doktor Seçimi → Modül 3 Takvim → Öneri akışı."""
    st.header("Uçtan Uca Hasta Akışı — Modül 2 + Modül 3")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Birleşik Demo Akışı (Yalnız Sentetik Veri · Salt Okunur):</strong>
            1) <strong>Modül 2 (AI Triyaj)</strong> şikâyeti analiz ederek aciliyet ve
            uygun branş/doktorları önerir.
            2) Acil değilse <strong>Modül 3 (Çizelgeleme)</strong> seçilen doktorun
            takvimini ve çakışmasız taslak randevu önerilerini sunar.
            Gerçek kayıt oluşturulmaz ve otomatik onay verilmez
            (<code>simulation_only=true</code>,
            <code>requires_human_approval=true</code>,
            <code>automatically_approved=false</code>).
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Servis erişim kontrol satırı
    c_s1, c_s2, c_s3 = st.columns([2, 2, 2])
    with c_s1:
        if st.button(
            "Modül 2 Sağlık Kontrolü",
            key="btn_m2_health",
            type="secondary",
            use_container_width=True,
        ):
            with st.spinner("Modül 2 `/saglik` kontrol ediliyor..."):
                try:
                    st.session_state["m2_health_res"] = triyaj_client.get_health()
                    st.session_state["m2_health_err"] = None
                except TriyajClientError as exc:
                    st.session_state["m2_health_res"] = None
                    st.session_state["m2_health_err"] = exc
    with c_s2:
        if st.button(
            "Ortak DB Hasta Listesini Getir",
            key="btn_m2_patients",
            type="secondary",
            use_container_width=True,
        ):
            with st.spinner("Ortak sentetik veritabanından hastalar alınıyor..."):
                try:
                    st.session_state["m2_patients_res"] = triyaj_client.get_patients(
                        limit=30
                    )
                    st.session_state["m2_patients_err"] = None
                except TriyajClientError as exc:
                    st.session_state["m2_patients_res"] = None
                    st.session_state["m2_patients_err"] = exc
    with c_s3:
        st.caption(
            f"Modül 2: `{triyaj_client.base_url}`\n\n"
            f"Modül 3: `{module3_client.base_url}`"
        )

    m2_h_err: TriyajClientError | None = st.session_state.get("m2_health_err")
    m2_h_res: TriyajApiResult | None = st.session_state.get("m2_health_res")
    if m2_h_err is not None:
        _render_triyaj_error(m2_h_err, context="Modül 2 /saglik başarısız")
    elif m2_h_res is not None:
        ms_txt = (
            f" · {m2_h_res.elapsed_ms:.1f} ms"
            if m2_h_res.elapsed_ms is not None
            else ""
        )
        st.success(
            f"Modül 2 AI Triyaj Bağlı (HTTP {m2_h_res.status_code}{ms_txt} · "
            f"durum: {m2_h_res.data.get('durum', '-')})"
        )

    m2_p_err: TriyajClientError | None = st.session_state.get("m2_patients_err")
    if m2_p_err is not None:
        _render_triyaj_error(m2_p_err, context="Modül 2 hasta listesi alınamadı")

    # ------------------------------------------------------------------
    # ADIM 1: Şikâyet + Opsiyonel Hasta Seçimi -> POST /triyaj/analiz
    # ------------------------------------------------------------------
    st.markdown("### Adım 1 — Şikâyet Analizi (Modül 2: `POST /triyaj/analiz`)")

    patients_res: TriyajApiResult | None = st.session_state.get("m2_patients_res")
    patients_list: list[dict[str, Any]] = (
        patients_res.data
        if patients_res is not None and isinstance(patients_res.data, list)
        else []
    )

    with st.form("unified_triyaj_form"):
        complaint = st.text_area(
            "Hasta Şikâyet Metni",
            value=st.session_state.get(
                "unified_complaint",
                "Üç gündür geçmeyen boğaz ağrısı, hafif ateş ve yutkunma güçlüğü var.",
            ),
            height=90,
            help=(
                "Acil örneği denemek için: 'Şiddetli göğüs ağrısı, nefes darlığı ve "
                "sol kola yayılan uyuşma var.'"
            ),
        )
        c_p1, c_p2 = st.columns([2.6, 1.4])
        if patients_list:
            patient_options: list[int | None] = [None] + [
                int(p["hasta_id"]) for p in patients_list if "hasta_id" in p
            ]
            by_id = {int(p["hasta_id"]): p for p in patients_list if "hasta_id" in p}
            selected_patient_id = c_p1.selectbox(
                "Ortak Sentetik Veritabanından Hasta (İsteğe Bağlı)",
                options=patient_options,
                index=1 if len(patient_options) > 1 else 0,
                format_func=lambda pid: (
                    "Hasta seçmeden devam et (manuel ID gerekir)"
                    if pid is None
                    else (
                        f"Hasta #{pid} · {by_id[pid].get('ad_soyad', '-')} · "
                        f"{by_id[pid].get('yas', '-')} yaş · "
                        f"{by_id[pid].get('cinsiyet', '-')} · "
                        f"{by_id[pid].get('il', '-')}"
                    )
                ),
            )
        else:
            selected_patient_id = int(
                c_p1.number_input(
                    "Ortak Sentetik Hasta ID (Öneri adımı için gerekli)",
                    min_value=1,
                    max_value=100000,
                    value=int(st.session_state.get("unified_patient_id", 556)),
                    step=1,
                )
            )
        c_p2.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        analyze_submitted = c_p2.form_submit_button(
            "Triyaj Analizi Yap",
            type="primary",
            use_container_width=True,
        )

    if analyze_submitted:
        st.session_state["unified_complaint"] = complaint
        if selected_patient_id is not None:
            st.session_state["unified_patient_id"] = int(selected_patient_id)
        for stale_key in (
            "unified_sched_res",
            "unified_sched_err",
            "unified_rec_res",
            "unified_rec_err",
        ):
            st.session_state.pop(stale_key, None)
        with st.spinner("Modül 2 AI Triyaj servisi şikâyeti analiz ediyor..."):
            try:
                res = triyaj_client.analyze_complaint(
                    complaint,
                    hasta_id=int(selected_patient_id)
                    if selected_patient_id is not None
                    else None,
                    doktor_onerisi_getir=True,
                )
                st.session_state["unified_triyaj_res"] = res
                st.session_state["unified_triyaj_err"] = None
            except TriyajClientError as exc:
                st.session_state["unified_triyaj_res"] = None
                st.session_state["unified_triyaj_err"] = exc

    triyaj_err: TriyajClientError | None = st.session_state.get("unified_triyaj_err")
    triyaj_res: TriyajApiResult | None = st.session_state.get("unified_triyaj_res")

    if triyaj_err is not None:
        _render_triyaj_error(triyaj_err, context="POST /triyaj/analiz başarısız")
        return

    if triyaj_res is None:
        st.caption(
            "Uçtan uca akışı başlatmak için şikâyet metni girip "
            "**Triyaj Analizi Yap** butonuna basın."
        )
        return

    tdata: dict[str, Any] = triyaj_res.data
    acil_mi = bool(tdata.get("acil_mi")) or str(tdata.get("aciliyet")) == "ACIL"
    aciliyet = str(tdata.get("aciliyet", "-"))
    guven = float(tdata.get("guven_skoru", 0.0))
    brans = tdata.get("onerilen_brans")
    alt_brans = tdata.get("alternatif_brans")

    k = st.columns(4)
    k[0].metric("Aciliyet Düzeyi", aciliyet)
    k[1].metric(
        "Önerilen Branş",
        str(brans["brans_adi"]) if isinstance(brans, dict) else "Acil Servis",
    )
    k[2].metric(
        "Modül 2 Sınıflandırma Güveni",
        f"%{guven * 100:.1f}",
        help=(
            "Modül 2 şikâyet sınıflandırma güven skorudur; "
            "Modül 3 No-Show (gelmeme) olasılığı DEĞİLDİR!"
        ),
    )
    k[3].metric(
        "Alternatif Branş",
        str(alt_brans["brans_adi"]) if isinstance(alt_brans, dict) else "Yok",
    )

    if tdata.get("doktor_ozeti"):
        st.markdown(
            f"<div class='mhrs-card-navy'><strong>Hekim Özeti (Modül 2):</strong> "
            f"{html.escape(str(tdata['doktor_ozeti']))}</div>",
            unsafe_allow_html=True,
        )

    for warn in tdata.get("kisit_uyarilari") or []:
        st.warning(str(warn))

    # ACIL GÜVENLİK KAPISI: Modül 3'e geçişi kesinlikle durdur!
    if acil_mi:
        uyari = str(
            tdata.get("acil_uyari")
            or "ACİL DURUM TESPİT EDİLDİ! Derhal 112 Acil Yardım veya en yakın "
            "Acil Servise başvurun."
        )
        st.markdown(
            f"""
            <div class="mhrs-banner mhrs-banner-error">
                <strong>ACİL DURUM — RANDEVU PLANLAMA DURDURULDU</strong><br>
                {html.escape(uyari)}<br>
                <em>Güvenlik kuralı gereği Modül 3 randevu takvimi ve çizelgeleme
                isteği gönderilmedi.</em>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.expander("Ham JSON — Modül 2 Triyaj Yanıtı (ACIL)"):
            st.json(tdata)
        return

    # ------------------------------------------------------------------
    # ADIM 2: Uygun Doktor & Tarih -> Modül 3 Takvim + Öneri
    # ------------------------------------------------------------------
    st.divider()
    st.markdown("### Adım 2 — Doktor Takvimi ve Öneri (Modül 3 FastAPI)")

    if not isinstance(brans, dict) or "brans_id" not in brans:
        st.warning("Modül 2 yanıtında geçerli bir branş kimliği (brans_id) bulunamadı.")
        return

    branch_id = int(brans["brans_id"])
    doctors: list[dict[str, Any]] = tdata.get("uygun_doktorlar") or []
    if not doctors:
        st.warning(
            f"'{brans.get('brans_adi')}' branşı için ortak veritabanında uygun "
            "aktif doktor bulunamadı."
        )
        return

    doc_map = {int(d["doktor_id"]): d for d in doctors if "doktor_id" in d}
    doc_ids = list(doc_map.keys())

    with st.form("unified_module3_form"):
        c_d1, c_d2, c_d3 = st.columns([2.6, 1.4, 1.6])
        selected_doctor_id = c_d1.selectbox(
            "Modül 2 Tarafından Önerilen Uygun Doktor",
            options=doc_ids,
            format_func=lambda did: (
                f"Dr. #{did} · {doc_map[did].get('unvan', '')} "
                f"{doc_map[did].get('ad_soyad', '')} · "
                f"{doc_map[did].get('hastane_adi', '')}"
            ),
        )
        chosen_date = c_d2.date_input(
            "Randevu Tarihi",
            value=st.session_state.get(
                "unified_date", _default_schedule_date_from_health()
            ),
        )
        c_d3.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
        sched_btn = c_d3.form_submit_button(
            "Doktor Takvimini Getir",
            type="primary",
            use_container_width=True,
        )

    if sched_btn:
        st.session_state["unified_doctor_id"] = int(selected_doctor_id)
        st.session_state["unified_date"] = chosen_date
        st.session_state.pop("unified_rec_res", None)
        st.session_state.pop("unified_rec_err", None)
        with st.spinner("Modül 3 üzerinden doktor takvimi getiriliyor..."):
            try:
                sres = module3_client.get_doctor_schedule(
                    int(selected_doctor_id), chosen_date
                )
                st.session_state["unified_sched_res"] = sres
                st.session_state["unified_sched_err"] = None
            except ApiClientError as exc:
                st.session_state["unified_sched_res"] = None
                st.session_state["unified_sched_err"] = exc

    sched_err: ApiClientError | None = st.session_state.get("unified_sched_err")
    sched_res: ApiResult | None = st.session_state.get("unified_sched_res")

    if sched_err is not None:
        _render_module3_error(
            sched_err,
            context="Modül 3 doktor takvimi alınamadı",
        )
        return

    if sched_res is None:
        return

    sdata = sched_res.data
    cap = sdata.get("capacity", {})
    free_slots = int(cap.get("free_slots", 0))

    sk = st.columns(4)
    sk[0].metric("Toplam Slot", f"{cap.get('computed_slots', 0)} slot")
    sk[1].metric("Aktif Randevu", f"{cap.get('active_bookings', 0)} adet")
    sk[2].metric("Boş Slot", f"{free_slots} adet")
    sk[3].metric("Mesai", format_time_window(sdata.get("hours")))

    slots_list = sdata.get("slots", [])
    if slots_list:
        slot_preview = pd.DataFrame(
            [
                {
                    "Saat Aralığı": format_time_window(s),
                    "Durum": SLOT_STATUS_DISPLAY.get(str(s.get("status", "")), "-"),
                    "Uygun": "Evet" if s.get("available_for_booking") else "Hayır",
                }
                for s in slots_list
            ]
        )
        with st.expander(f"Slot Listesi ({len(slots_list)} slot)"):
            st.dataframe(slot_preview, hide_index=True, use_container_width=True)

    if free_slots == 0:
        st.warning("Seçilen doktorun bu tarihte uygun boş slotu bulunmuyor.")

    st.markdown(
        "### Adım 3 — Taslak Randevu Önerisi "
        "(`POST /api/v1/scheduling/recommendations`)"
    )
    patient_for_rec = int(st.session_state.get("unified_patient_id", 556))
    decision_time = _snapshot_decision_time(module3_client)

    doctor_for_rec = int(st.session_state.get("unified_doctor_id", selected_doctor_id))
    c_r1, c_r2 = st.columns([3.4, 2.2])
    with c_r1:
        st.caption(
            f"Eşleştirme: `patient_id={patient_for_rec}`, "
            f"`doctor_id={doctor_for_rec}`, "
            f"`branch_id={branch_id}`, `date={chosen_date.isoformat()}`, "
            f"`decision_time={decision_time or 'API /health gerekli'}`"
        )
    with c_r2:
        rec_clicked = st.button(
            "Randevu Önerisi Al (Taslak)",
            key="btn_unified_recommend",
            type="primary",
            use_container_width=True,
        )

    if rec_clicked:
        if not decision_time:
            st.error(
                "Modül 3 `/health` yanıtından `data_snapshot_time` okunamadı; "
                "karar zamanı sabitlenmeden istek gönderilemez."
            )
        else:
            with st.spinner(
                "Modül 3 çizelgeleme motorundan taslak öneriler alınıyor..."
            ):
                try:
                    rres = module3_client.get_scheduling_recommendations(
                        patient_id=patient_for_rec,
                        doctor_id=int(
                            st.session_state.get(
                                "unified_doctor_id", selected_doctor_id
                            )
                        ),
                        branch_id=branch_id,
                        schedule_date=chosen_date,
                        decision_time=decision_time,
                        risk_aware=True,
                        limit=5,
                    )
                    st.session_state["unified_rec_res"] = rres
                    st.session_state["unified_rec_err"] = None
                except ApiClientError as exc:
                    st.session_state["unified_rec_res"] = None
                    st.session_state["unified_rec_err"] = exc

    rec_err: ApiClientError | None = st.session_state.get("unified_rec_err")
    rec_res: ApiResult | None = st.session_state.get("unified_rec_res")

    if rec_err is not None:
        _render_module3_error(rec_err, context="Modül 3 öneri isteği başarısız")
        return

    if rec_res is None:
        return

    rdata = rec_res.data
    proposals = rdata.get("proposals", [])

    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-warn">
            <strong>Kritik Model Ayrımı ve Güvenlik Sınırı:</strong><br>
            • Yeni randevu taslağı henüz veritabanına kaydedilmediğinden
            <strong>Modül 3 No-Show olasılığı bilinmiyor (<code>null</code>)</strong>
            olarak kalır; Modül 2'nin şikâyet sınıflandırma güven skoru
            (<code>guven_skoru</code>) No-Show tahmini yerine kullanılmaz.<br>
            • Tüm öneriler yalnızca taslaktır: <code>simulation_only=true</code> ·
            <code>requires_human_approval=true</code> ·
            <code>automatically_approved=false</code>.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not proposals:
        reason_text = rdata.get("reason", "-")
        st.warning(f"Uygun randevu önerisi üretilemedi. API gerekçesi: {reason_text}")
    else:
        st.success(f"{len(proposals)} adet çakışmasız taslak alternatif bulundu.")
        prop_df = pd.DataFrame(
            [
                {
                    "Sıra": idx,
                    "Saat Aralığı": format_time_window(p.get("window")),
                    "Tür": p.get("kind", "-"),
                    "Yeni Taslak No-Show Riski": "Bilinmiyor (null)",
                    "İnsan Onayı": "Gerekli"
                    if p.get("requires_human_approval")
                    else "Hayır",
                    "Otomatik Onay": "Hayır"
                    if p.get("automatically_approved") is False
                    else "Evet",
                    "Gerekçe": p.get("reason", "-"),
                }
                for idx, p in enumerate(proposals, start=1)
            ]
        )
        st.dataframe(prop_df, hide_index=True, use_container_width=True)

    c_j1, c_j2 = st.columns(2)
    with c_j1:
        with st.expander("Ham JSON — Modül 2 Triyaj Yanıtı"):
            st.json(tdata)
    with c_j2:
        with st.expander(
            f"Ham JSON — Modül 3 Öneri Yanıtı (HTTP {rec_res.status_code})"
        ):
            prov_time = format_datetime_tr(
                rdata.get("provenance", {}).get("decision_time")
            )
            st.caption(f"Veri anı: {prov_time}")
            st.json(rdata)
