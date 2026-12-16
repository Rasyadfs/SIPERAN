"""Halaman Detail Audit Log SIPERAN — khusus Administrator.

Menampilkan seluruh riwayat aktivitas sistem dengan pencarian, filter,
statistik ringkasan, detail aktivitas, dan ekspor CSV.
"""

from __future__ import annotations

import html as html_lib
from datetime import datetime

import pandas as pd
import streamlit as st

from src.auth import ROLE_LABELS, current_user, get_user_store, require_admin
from src.ui_common import AppContext, render_section_header, render_stat_grid

_DETAIL_KEY = "audit_detail_id"
_PAGE_SIZE = 15

_STATUS_INFO = "Informasi"
_STATUS_OK = "Berhasil"
_STATUS_FAIL = "Gagal"


def _status_of(jenis: str) -> str:
    j = (jenis or "").upper()
    if "GAGAL" in j or "DENY" in j or "TOlak" in j.upper():
        return _STATUS_FAIL
    if any(k in j for k in ("LOGIN", "REGISTRASI", "ADMIN", "KLASTER", "EKSPOR", "UBAH", "PASSWORD")):
        return _STATUS_OK
    return _STATUS_INFO


def _status_badge(status: str) -> str:
    color = {"Berhasil": "#16A34A", "Gagal": "#DC2626", "Informasi": "#2879B9"}.get(status, "#647B93")
    return (
        f'<span style="display:inline-block;padding:0.12rem 0.6rem;border-radius:999px;'
        f'font-size:0.74rem;font-weight:700;color:#fff;background:{color}">{html_lib.escape(status)}</span>'
    )


def _parse_waktu(waktu: str) -> datetime | None:
    try:
        return datetime.strptime(waktu, "%Y-%m-%d %H:%M:%S WIB")
    except (ValueError, TypeError):
        return None


def _actor_info(aktor: str, store) -> tuple[str, str]:
    """Resolve aktor -> (nama tampilan, role)."""
    if not aktor or aktor in ("Anonymous", "Pengguna", "Sistem"):
        return (aktor or "Sistem", "-")
    u = store.get_user_by_username(aktor)
    if u:
        return (u["display_name"], ROLE_LABELS.get(u["role"], u["role"]))
    return (aktor, "-")


