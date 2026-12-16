"""Modul ekspor laporan analisis SIPERAN ke format PDF dan CSV (FR-06, UC-05)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
from fpdf import FPDF

from src.clustering import ClusteringSummary, RED_ZONE, YELLOW_ZONE, GREEN_ZONE
from src.recommendations import DISCLAIMER_AKADEMIK, RECOMMENDATION_CATALOG

WIB = timezone(timedelta(hours=7))


def _safe_latin1(text: str) -> str:
    """Membersihkan karakter non-Latin1 agar aman dirender font standar FPDF."""
    replacements = {
        "—": "-",
        "–": "-",
        "≤": "<=",
        "≥": ">=",
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        "•": "-",
        "→": "->",
    }
    out = str(text)
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return out.encode("latin-1", errors="replace").decode("latin-1")


class _SiperanPDF(FPDF):
    def header(self) -> None:
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(20, 40, 80)
        self.cell(
            0,
            7,
            _safe_latin1("SIPERAN - Sistem Pemetaan Pengangguran"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_font("Helvetica", "", 9)
        self.set_text_color(90, 90, 90)
        self.cell(
            0,
            5,
            _safe_latin1("Laporan Ringkasan Klasterisasi Wilayah Berdasarkan Data Resmi TPT BPS"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.line(10, self.get_y() + 1, 200, self.get_y() + 1)
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(110, 110, 110)
        self.cell(
            0,
            8,
            _safe_latin1(f"Dokumen dihasilkan otomatis oleh SIPERAN | Halaman {self.page_no()}"),
            align="C",
        )


def export_dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Mengekspor DataFrame ke CSV UTF-8 dengan BOM agar rapi dibuka di Microsoft Excel."""
    return df.to_csv(index=False).encode("utf-8-sig")


