"""Aplikasi Web SIPERAN — Sistem Pemetaan Pengangguran.

Klasterisasi Wilayah Berdasarkan Tingkat Pengangguran Terbuka (Data Resmi BPS).
Shell aplikasi: konfigurasi halaman, pemuatan data, klasterisasi, dan navigasi.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.audit import AuditLogger
from src.auth import current_user, is_admin, sync_auth_cookie
from src.clustering import (
    FEATURE_KABKOTA,
    FEATURE_PROVINSI_STATIC,
    cluster_dataframe_multi,
)
from src.data_loader import BPSDatasetBundle, load_bps_datasets_auto
from src.indicators import load_indicator_dataframe, load_indicator_status
from src.geojson_map import build_kabkota_map, build_province_map, match_kabkota_to_map, match_provinsi_to_map
from src.pages.accounts_page import render_accounts_page
from src.pages.admin_page import render_admin_page
from src.pages.audit_page import render_audit_page
from src.pages.agent_page import render_agent_page
from src.pages.analysis_page import render_analysis_page
from src.pages.login_page import render_account_menu, render_login_page
from src.pages.map_page import render_map_page
from src.pages.profile_page import render_profile_page
from src.pages.register_page import render_register_page
from src.pages.report_page import render_report_page
from src.ui_common import (
    AppContext,
    PAGE_TITLE,
    inject_css,
    render_banner,
    render_disclaimer,
    render_sidebar_brand,
    render_sidebar_clustering_card,
    render_sidebar_footer,
)

BASE_DIR = Path(__file__).resolve().parent

st.set_page_config(
    page_title=PAGE_TITLE,
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_css()


@st.cache_data(show_spinner="Memuat dataset BPS (API atau CSV cadangan)...", ttl=3600)
def get_datasets() -> BPSDatasetBundle:
    return load_bps_datasets_auto(BASE_DIR)


@st.cache_data(show_spinner="Menyiapkan peta provinsi...", ttl=86400)
def get_prov_map() -> dict:
    return build_province_map(BASE_DIR)


@st.cache_data(show_spinner="Menyiapkan peta kabupaten/kota...", ttl=86400)
def get_kab_map() -> dict:
    return build_kabkota_map(BASE_DIR)


@st.cache_resource
def get_audit_logger() -> AuditLogger:
    return AuditLogger(BASE_DIR / "data" / "siperan_audit.db")


PAGES = {
    "Peta Utama": render_map_page,
    "Analisis": render_analysis_page,
    "Profil Wilayah": render_profile_page,
    "Agen SIPERAN": render_agent_page,
    "Laporan & Metodologi": render_report_page,
}


def main() -> None:
    # --- Gerbang autentikasi: semua halaman wajib login ---
    user = current_user()
    sync_auth_cookie(user)  # tulis/hapus cookie sesi persisten (sekali per sesi)
    if user is None:
        audit = get_audit_logger()
        if st.session_state.get("auth_view") == "register":
            render_register_page(audit=audit)
        else:
            render_login_page(audit=audit)
        return

    bundle = get_datasets()
    audit = get_audit_logger()

    # Menu admin hanya ditampilkan & dapat diakses role admin (RBAC)
    pages = dict(PAGES)
    if is_admin(user):
        pages["Admin"] = render_admin_page
        pages["Manajemen Akun"] = render_accounts_page
        pages["Audit Log"] = render_audit_page

    with st.sidebar:
        render_sidebar_brand()

        page = st.radio("Navigasi:", options=list(pages.keys()), key="nav_page")

        # Guard backend: tolak halaman admin walau page dipaksa lewat session state
        if page in ("Admin", "Manajemen Akun", "Audit Log") and not is_admin(user):
            st.error("Akses ditolak: halaman Administrator khusus role admin.")
            st.stop()

        st.divider()
        render_sidebar_clustering_card()

        periode_label = st.selectbox(
            "Periode Acuan Provinsi:",
            options=["Agustus 2026 (Terbaru)", "Februari 2026"],
            key="periode",
        )
        kolom_prov_tpt = "tpt_februari_2026" if periode_label.startswith("Februari") else "tpt_agustus_2026"

        st.divider()
        render_sidebar_footer(bundle)
        st.divider()
        render_account_menu(user)

    # --- Klasterisasi K-Means Multi-Fitur (satu-satunya metode) ---
    try:
        feat_prov = [kolom_prov_tpt] + [c for c in FEATURE_PROVINSI_STATIC if c in bundle.provinsi_gabungan.columns]
        df_prov, summary_prov = cluster_dataframe_multi(
            bundle.provinsi_gabungan, feat_prov, reference_col=kolom_prov_tpt
        )
        df_kab, summary_kab = cluster_dataframe_multi(
            bundle.kabkota_2025, FEATURE_KABKOTA, reference_col="tpt_total"
        )
    except Exception as exc:
        st.error(f"Gagal melakukan klasterisasi: {exc}")
        st.stop()

    # --- Penggabungan dengan peta ---
    prov_map = get_prov_map()
    kab_map = get_kab_map()
    df_prov, prov_stats = match_provinsi_to_map(df_prov, prov_map)
    df_kab, _unmatched, kab_stats = match_kabkota_to_map(df_kab, kab_map)

    cluster_sig = f"kmeans_multi:{kolom_prov_tpt}"
    if st.session_state.get("_last_cluster_sig") != cluster_sig:
        audit.record(
            jenis_kejadian="KLASTERISASI",
            ringkasan=(
                f"Metode=kmeans_multi, periode={kolom_prov_tpt} | "
                f"Prov R/Y/G={summary_prov.jumlah_red}/{summary_prov.jumlah_yellow}/{summary_prov.jumlah_green} | "
                f"Kab R/Y/G={summary_kab.jumlah_red}/{summary_kab.jumlah_yellow}/{summary_kab.jumlah_green}"
            ),
            aktor="Pengguna",
        )
        st.session_state["_last_cluster_sig"] = cluster_sig

    # --- Indikator BPS tambahan (opsional, hasil impor manual) ---
    indicator_status = load_indicator_status(BASE_DIR)
    indicator_df = load_indicator_dataframe(BASE_DIR)

    ctx = AppContext(
        bundle=bundle,
        audit=audit,
        base_dir=BASE_DIR,
        indicator_df=indicator_df,
        indicator_status=indicator_status,
        df_prov=df_prov,
        summary_prov=summary_prov,
        df_kab=df_kab,
        summary_kab=summary_kab,
        kolom_prov_tpt=kolom_prov_tpt,
        label_periode_prov=periode_label,
        metode="kmeans_multi",
        prov_map=prov_map,
        kab_map=kab_map,
        prov_match_stats=prov_stats,
        kab_match_stats=kab_stats,
    )

    render_banner(page_name=page, ctx=ctx)
    render_disclaimer()
    pages[page](ctx)


if __name__ == "__main__":
    main()
