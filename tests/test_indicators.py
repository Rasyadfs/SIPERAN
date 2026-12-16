"""Pengujian modul impor indikator BPS tambahan SIPERAN."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from src.data_loader import load_bps_datasets
from src.indicators import (
    IndicatorDataError,
    attach_indicator_to_kabkota,
    import_indicator_file,
    indicator_label,
    load_indicator_dataframe,
    load_indicator_status,
    validate_indicator_dataframe,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SAMPLE_CSV = """provinsi,kabupaten_kota,tahun,periode,indikator,kategori,nilai,satuan,sumber
JAWA BARAT,,2024,Tahunan,TPAK,,77.4,%,BPS Sakernas
JAWA BARAT,Kab. Bogor,2024,Tahunan,Tingkat Kemiskinan,,11.2,%,BPS Susenas
JAWA BARAT,,2024,Tahunan,Pendidikan,SMA/SMK,30.1,%,BPS Susenas
DKI JAKARTA,Kota Jakarta Selatan,2024,Tahunan,Tingkat Kemiskinan,,4.0,%,BPS Susenas
"""


def test_validate_indicator_dataframe() -> None:
    df = pd.read_csv(BytesIO(SAMPLE_CSV.encode("utf-8")))
    clean, stats = validate_indicator_dataframe(df)
    assert stats["jumlah_baris_valid"] == 4
    assert set(clean["slug"]) == {"tpak", "tingkat_kemiskinan", "pendidikan"}
    levels = set(clean["level"])
    assert "provinsi" in levels and "kabkota" in levels
    prov_row = clean[(clean["slug"] == "tpak")].iloc[0]
    assert prov_row["provinsi"] == "JAWA BARAT"
    assert prov_row["level"] == "provinsi"
    kab_rows = clean[clean["slug"] == "tingkat_kemiskinan"]
    jakarta_row = kab_rows[kab_rows["provinsi"] == "DKI JAKARTA"].iloc[0]
    assert "Jakarta" in jakarta_row["kabupaten_kota"]
    bogor_row = kab_rows[kab_rows["provinsi"] == "JAWA BARAT"].iloc[0]
    assert bogor_row["kabupaten_kota"] == "Kabupaten Bogor"


def test_validate_indicator_rejects_missing() -> None:
    bad = pd.DataFrame({"wilayah": ["X"], "angka": [1]})
    with pytest.raises(IndicatorDataError):
        validate_indicator_dataframe(bad)


def test_indicator_label() -> None:
    assert "TPAK" in indicator_label("tpak")
    assert "Kemiskinan" in indicator_label("tingkat_kemiskinan")


def test_import_and_attach_indicator(tmp_path: Path) -> None:
    path = tmp_path / "ind.csv"
    path.write_text(SAMPLE_CSV, encoding="utf-8")
    status = import_indicator_file(path, sumber="BPS Sakernas", base_dir=tmp_path)
    assert status.tersedia
    assert "tpak" in status.indikator_tersedia
    assert (tmp_path / "data" / "indicators" / "metadata.json").exists()

    ind = load_indicator_dataframe(tmp_path)
    assert not ind.empty
    st2 = load_indicator_status(tmp_path)
    assert st2.tersedia

    bundle = load_bps_datasets(PROJECT_ROOT)
    df_kab = bundle.kabkota_2025.copy()
    kemiskinan = attach_indicator_to_kabkota(df_kab, ind, "tingkat_kemiskinan")
    # Kab Bogor cocok via normalisasi "Kab. Bogor" -> "Kabupaten Bogor" vs BPS "Bogor".
    assert kemiskinan.notna().sum() >= 2  # Bogor (kab) + fallback provinsi utk lainnya
    tpak = attach_indicator_to_kabkota(df_kab, ind, "tpak")
    # Level provinsi hanya ada untuk JAWA BARAT -> fallback hanya untuk kab di JAWA BARAT.
    expected = int((df_kab["provinsi"] == "JAWA BARAT").sum())
    assert tpak.notna().sum() == expected


def test_indicator_status_empty(tmp_path: Path) -> None:
    status = load_indicator_status(tmp_path)
    assert not status.tersedia
