"""Halaman Laporan & Metodologi SIPERAN."""

from __future__ import annotations

import html as html_lib
import re

import pandas as pd
import streamlit as st

from src.clustering import RED_ZONE, YELLOW_ZONE, GREEN_ZONE, ZONE_LABELS_ID
from src.exporter import export_dataframe_to_csv_bytes, generate_pdf_report_bytes
from src.ui_common import (
    AppContext,
    render_section_header,
    render_stat_grid,
    render_styled_table,
    tahun_label_kabkota,
)


def _dashboard_section(ctx: AppContext) -> None:
    """Dashboard statistik ringkas seluruh hasil analisis."""
    render_section_header(
        "1. Dashboard Statistik",
        "Ringkasan eksekutif cakupan wilayah, nilai TPT ekstrem, dan rata-rata gender tingkat kabupaten/kota.",
        badge="Ringkasan Eksekutif",
    )
    df = ctx.df_kab
    tpt_col = "tpt_total"
    nama_col = "kabupaten_kota"
    top_tpt = df.loc[df[tpt_col].idxmax()] if tpt_col in df.columns and df[tpt_col].notna().any() else None
    bot_tpt = df.loc[df[tpt_col].idxmin()] if tpt_col in df.columns and df[tpt_col].notna().any() else None

    cards = [
        {
            "label": "Total Wilayah Dianalisis",
            "value": f"{len(df)}",
            "sub": f"Kabupaten/Kota ({tahun_label_kabkota(ctx.bundle)})",
            "accent": "#153B65",
            "icon_bg": "#EAF2FA",
            "icon_color": "#153B65",
            "icon": "layers",
            "spark": "bars",
            "spark_color": "#2879B9",
        },
        {
            "label": "Rata-rata TPT Nasional (Agu 2025)",
            "value": f"{float(ctx.bundle.nasional_2025.get('tpt_total_2025', 0)):.2f}%",
            "sub": "Acuan Resmi BPS",
            "sub_color": "#1D5488",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "globe",
            "spark": "line",
            "spark_color": "#2879B9",
        },
    ]
    if top_tpt is not None and bot_tpt is not None:
        cards.extend([
            {
                "label": "TPT Tertinggi",
                "value": f"{float(top_tpt[tpt_col]):.2f}%",
                "sub": str(top_tpt[nama_col])[:28],
                "sub_color": "#DC2626",
                "accent": "#DC2626",
                "icon_bg": "#FEF2F2",
                "icon_color": "#DC2626",
                "icon": "alert",
            },
            {
                "label": "TPT Terendah",
                "value": f"{float(bot_tpt[tpt_col]):.2f}%",
                "sub": str(bot_tpt[nama_col])[:28],
                "sub_color": "#16A34A",
                "accent": "#16A34A",
                "icon_bg": "#F0FDF4",
                "icon_color": "#16A34A",
                "icon": "check",
            },
        ])
    render_stat_grid(cards)

    zone_meta = [
        (RED_ZONE, "#DC2626", "#FEF2F2", "#DC2626", "alert"),
        (YELLOW_ZONE, "#EAB308", "#FEFCE8", "#CA8A04", "shield"),
        (GREEN_ZONE, "#16A34A", "#F0FDF4", "#16A34A", "check"),
    ]
    z_cards = []
    for zona, accent, ibg, icolor, icon_k in zone_meta:
        n = int((df["zona"] == zona).sum()) if "zona" in df.columns else 0
        pct = f"{n / len(df) * 100:.1f}% dari {len(df)} wilayah" if len(df) else "-"
        z_cards.append({
            "label": ZONE_LABELS_ID[zona].split(" (")[0],
            "value": f"{n}",
            "sub": pct,
            "sub_color": icolor,
            "accent": accent,
            "icon_bg": ibg,
            "icon_color": icolor,
            "icon": icon_k,
        })
    render_stat_grid(z_cards)

    # Metrik gender & tren pengangguran
    sub_g = df.dropna(subset=["tpt_laki_laki", "tpt_perempuan"])
    if len(sub_g):
        gap = sub_g["tpt_perempuan"] - sub_g["tpt_laki_laki"]
        top_gap = sub_g.loc[gap.abs().idxmax()]
        render_stat_grid([
            {
                "label": "Rata-rata TPT Laki-Laki",
                "value": f"{float(sub_g['tpt_laki_laki'].mean()):.2f}%",
                "sub": "Kab/Kota BPS 2025",
                "accent": "#153B65",
                "icon_bg": "#EAF2FA",
                "icon_color": "#153B65",
                "icon": "users",
                "spark": "bars",
                "spark_color": "#1D5488",
            },
            {
                "label": "Rata-rata TPT Perempuan",
                "value": f"{float(sub_g['tpt_perempuan'].mean()):.2f}%",
                "sub": "Kab/Kota BPS 2025",
                "accent": "#2879B9",
                "icon_bg": "#EAF2FA",
                "icon_color": "#2879B9",
                "icon": "users",
                "spark": "bars",
                "spark_color": "#55A9DC",
            },
            {
                "label": "Kesenjangan Gender Terbesar",
                "value": f"{float(gap.abs().max()):.2f} poin",
                "sub": str(top_gap["kabupaten_kota"])[:28],
                "accent": "#55A9DC",
                "icon_bg": "#EAF2FA",
                "icon_color": "#1D5488",
                "icon": "chart",
                "spark": "line",
                "spark_color": "#2879B9",
            },
        ])
    else:
        st.caption("Data gender belum tersedia.")

    ind_status = ctx.indicator_status
    if ind_status and ind_status.tersedia:
        st.caption(
            f"Indikator BPS tambahan tersedia: {', '.join(ind_status.indikator_tersedia[:6])}"
            f"{'…' if len(ind_status.indikator_tersedia) > 6 else ''} "
            f"({ind_status.jumlah_baris} baris, diimpor {str((ind_status.metadata or {}).get('waktu_impor', '-'))[:10]})."
        )
    else:
        st.caption(
            "Indikator tambahan (TPAK, pendidikan, kemiskinan, lapangan pekerjaan) belum diimpor — "
            "impor melalui halaman **Analisis**."
        )


