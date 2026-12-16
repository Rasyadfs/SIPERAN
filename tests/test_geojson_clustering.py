"""Pengujian penggabungan GeoJSON dan klasterisasi multi-fitur."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.clustering import (
    FEATURE_KABKOTA,
    GREEN_ZONE,
    RED_ZONE,
    YELLOW_ZONE,
    cluster_dataframe_multi,
)
from src.data_loader import load_bps_datasets
from src.geojson_map import (
    build_kabkota_map,
    build_province_map,
    canon_province_key,
    kab_map_id,
    match_kabkota_to_map,
    match_provinsi_to_map,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_canon_province_names() -> None:
    assert canon_province_key("Daerah Istimewa Yogyakarta") == "DIYOGYAKARTA"
    assert canon_province_key("DI YOGYAKARTA") == "DIYOGYAKARTA"
    assert canon_province_key("Kepulauan Bangka Belitung") == "KEPBANGKABELITUNG"
    assert canon_province_key("KEP. BANGKA BELITUNG") == "KEPBANGKABELITUNG"
    assert canon_province_key("Kepulauan Riau") == "KEPULAUANRIAU"
    assert canon_province_key("Jawa Barat") == "JAWABARAT"


def test_province_map_build_and_match() -> None:
    prov_map = build_province_map(PROJECT_ROOT)
    assert len(prov_map["meta"]) == 38
    bundle = load_bps_datasets(PROJECT_ROOT)
    df, stats = match_provinsi_to_map(bundle.provinsi_gabungan, prov_map)
    assert stats["pct"] == 100.0
    assert df["map_id"].notna().all()


def test_kabkota_map_excludes_no_geometry() -> None:
    kab_map = build_kabkota_map(PROJECT_ROOT)
    # 518 fitur mentah - 11 tanpa geometri = 507 pasangan unik
    assert len(kab_map["meta"]) == 507
    assert all("|" in mid for mid in kab_map["meta"]["map_id"])


def test_kabkota_match_rate_and_known_cases() -> None:
    bundle = load_bps_datasets(PROJECT_ROOT)
    kab_map = build_kabkota_map(PROJECT_ROOT)
    df, unmatched, stats = match_kabkota_to_map(bundle.kabkota_2025, kab_map)
    assert stats["pct"] >= 95.0
    # Kota Bekasi & Kabupaten Bekasi ("Bekasi") wajib punya map_id berbeda
    bekasi = df[df["kabupaten_kota"].str.contains("Bekasi")]
    assert set(bekasi["kabupaten_kota"]) == {"Kota Bekasi", "Bekasi"}
    assert bekasi["map_id"].notna().all()
    assert bekasi["map_id"].nunique() == 2
    # Wilayah tanpa geometri tetap tercatat sebagai tidak cocok
    assert "Kota Sibolga" in unmatched
    assert "Kota Tebing Tinggi" in unmatched


def test_alias_examples() -> None:
    # Alias DKI: nama BPS -> WADMKK GeoJSON ('Kota Administrasi ...')
    mid = kab_map_id("DKI JAKARTA", "Kota Jakarta Selatan")
    assert mid is not None and mid.startswith("DKIJAKARTA|")
    # Alias Sulsel: Kota Makasar -> Kota Makassar
    assert kab_map_id("SULAWESI SELATAN", "Kota Makasar") == kab_map_id("SULAWESI SELATAN", "Kota Makassar")
    # Tanpa alias tetap konsisten
    assert kab_map_id("JAWA BARAT", "Kota Bekasi") == "JAWABARAT|KOTABEKASI"


def test_multi_clustering_deterministic_and_ordered() -> None:
    bundle = load_bps_datasets(PROJECT_ROOT)
    df1, s1 = cluster_dataframe_multi(bundle.kabkota_2025, FEATURE_KABKOTA, "tpt_total")
    df2, s2 = cluster_dataframe_multi(bundle.kabkota_2025, FEATURE_KABKOTA, "tpt_total")
    pd.testing.assert_series_equal(df1["zona"], df2["zona"], check_names=False)
    assert s1.silhouette == s2.silhouette

    # Urutan zona: rata-rata TPT green < yellow < red
    means = df1.groupby("zona")["tpt_total"].mean()
    assert means[GREEN_ZONE] < means[YELLOW_ZONE] < means[RED_ZONE]
    assert {GREEN_ZONE, YELLOW_ZONE, RED_ZONE} <= set(df1["zona"].unique())
    assert s1.jumlah_total == 514


def test_multi_clustering_requires_two_features() -> None:
    bundle = load_bps_datasets(PROJECT_ROOT)
    with pytest.raises(ValueError):
        cluster_dataframe_multi(bundle.kabkota_2025, ["tpt_total"])


def test_multi_clustering_provinsi() -> None:
    bundle = load_bps_datasets(PROJECT_ROOT)
    feat = ["tpt_agustus_2026", "tpt_laki_laki_2025", "tpt_perempuan_2025", "selisih_gender_2025", "perubahan_2026"]
    df, s = cluster_dataframe_multi(bundle.provinsi_gabungan, feat, "tpt_agustus_2026")
    assert s.jumlah_total == 38
    assert s.silhouette > 0
    means = df.groupby("zona")["tpt_agustus_2026"].mean()
    assert means[GREEN_ZONE] < means[YELLOW_ZONE] < means[RED_ZONE]
    assert "alasan_zona" in df.columns
    assert s.centroid_table is not None
