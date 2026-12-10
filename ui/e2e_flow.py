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
    resolve_module2_ui_url,
)


def evaluate_recommended_doctors(
    doctors: list[dict[str, Any]],
    branch_id: int,
    module3_client: MhrsApiClient,
    cache: dict[int, ApiResult],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], ApiClientError | None]:
    """Modül 2 doktorlarının her biri için Modül 3 gerçek takvim uygunluğunu denetle.

    Yalnızca `branch_id` eşleşen ve en az 1 `bookable=True` günü bulunan
    doktorlar `available` listesine alınır. `bookable=True` koşulu gevşetilmez.
    """
    available: list[dict[str, Any]] = []
    unavailable: list[dict[str, Any]] = []
    first_error: ApiClientError | None = None

    for doc in doctors:
        if "doktor_id" not in doc:
            continue
        did = int(doc["doktor_id"])
        if did not in cache:
            try:
                cache[did] = module3_client.get_doctor_schedule_dates(did)
            except ApiClientError as exc:
                if exc.status_code == 404:
                    unavailable.append(
                        {
                            "doctor": doc,
                            "reason": "Modül 3 veritabanında doktor kaydı bulunamadı.",
                        }
                    )
                    continue
                if first_error is None:
                    first_error = exc
                continue

        res = cache[did]
        data = res.data if isinstance(res.data, dict) else {}
        doc_branch = data.get("branch_id")
        if doc_branch is not None and int(doc_branch) != int(branch_id):
            unavailable.append(
                {
                    "doctor": doc,
                    "reason": "Doktor branş kaydı önerilen poliklinikle eşleşmiyor.",
                }
            )
            continue

        all_entries: list[dict[str, Any]] = data.get("dates") or []
        bookable = [e for e in all_entries if bool(e.get("bookable"))]
        if not bookable:
            unavailable.append(
                {
                    "doctor": doc,
                    "reason": (
                        "Sentetik veri anlık görüntüsünden sonra uygun çalışma "
                        "günü bulunmuyor."
                    ),
                }
            )
            continue

        available.append(
            {
                "doctor_id": did,
                "doctor": doc,
                "bookable_dates": bookable,
                "snapshot_time": data.get("data_snapshot_time"),
            }
        )

    return available, unavailable, first_error


def _clear_schedule_and_rec_state(*, clear_doctor_selection: bool = False) -> None:
    """Seçim değiştiğinde eski takvim/öneri durumlarının sızmasını engelle."""
    keys = [
        "unified_sched_res",
        "unified_sched_err",
        "unified_rec_res",
        "unified_rec_err",
        "unified_last_date",
        "unified_bookable_date_selector",
    ]
    if clear_doctor_selection:
        keys.extend(
            [
                "unified_sched_dates_cache",
                "unified_last_doctor_id",
                "unified_doctor_selector",
                "unified_doctor_id",
                "unified_date",
            ]
        )
    for key in keys:
        st.session_state.pop(key, None)