def _data_sources_section(ctx: AppContext) -> None:
    render_section_header(
        "2. Sumber Data & Dokumentasi",
        "Inventaris dataset resmi yang digunakan dalam pemetaan dan klasterisasi SIPERAN.",
        badge="Provenance",
    )
    meta = ctx.bundle.metadata or {}
    ind_meta = (ctx.indicator_status.metadata or {}) if ctx.indicator_status else {}
    ind_tersedia = bool(ctx.indicator_status and ctx.indicator_status.tersedia)
    rows = [
        {"Dataset": "TPT Provinsi & Kab/Kota", "Sumber": "Badan Pusat Statistik (BPS)",
         "Periode": f"{ctx.label_periode_prov} (provinsi); {tahun_label_kabkota(ctx.bundle)} (kab/kota)",
         "Status": str(meta.get("sumber_data", "CSV cadangan"))},
        {"Dataset": "Indikator Tambahan (TPAK, Pendidikan, Kemiskinan, Lapangan Pekerjaan)",
         "Sumber": str(ind_meta.get("sumber", "Belum diimpor")),
         "Periode": str(ind_meta.get("periode_referensi", "-")),
         "Status": "Tersedia" if ind_tersedia else "Belum tersedia — impor manual"},
        {"Dataset": "Batas Wilayah", "Sumber": "BIG via GeoJson-Indonesia-38-Provinsi (MIT)",
         "Periode": "-", "Status": "Statis"},
    ]
    render_styled_table(pd.DataFrame(rows))
    st.markdown(
        """
**Referensi sumber resmi:**
- BPS — Tingkat Pengangguran Terbuka menurut Jenis Kelamin dan Kabupaten/Kota:
  `bps.go.id/id/statistics-table/2/MjgyNCMy/...`
- BPS — Sakernas (TPAK, penduduk bekerja/menganggur, lapangan pekerjaan) dan
  Susenas (kemiskinan, pendidikan): `bps.go.id` → publikasi per tahun

**Prosedur impor indikator tambahan:** halaman **Analisis** → unduh template
CSV → isi data resmi → unggah berkas. Sistem memvalidasi nama wilayah terhadap
kanon BPS, menggabungkan duplikat, dan mencatat sumber/periode/waktu impor di
`data/indicators/metadata.json`.
"""
    )