def generate_pdf_report_bytes(
    df_clustered: pd.DataFrame,
    summary: ClusteringSummary,
    tingkat_wilayah: str,
    nama_kolom_wilayah: str,
    kolom_tpt: str,
    tahun_data: int,
    metadata_bps: dict[str, object],
) -> bytes:
    """Menghasilkan dokumen laporan analisis lengkap dalam format PDF (bytes)."""
    pdf = _SiperanPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    waktu_cetak = datetime.now(WIB).strftime("%d-%m-%Y %H:%M WIB")

    # 1. Informasi Umum
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 7, "1. Ringkasan Eksekutif & Metadata Dataset", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9.5)
    info_lines = [
        f"Waktu Pembuatan Laporan : {waktu_cetak}",
        f"Tingkat Wilayah Analisis: {tingkat_wilayah} (Tahun Data BPS: {tahun_data})",
        f"Metode Klasterisasi     : {summary.nama_metode}",
        f"Ambang Batas Zona       : Green <= {summary.ambang_hijau_maks:.2f}% | "
        f"Yellow {summary.ambang_hijau_maks + 0.01:.2f}% - {summary.ambang_kuning_maks:.2f}% | "
        f"Red > {summary.ambang_kuning_maks:.2f}%",
        f"Sumber Data Resmi       : {metadata_bps.get('sumber', 'BPS')} "
        f"({metadata_bps.get('file_provinsi_2026') if tahun_data == 2026 else metadata_bps.get('file_kabkota_2025')})",
    ]
    for line in info_lines:
        pdf.multi_cell(pdf.epw, 5.5, _safe_latin1(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # Catatan Akademik Box
    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(148, 163, 184)
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(51, 65, 85)
    pdf.multi_cell(pdf.epw, 5, _safe_latin1(DISCLAIMER_AKADEMIK), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # 2. Statistik Deskriptif & Distribusi Zona
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 7, "2. Statistik Deskriptif & Distribusi Zona Kerentanan", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9.5)
    pct_red = (summary.jumlah_red / summary.jumlah_total * 100) if summary.jumlah_total else 0.0
    pct_yel = (summary.jumlah_yellow / summary.jumlah_total * 100) if summary.jumlah_total else 0.0
    pct_grn = (summary.jumlah_green / summary.jumlah_total * 100) if summary.jumlah_total else 0.0
    stat_lines = [
        f"Total Wilayah Dianalisis : {summary.jumlah_total} wilayah",
        f"Red Zone (Tinggi)        : {summary.jumlah_red} wilayah ({pct_red:.1f}%)",
        f"Yellow Zone (Sedang)     : {summary.jumlah_yellow} wilayah ({pct_yel:.1f}%)",
        f"Green Zone (Rendah)      : {summary.jumlah_green} wilayah ({pct_grn:.1f}%)",
        f"Rata-rata TPT            : {summary.rata_rata:.2f}% | Median: {summary.median:.2f}% | "
        f"Rentang: {summary.minimum:.2f}% - {summary.maksimum:.2f}%",
    ]
    for line in stat_lines:
        pdf.cell(0, 5.5, _safe_latin1(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # 3. Daftar 15 Wilayah TPT Tertinggi (Prioritas Red Zone)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "3. Daftar 15 Wilayah dengan TPT Tertinggi (Prioritas Penanganan)", new_x="LMARGIN", new_y="NEXT")

    top15 = df_clustered.sort_values(by=kolom_tpt, ascending=False).head(15)

    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_fill_color(30, 41, 59)
    pdf.set_text_color(255, 255, 255)
    has_prov = "provinsi" in top15.columns and nama_kolom_wilayah != "provinsi"
    if has_prov:
        headers = [("No", 10), ("Kabupaten/Kota", 62), ("Provinsi", 52), ("TPT (%)", 24), ("Zona", 42)]
    else:
        headers = [("No", 12), ("Provinsi", 84), ("Pulau", 38), ("TPT (%)", 24), ("Zona", 32)]
    for title, width in headers:
        pdf.cell(width, 6.5, _safe_latin1(title), border=1, align="C", fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(15, 23, 42)
    for idx, (_, row) in enumerate(top15.iterrows(), start=1):
        fill = idx % 2 == 0
        pdf.set_fill_color(248, 250, 252)
        if has_prov:
            vals = [
                (str(idx), 10, "C"),
                (str(row[nama_kolom_wilayah])[:34], 62, "L"),
                (str(row["provinsi"])[:28], 52, "L"),
                (f"{float(row[kolom_tpt]):.2f}%", 24, "R"),
                (str(row["zona"]), 42, "C"),
            ]
        else:
            vals = [
                (str(idx), 12, "C"),
                (str(row[nama_kolom_wilayah])[:42], 84, "L"),
                (str(row.get("pulau", "-"))[:22], 38, "L"),
                (f"{float(row[kolom_tpt]):.2f}%", 24, "R"),
                (str(row["zona"]), 32, "C"),
            ]
        for text_val, width, align in vals:
            pdf.cell(width, 6, _safe_latin1(text_val), border=1, align=align, fill=fill)
        pdf.ln()

    pdf.ln(4)

    # 4. Rekomendasi Penanganan Berdasarkan Kategori Zona
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "4. Rekomendasi Penanganan Berdasarkan Kategori Zona", new_x="LMARGIN", new_y="NEXT")

    for zona_key in (RED_ZONE, YELLOW_ZONE, GREEN_ZONE):
        cat = RECOMMENDATION_CATALOG[zona_key]
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(0, 6, _safe_latin1(f"{zona_key} - {cat['tingkat_prioritas']}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(pdf.epw, 4.8, _safe_latin1(str(cat["ringkasan"])), new_x="LMARGIN", new_y="NEXT")
        for item in list(cat["pemerintah_daerah"])[:2]:
            pdf.multi_cell(pdf.epw, 4.5, _safe_latin1(f"  - [Pemda] {item}"), new_x="LMARGIN", new_y="NEXT")
        for item in list(cat.get("mitra_ketenagakerjaan", []))[:1]:
            pdf.multi_cell(pdf.epw, 4.5, _safe_latin1(f"  - [Mitra] {item}"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    return bytes(pdf.output())