def _render_detail(rec: dict, store) -> None:
    nama, role = _actor_info(rec.get("aktor", ""), store)
    status = _status_of(rec.get("jenis_kejadian", ""))
    meta = rec.get("metadata_json") or "-"
    st.markdown(
        '<div style="border:1px solid #D7E4F0;border-radius:14px;padding:1rem 1.2rem;'
        'background:#F7FAFD;margin-bottom:1rem">'
        '<strong style="color:#153B65;font-size:1.02rem">Detail Aktivitas</strong>'
        '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0.5rem 1.2rem;'
        'font-size:0.88rem;color:#19334F;margin-top:0.6rem">'
        f'<div><b>ID Event:</b> {rec.get("event_id", "-")}</div>'
        f'<div><b>Waktu:</b> {html_lib.escape(rec.get("waktu_wib", "-"))}</div>'
        f'<div><b>Pengguna:</b> {html_lib.escape(nama)}</div>'
        f'<div><b>Username/Aktor:</b> {html_lib.escape(rec.get("aktor", "-"))}</div>'
        f'<div><b>Role:</b> {html_lib.escape(role)}</div>'
        f'<div><b>Jenis Aktivitas:</b> {html_lib.escape(rec.get("jenis_kejadian", "-"))}</div>'
        f'<div><b>Status:</b> {status}</div>'
        f'<div style="grid-column:1/-1"><b>Deskripsi:</b> {html_lib.escape(rec.get("ringkasan", "-"))}</div>'
        f'<div style="grid-column:1/-1"><b>Metadata:</b> <code style="font-size:0.78rem">'
        f'{html_lib.escape(str(meta)[:2000])}</code></div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def render_audit_page(ctx: AppContext) -> None:
    admin = require_admin(current_user())
    store = get_user_store()

    render_section_header(
        "Riwayat Aktivitas Sistem",
        "Seluruh jejak audit SIPERAN: login, registrasi, administrasi, dan aktivitas data.",
        badge="Admin Only",
    )

    records = ctx.audit.fetch_records()
    rows = []
    today_str = datetime.now().strftime("%Y-%m-%d")
    for rec in records:
        dt = _parse_waktu(rec.get("waktu_wib", ""))
        nama, role = _actor_info(rec.get("aktor", ""), store)
        jenis = rec.get("jenis_kejadian", "")
        status = _status_of(jenis)
        role_key = role if role in ("Administrator", "Pengguna") else "Lainnya"
        rows.append(
            {
                "event_id": rec.get("event_id"),
                "waktu": rec.get("waktu_wib", ""),
                "tanggal": dt.date().isoformat() if dt else "",
                "nama": nama,
                "aktor": rec.get("aktor", ""),
                "role": role_key,
                "jenis": jenis,
                "deskripsi": rec.get("ringkasan", ""),
                "status": status,
                "metadata": rec.get("metadata_json") or "",
                "rec": rec,
            }
        )
    df = pd.DataFrame(rows)

    # ---------- Statistik ringkasan ----------
    total = len(df)
    today_count = int((df["tanggal"] == today_str).sum()) if total else 0
    admin_count = int((df["role"] == "Administrator").sum()) if total else 0
    user_count = int((df["role"] == "Pengguna").sum()) if total else 0
    ok_count = int((df["status"] == _STATUS_OK).sum()) if total else 0
    fail_count = int((df["status"] == _STATUS_FAIL).sum()) if total else 0
    render_stat_grid(
        [
            {"label": "Total Aktivitas", "value": str(total), "sub": "Seluruh audit log",
             "accent": "#2879B9", "icon_bg": "#EAF2FA", "icon_color": "#2879B9",
             "icon": "file", "spark": "bars", "spark_color": "#55A9DC"},
            {"label": "Aktivitas Hari Ini", "value": str(today_count), "sub": "Hari ini (WIB)",
             "accent": "#1D5488", "icon_bg": "#EAF2FA", "icon_color": "#1D5488",
             "icon": "trending", "spark": "none"},
            {"label": "Oleh Administrator", "value": str(admin_count), "sub": "Role admin",
             "accent": "#153B65", "icon_bg": "#EAF2FA", "icon_color": "#153B65",
             "icon": "shield", "spark": "none"},
            {"label": "Oleh Pengguna", "value": str(user_count), "sub": "Role user",
             "accent": "#2879B9", "icon_bg": "#EAF2FA", "icon_color": "#2879B9",
             "icon": "users", "spark": "none"},
            {"label": "Berhasil", "value": str(ok_count), "sub": f"Gagal: {fail_count}",
             "accent": "#16A34A", "icon_bg": "#F0FDF4", "icon_color": "#16A34A",
             "icon": "check", "spark": "none"},
            {"label": "Gagal", "value": str(fail_count), "sub": "Percobaan tidak valid",
             "accent": "#DC2626", "icon_bg": "#FEF2F2", "icon_color": "#DC2626",
             "icon": "alert", "spark": "none"},
        ]
    )

    # ---------- Panel detail ----------
    detail_id = st.session_state.get(_DETAIL_KEY)
    if detail_id is not None:
        match = df[df["event_id"] == detail_id]
        if match.empty:
            st.session_state.pop(_DETAIL_KEY, None)
        else:
            _render_detail(match.iloc[0]["rec"], store)
            if st.button("Tutup Detail", key="audit_close_detail"):
                st.session_state.pop(_DETAIL_KEY, None)
                st.rerun()

    if df.empty:
        st.info("Belum ada catatan audit.")
        return

    # ---------- Filter & pencarian ----------
    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    with f1:
        query = st.text_input(
            "Cari nama pengguna / username",
            placeholder="Ketik untuk mencari...",
            key="audit_search",
        ).strip().lower()
    with f2:
        jenis_opts = ["Semua"] + sorted(df["jenis"].unique().tolist())
        jenis_filter = st.selectbox("Jenis aktivitas", options=jenis_opts, key="audit_jenis")
    with f3:
        role_filter = st.selectbox("Role", options=["Semua", "Administrator", "Pengguna", "Lainnya"], key="audit_role")
    with f4:
        status_filter = st.selectbox("Status", options=["Semua", _STATUS_OK, _STATUS_FAIL, _STATUS_INFO], key="audit_status")

    dates = sorted(d for d in df["tanggal"].unique().tolist() if d)
    d1, d2 = st.columns([1, 1])
    with d1:
        date_from = st.selectbox("Dari tanggal", options=["Semua"] + dates, key="audit_date_from")
    with d2:
        date_to = st.selectbox("Sampai tanggal", options=["Semua"] + list(reversed(dates)), key="audit_date_to")

    sort_order = st.radio(
        "Urutan waktu", options=["Terbaru dulu", "Terlama dulu"], horizontal=True,
        key="audit_sort",
    )

    # Terapkan filter
    m = pd.Series(True, index=df.index)
    if query:
        m &= df["nama"].str.lower().str.contains(query, na=False) | df["aktor"].str.lower().str.contains(query, na=False)
    if jenis_filter != "Semua":
        m &= df["jenis"] == jenis_filter
    if role_filter != "Semua":
        m &= df["role"] == role_filter
    if status_filter != "Semua":
        m &= df["status"] == status_filter
    if date_from != "Semua":
        m &= df["tanggal"] >= date_from
    if date_to != "Semua":
        m &= df["tanggal"] <= date_to
    if sort_order == "Terlama dulu":
        m = m & df["event_id"].notna()
        filtered = df[m].sort_values("event_id")
    else:
        filtered = df[m]

    # ---------- Ekspor CSV ----------
    export_df = filtered[["waktu", "nama", "aktor", "role", "jenis", "deskripsi", "status"]].copy()
    export_df.columns = ["Waktu", "Nama Pengguna", "Username/Aktor", "Role", "Jenis Aktivitas", "Deskripsi", "Status"]
    st.download_button(
        "⬇ Unduh Audit Log (CSV)",
        data=export_df.to_csv(index=False).encode("utf-8-sig"),
        file_name="siperan_audit_log.csv",
        mime="text/csv",
        key="audit_download_csv",
    )

    st.caption(f"Menampilkan {len(filtered)} dari {total} catatan aktivitas.")
    if filtered.empty:
        st.info("Tidak ada aktivitas yang cocok dengan filter.")
        return

    # ---------- Daftar aktivitas (paginasi) ----------
    total_pages = max(1, (len(filtered) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = st.number_input("Halaman", min_value=1, max_value=total_pages, value=1, key="audit_page")
    page_df = filtered.iloc[(page - 1) * _PAGE_SIZE : page * _PAGE_SIZE]

    for _, row in page_df.iterrows():
        st.markdown(
            f'<div style="border:1px solid #D7E4F0;border-radius:12px;padding:0.65rem 0.9rem;'
            f'margin-bottom:0.5rem;background:#FFFFFF">'
            f'<div style="display:flex;align-items:center;gap:0.7rem;flex-wrap:wrap">'
            f'<div style="flex:1;min-width:240px">'
            f'<div style="font-weight:700;color:#153B65;font-size:0.9rem">'
            f'{html_lib.escape(row["nama"])} '
            f'<span style="font-weight:500;color:#647B93;font-size:0.78rem">@{html_lib.escape(row["aktor"])}</span></div>'
            f'<div style="font-size:0.8rem;color:#647B93">{html_lib.escape(row["waktu"])} '
            f'&bull; {html_lib.escape(row["jenis"])} &bull; {html_lib.escape(str(row["deskripsi"])[:140])}</div>'
            f'</div>'
            f'<div>{_role_badge_small(row["role"])} {_status_badge(row["status"])}</div>'
            f'</div></div>',
            unsafe_allow_html=True,
        )
        if st.button("Detail", key=f"audit_detail_{int(row['event_id'])}", use_container_width=True):
            st.session_state[_DETAIL_KEY] = int(row["event_id"])
            st.rerun()
        st.markdown("<div style='height:0.35rem'></div>", unsafe_allow_html=True)


def _role_badge_small(role: str) -> str:
    color = {"Administrator": "#B45309", "Pengguna": "#2879B9"}.get(role, "#647B93")
    return (
        f'<span style="display:inline-block;padding:0.1rem 0.55rem;border-radius:999px;'
        f'font-size:0.72rem;font-weight:700;color:#fff;background:{color}">{html_lib.escape(role)}</span>'
    )