def _export_section(ctx: AppContext) -> None:
    render_section_header(
        "3. Ekspor Laporan (PDF & CSV)",
        "Unduh hasil klasterisasi wilayah beserta ringkasan statistik dan rekomendasi kebijakan.",
        badge="Ekspor Dokumen",
    )
    c1, c2 = st.columns(2)
    tahun_kab = tahun_label_kabkota(ctx.bundle)

    with c1:
        st.markdown(
            f'<div class="gis-card">'
            f'<div class="gis-card-title">Tingkat Provinsi ({html_lib.escape(ctx.label_periode_prov)})</div>'
            f'<div class="gis-card-sub">Mencakup {len(ctx.df_prov)} provinsi dengan status zona, metrik TPT 2026, data gender 2025, dan rekomendasi.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        pdf = generate_pdf_report_bytes(
            df_clustered=ctx.df_prov,
            summary=ctx.summary_prov,
            tingkat_wilayah="Provinsi",
            nama_kolom_wilayah="provinsi",
            kolom_tpt=ctx.kolom_prov_tpt,
            tahun_data=int(m.group(0)) if (m := re.search(r"(19|20)\d{2}", ctx.label_periode_prov)) else 2026,
            metadata_bps=ctx.bundle.metadata,
        )
        if st.download_button("Unduh PDF Provinsi", data=pdf, file_name="siperan_provinsi.pdf",
                              mime="application/pdf", width="stretch"):
            ctx.audit.record("EKSPOR_LAPORAN", "Unduh PDF provinsi", aktor="Pengguna")
        if st.download_button("Unduh CSV Provinsi", data=export_dataframe_to_csv_bytes(ctx.df_prov),
                              file_name="siperan_provinsi.csv", mime="text/csv", width="stretch"):
            ctx.audit.record("EKSPOR_LAPORAN", "Unduh CSV provinsi", aktor="Pengguna")

    with c2:
        st.markdown(
            f'<div class="gis-card">'
            f'<div class="gis-card-title">Tingkat Kabupaten/Kota ({html_lib.escape(tahun_kab)})</div>'
            f'<div class="gis-card-sub">Mencakup {len(ctx.df_kab)} kabupaten/kota dengan nilai TPT total, rincian gender, dan hasil klaster K-Means.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        pdf2 = generate_pdf_report_bytes(
            df_clustered=ctx.df_kab,
            summary=ctx.summary_kab,
            tingkat_wilayah="Kabupaten/Kota",
            nama_kolom_wilayah="kabupaten_kota",
            kolom_tpt="tpt_total",
            tahun_data=int(tahun_kab),
            metadata_bps=ctx.bundle.metadata,
        )
        if st.download_button("Unduh PDF Kabupaten/Kota", data=pdf2, file_name="siperan_kabkota.pdf",
                              mime="application/pdf", width="stretch"):
            ctx.audit.record("EKSPOR_LAPORAN", "Unduh PDF kab/kota", aktor="Pengguna")
        if st.download_button("Unduh CSV Kabupaten/Kota", data=export_dataframe_to_csv_bytes(ctx.df_kab),
                              file_name="siperan_kabkota.csv", mime="text/csv", width="stretch"):
            ctx.audit.record("EKSPOR_LAPORAN", "Unduh CSV kab/kota", aktor="Pengguna")