def _consume_handoff_if_present(triyaj_client: MhrsTriyajClient) -> None:
    """URL'de ?handoff=<token> varsa tek kullanımlık Modül 2 bağlamını tüket."""
    raw_token = st.query_params.get("handoff")
    if isinstance(raw_token, list):
        token = str(raw_token[0]).strip() if raw_token else ""
    else:
        token = str(raw_token or "").strip()
    if not token:
        return
    st.query_params.pop("handoff", None)
    if st.session_state.get("last_consumed_handoff_token") == token:
        return
    st.session_state["last_consumed_handoff_token"] = token
    _clear_schedule_and_rec_state(clear_doctor_selection=True)
    try:
        res = triyaj_client.consume_handoff(token)
        payload = res.data if isinstance(res.data, dict) else {}
        brans_id = payload.get("brans_id")
        brans_adi = payload.get("brans_adi")
        normalized: dict[str, Any] = {
            "metin": payload.get("sikayet_metni"),
            "aciliyet": payload.get("aciliyet", "RUTIN"),
            "aciliyet_puani": payload.get("aciliyet_puani", 1),
            "aciliyet_aciklama": payload.get("aciliyet_aciklama"),
            "acil_mi": bool(payload.get("acil_mi", False)),
            "acil_uyari": payload.get("acil_uyari"),
            "guven_skoru": float(payload.get("guven_skoru", 0.0)),
            "onerilen_brans": (
                {"brans_id": int(brans_id), "brans_adi": str(brans_adi or "-")}
                if brans_id is not None
                else None
            ),
            "alternatif_brans": payload.get("alternatif_brans"),
            "doktor_ozeti": payload.get("doktor_ozeti"),
            "uygun_doktorlar": payload.get("uygun_doktorlar") or [],
            "kisit_uyarilari": payload.get("kisit_uyarilari") or [],
            "handoff_received": True,
        }
        st.session_state["unified_triyaj_res"] = TriyajApiResult(
            status_code=res.status_code,
            data=normalized,
            url=res.url,
            elapsed_ms=res.elapsed_ms,
        )
        st.session_state["unified_triyaj_err"] = None
        st.session_state["unified_handoff_err"] = None
        if payload.get("hasta_id") is not None:
            st.session_state["unified_patient_id"] = int(payload["hasta_id"])
        if (
            isinstance(payload.get("sikayet_metni"), str)
            and payload["sikayet_metni"].strip()
        ):
            st.session_state["unified_complaint"] = payload["sikayet_metni"].strip()
    except TriyajClientError as exc:
        st.session_state["unified_handoff_err"] = exc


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
    _consume_handoff_if_present(triyaj_client)

    st.header("Randevu Planlama — Uçtan Uca Hasta Akışı")
    st.markdown(
        """
        <div class="mhrs-banner mhrs-banner-info">
            <strong>Nasıl Çalışır? (Sentetik Veri · Salt Okunur Simülasyon):</strong>
            1) <strong>Modül 2 (AI Triyaj)</strong> ön değerlendirme sonucuna göre
            uygun poliklinik ve aktif doktorları belirler.
            2) Acil durum yoksa <strong>Modül 3 (Randevu Planlama)</strong> seçilen
            doktorun gerçek çalışma günlerini gösterir ve çakışmasız
            <strong>taslak randevu önerileri</strong> sunar.
            Gerçek randevu kaydı oluşturulmaz ve otomatik onay verilmez
            (<code>simulation_only=true</code>,
            <code>requires_human_approval=true</code>,
            <code>automatically_approved=false</code>).
        </div>
        """,
        unsafe_allow_html=True,
    )

    handoff_err: TriyajClientError | None = st.session_state.get("unified_handoff_err")
    if handoff_err is not None:
        m2_url = resolve_module2_ui_url()
        st.warning(
            f"**Aktarım bağlantısı geçersiz veya süresi dolmuş:** "
            f"{handoff_err.message} "
            f"[Modül 2'ye dönüp]({m2_url}) yeniden değerlendirme yapabilir veya "
            "aşağıdan şikâyetinizi doğrudan girebilirsiniz."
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
                "Belimden bacağıma vuran ağrı var.",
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
        _clear_schedule_and_rec_state(clear_doctor_selection=True)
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
    if tdata.get("handoff_received"):
        orig_complaint = tdata.get("metin")
        complaint_note = (
            f" · **Aktarılan şikâyet:** “{orig_complaint}”"
            if isinstance(orig_complaint, str) and orig_complaint.strip()
            else ""
        )
        st.success(
            "Modül 2 Ön Değerlendirme sonucu güvenli tek kullanımlık aktarım ile "
            f"alındı{complaint_note}. Aşağıdan doktor ve uygun çalışma gününü "
            "seçebilirsiniz."
        )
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
    # ADIM 2: Uygun Doktor & Gerçek Çalışma Günleri -> Modül 3 Takvim
    # ------------------------------------------------------------------
    st.divider()
    st.markdown("### Adım 2 — Doktor Seçimi ve Çalışma Takvimi")

    if not isinstance(brans, dict) or "brans_id" not in brans:
        st.warning("Modül 2 yanıtında geçerli bir branş bilgisi bulunamadı.")
        return

    branch_id = int(brans["brans_id"])
    branch_name = str(brans.get("brans_adi") or "-")
    doctors: list[dict[str, Any]] = tdata.get("uygun_doktorlar") or []
    if not doctors:
        st.warning(
            "Bu branş için demo verisinde planlanmış çalışma takvimi bulunan "
            "doktor yok."
        )
        return

    dates_cache: dict[int, ApiResult] = st.session_state.setdefault(
        "unified_sched_dates_cache", {}
    )
    with st.spinner(
        "Önerilen doktorların gerçek çalışma takvimleri kontrol ediliyor..."
    ):
        available_docs, unavailable_docs, dates_err = evaluate_recommended_doctors(
            doctors,
            branch_id,
            module3_client,
            dates_cache,
        )

    if dates_err is not None and not available_docs:
        _render_module3_error(
            dates_err,
            context="Doktor çalışma günleri alınamadı",
        )
        return

    if not available_docs:
        st.warning(
            "Bu branş için demo verisinde planlanmış çalışma takvimi bulunan "
            "doktor yok."
        )
        if unavailable_docs:
            with st.expander("Neden uygun doktor listelenemedi?"):
                st.caption(
                    "Modül 2 tarafından önerilen aktif hekimlerin sentetik veri "
                    "anlık görüntüsü sonrası planlanmış bir çalışma günü bulunmuyor. "
                    "Rastgele doktor seçilmedi ve sahte takvim üretilmedi."
                )
        return

    # Yalnızca gerçek bookable günü bulunan doktorların özet kartları
    snap_label = format_datetime_tr(
        available_docs[0].get("snapshot_time")
        or _snapshot_decision_time(module3_client)
    )
    st.info(
        f"**Sentetik Senaryo Tarihi:** Veri anlık görüntüsü `{snap_label}` olarak "
        "sabitlenmiştir. Aşağıdaki çalışma günleri bu sentetik senaryo anına göre "
        "planlı günlerdir (bugünün gerçek takvimi değildir)."
    )

    card_cols = st.columns(min(len(available_docs), 3))
    for idx, item in enumerate(available_docs):
        doc_info = item["doctor"]
        full_name = (
            f"{doc_info.get('unvan', '')} {doc_info.get('ad_soyad', '')}".strip()
        )
        hosp = str(doc_info.get("hastane_adi", "-"))
        day_count = len(item["bookable_dates"])
        with card_cols[idx % len(card_cols)]:
            st.markdown(
                f"<div class='mhrs-card-navy'>"
                f"<strong>{html.escape(full_name)}</strong><br>"
                f"<span>{html.escape(branch_name)} · {html.escape(hosp)}</span><br>"
                f"<span>Uygun çalışma günü: <strong>{day_count} gün</strong></span>"
                f"</div>",
                unsafe_allow_html=True,
            )

    avail_map = {item["doctor_id"]: item for item in available_docs}
    avail_ids = list(avail_map.keys())
    if st.session_state.get("unified_doctor_selector") not in avail_ids:
        st.session_state["unified_doctor_selector"] = avail_ids[0]

    selected_doctor_id = st.selectbox(
        "Uygun Doktor Seçimi",
        options=avail_ids,
        key="unified_doctor_selector",
        format_func=lambda did: (
            f"{avail_map[did]['doctor'].get('unvan', '')} "
            f"{avail_map[did]['doctor'].get('ad_soyad', '')} · "
            f"{branch_name} ({len(avail_map[did]['bookable_dates'])} uygun gün)"
        ).strip(),
    )

    if st.session_state.get("unified_last_doctor_id") != int(selected_doctor_id):
        st.session_state["unified_last_doctor_id"] = int(selected_doctor_id)
        _clear_schedule_and_rec_state(clear_doctor_selection=False)

    bookable_entries = avail_map[int(selected_doctor_id)]["bookable_dates"]
    date_options = [str(e["date"]) for e in bookable_entries]
    date_meta = {str(e["date"]): e for e in bookable_entries}

    if st.session_state.get("unified_bookable_date_selector") not in date_options:
        st.session_state["unified_bookable_date_selector"] = date_options[0]

    c_d1, c_d2 = st.columns([2.8, 1.8])
    chosen_date_str = c_d1.selectbox(
        "Uygun Çalışma Tarihi (senaryo verisinde planlı ve aktif günler)",
        options=date_options,
        key="unified_bookable_date_selector",
        format_func=lambda ds: (
            f"{ds} · {date_meta[ds].get('total_slots', 0)} slot "
            f"({date_meta[ds].get('slot_minutes', 0)} dk)"
        ),
    )
    if st.session_state.get("unified_last_date") != chosen_date_str:
        st.session_state["unified_last_date"] = chosen_date_str
        for stale_key in (
            "unified_sched_res",
            "unified_sched_err",
            "unified_rec_res",
            "unified_rec_err",
        ):
            st.session_state.pop(stale_key, None)

    chosen_date = date.fromisoformat(chosen_date_str)
    c_d2.markdown("<div style='height: 1.85rem;'></div>", unsafe_allow_html=True)
    sched_btn = c_d2.button(
        "Doktor Takvimini Getir",
        key="btn_unified_schedule",
        type="primary",
        use_container_width=True,
    )

    if sched_btn:
        st.session_state["unified_doctor_id"] = int(selected_doctor_id)
        st.session_state["unified_date"] = chosen_date
        st.session_state.pop("unified_rec_res", None)
        st.session_state.pop("unified_rec_err", None)
        with st.spinner("Seçilen doktorun günlük takvimi getiriliyor..."):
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
            <strong>tahmini gelmeme olasılığı (No-Show) henüz tahmin üretilemiyor
            (<code>null</code>)</strong> olarak kalır; Modül 2'nin ön değerlendirme
            güven skoru (<code>guven_skoru</code>) randevuya gelmeme riski yerine
            kullanılmaz.<br>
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
                    "Randevuya Gelmeme Riski (No-Show)": (
                        "Henüz tahmin üretilemiyor (null)"
                    ),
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