def _metadata_section(ctx: AppContext) -> None:
    render_section_header(
        "4. Metadata & Sumber Data",
        "Parameter teknis pemuatan dataset BPS yang sedang berjalan.",
    )
    meta = ctx.bundle.metadata or {}
    rows = [
        {"Parameter": "Sumber Data", "Keterangan": str(meta.get("sumber", "-"))},
        {"Parameter": "Mode", "Keterangan": str(meta.get("sumber_data", "CSV cadangan (data/raw)"))},
        {"Parameter": "Waktu Snapshot", "Keterangan": str(meta.get("waktu_snapshot") or "-")},
        {"Parameter": "Tahun Data Provinsi", "Keterangan": ctx.label_periode_prov},
        {"Parameter": "Tahun Data Kab/Kota", "Keterangan": tahun_label_kabkota(ctx.bundle)},
        {"Parameter": "Jumlah Wilayah", "Keterangan": f"{meta.get('jumlah_provinsi', '-')} provinsi, {meta.get('jumlah_kabkota', '-')} kab/kota"},
        {"Parameter": "Catatan Pembersihan", "Keterangan": str(meta.get("catatan_pembersihan", "-"))},
    ]
    render_styled_table(pd.DataFrame(rows))


def _methodology_section(ctx: AppContext) -> None:
    render_section_header(
        "5. Metodologi",
        "Rancangan data, fitur multivariat, algoritma klasterisasi K-Means, dan penggabungan batas geografis.",
        badge="K-Means k=3",
    )
    st.markdown(
        """
**a. Data.** Indikator utama adalah *Tingkat Pengangguran Terbuka (TPT)* dari
Badan Pusat Statistik (BPS), mencakup TPT total, TPT laki-laki, dan TPT
perempuan per provinsi dan kabupaten/kota. Indikator tambahan (TPAK, tingkat
kemiskinan, pendidikan, lapangan pekerjaan, penduduk bekerja/menganggur) dapat
diimpor manual dari publikasi resmi BPS (Sakernas/Susenas) melalui halaman
**Analisis** — ketersediaan, cakupan wilayah, dan periode tiap indikator dicatat
pada metadata impor dan tidak dicampur dengan periode yang berbeda tanpa label.
Istilah "zona" pada aplikasi ini adalah *Zona Kerentanan Pengangguran*.

**b. Fitur klasterisasi (minimal 2 variabel).** Untuk kabupaten/kota: TPT total, TPT
laki-laki, TPT perempuan, dan selisih gender (2025). Untuk provinsi: TPT periode terpilih
(Februari/Agustus 2026), TPT laki-laki & perempuan 2025, selisih gender, dan perubahan TPT
Februari→Agustus 2026.

**c. Algoritma.** `StandardScaler` menormalkan seluruh fitur (rata-rata 0, simpangan baku 1),
lalu **K-Means (k=3, random_state=42)** dikelompokkan. Klaster diurutkan berdasarkan rata-rata
centroid ternormalisasi: terendah = Zona Kerentanan Pengangguran Rendah (Green),
tengah = Sedang (Yellow), tertinggi = Tinggi (Red). Kualitas dievaluasi dengan
*Elbow Method* (inertia), *silhouette score*, dan perbandingan jumlah klaster
(tersedia di halaman **Analisis**). Karakteristik tiap zona dijelaskan melalui
rata-rata fitur per klaster dan alasan penempatan per wilayah.

**d. Metode tunggal.** SIPERAN hanya menggunakan **K-Means Multi-Fitur**
(`StandardScaler` + k=3, `random_state=42`) untuk seluruh tingkat wilayah;
tidak tersedia metode pembanding lain. Kualitas klaster dievaluasi dengan
*Elbow Method* (inertia) dan *silhouette score* (tersedia di halaman **Analisis**).

**e. Peta.** Batas wilayah bersumber dari BIG (geoservice.big.go.id) melalui repositori
*GeoJson-Indonesia-38-Provinsi* (lisensi MIT, © Ardian Saputra Hasibuan 2024 — lihat
`data/geo/LICENSE`). Penggabungan data↔batas dilakukan lewat nama provinsi dan pasangan
(provinsi, nama kab/kota) dengan tabel alias ejaan; kode provinsi tidak dipakai karena
`KODE_PROV` tidak unik untuk wilayah Papua.
"""
    )


def _match_stats_section(ctx: AppContext) -> None:
    render_section_header(
        "6. Kecocokan Wilayah ke Peta",
        "Statistik keberhasilan pencocokan antara data BPS dan poligon batas wilayah BIG.",
    )
    ps = ctx.prov_match_stats or {}
    ks = ctx.kab_match_stats or {}
    rows = [
        {"Tingkat": "Provinsi", "Tercocok": f"{ps.get('matched', 0)}/{ps.get('total', 0)}",
         "Persentase": f"{ps.get('pct', 0)}%", "Fitur GeoJSON": ps.get("geo_features", 0)},
        {"Tingkat": "Kabupaten/Kota", "Tercocok": f"{ks.get('matched', 0)}/{ks.get('total', 0)}",
         "Persentase": f"{ks.get('pct', 0)}%", "Fitur GeoJSON": ks.get("geo_features", 0)},
    ]
    render_styled_table(pd.DataFrame(rows), right_align_cols={"Persentase", "Fitur GeoJSON"})

    un = ks.get("unmatched_names") or []
    if un:
        with st.expander(f"Wilayah tanpa bentuk peta / tidak tercocok ({len(un)})"):
            st.write(
                "Wilayah berikut tetap muncul pada tabel dan kartu detail, tetapi tidak punya "
                "bentuk di peta (entri BIG tanpa geometri atau nama gabungan BPS):"
            )
            st.write(", ".join(un))


def _limitations_section() -> None:
    render_section_header(
        "7. Keterbatasan",
        "Batasan metodologis dan cakupan data untuk transparansi interpretasi hasil.",
    )
    st.markdown(
        """
- TPT adalah indikator utama; data TPAK, pendidikan, kemiskinan, dan lapangan
  pekerjaan bersifat opsional dan bergantung pada impor manual — ketersediaan,
  cakupan wilayah, dan periode dapat berbeda antar sumber.
- Korelasi antara TPT dan indikator tambahan bersifat observasional dan TIDAK
  membuktikan hubungan sebab-akibat.
- `tpak`, `jumlah_penduduk`, dan indikator turunan hanya tersedia bila diimpor
  melalui halaman **Analisis**; kolom yang belum tersedia ditampilkan kosong,
  bukan diisi nilai rekaan.
- Data provinsi (periode 2026) dan kabupaten/kota (2025) berasal dari tahun terbit yang
  berbeda; perbandingan lintas tingkat bersifat indikatif.
- Sekitar 9 wilayah kecil tidak memiliki bentuk batas di berkas BIG sehingga tampil
  "peta tidak tersedia" (tetap ada pada tabel).
- Apabila `BPS_API_KEY` kosong atau `data/bps_api_config.json` belum diisi, aplikasi
  otomatis memakai CSV cadangan `data/raw/`.
- Metode K-Means sensitif terhadap komposisi fitur; hasil dapat berubah bila periode atau
  kombinasi fitur diubah.
"""
    )


def render_report_page(ctx: AppContext) -> None:
    _dashboard_section(ctx)
    st.divider()
    _data_sources_section(ctx)
    st.divider()
    _export_section(ctx)
    st.divider()
    _metadata_section(ctx)
    st.divider()
    _methodology_section(ctx)
    st.divider()
    _match_stats_section(ctx)
    st.divider()
    _limitations_section()
    st.caption(
        "**Sumber data:** Badan Pusat Statistik (BPS) — Tingkat Pengangguran Terbuka. "
        "**Batas wilayah:** BIG (geoservice.big.go.id) via repositori GeoJson-Indonesia-38-Provinsi "
        "(lisensi MIT, © Ardian Saputra Hasibuan 2024). "
        "Layanan ini menggunakan API Badan Pusat Statistik (BPS) bila tersedia."
    )
