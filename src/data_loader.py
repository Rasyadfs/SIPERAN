"""Modul ingestion, pembersihan, dan normalisasi dataset resmi TPT BPS (FR-01)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.geo_data import PROVINCE_GEO

PROVINSI_FILENAME = "Tingkat Pengangguran Terbuka Menurut Provinsi, 2026 (1).csv"
KABKOTA_FILENAME = "Tingkat Pengangguran Terbuka menurut Jenis Kelamin dan Kabupaten_Kota , 2025.csv"

PROVINCE_ALIASES: dict[str, str] = {
    "KEP. RIAU": "KEPULAUAN RIAU",
    "KEPULAUAN RIAU": "KEPULAUAN RIAU",
    "D I YOGYAKARTA": "DI YOGYAKARTA",
    "DI YOGYAKARTA": "DI YOGYAKARTA",
    "D.I. YOGYAKARTA": "DI YOGYAKARTA",
    "KEP. BANGKA BELITUNG": "KEP. BANGKA BELITUNG",
    "KEPULAUAN BANGKA BELITUNG": "KEP. BANGKA BELITUNG",
}


def normalize_province_name(name: str) -> str:
    """Menyamakan penulisan nama provinsi antar-dataset BPS."""
    cleaned = " ".join(name.strip().upper().split())
    return PROVINCE_ALIASES.get(cleaned, cleaned)


def _to_float(value: str) -> float | None:
    text = value.strip().replace(",", ".")
    if text in ("", "-", "...", "N/A", "n/a"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _resolve_csv_path(base_dir: Path, filename: str) -> Path:
    candidates = [
        base_dir / "data" / "raw" / filename,
        base_dir / filename,
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        f"File dataset BPS '{filename}' tidak ditemukan di '{base_dir / 'data' / 'raw'}' maupun '{base_dir}'."
    )


@dataclass
class BPSDatasetBundle:
    """Bundel data bersih BPS Provinsi 2026 dan Kabupaten/Kota 2025."""

    provinsi_2026: pd.DataFrame
    nasional_2026: dict[str, float]
    provinsi_2025: pd.DataFrame
    kabkota_2025: pd.DataFrame
    nasional_2025: dict[str, float]
    provinsi_gabungan: pd.DataFrame
    metadata: dict[str, object]


def load_bps_datasets(base_dir: str | Path | None = None) -> BPSDatasetBundle:
    """Memuat, membersihkan, dan menggabungkan kedua file CSV resmi BPS."""
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent.parent
    prov_path = _resolve_csv_path(root, PROVINSI_FILENAME)
    kab_path = _resolve_csv_path(root, KABKOTA_FILENAME)

    # 1. Parsing Dataset Provinsi 2026
    prov_rows: list[dict[str, object]] = []
    nasional_2026: dict[str, float] = {}
    with prov_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        raw_prov = list(reader)

    for row in raw_prov[4:]:
        if not row or not row[0].strip():
            continue
        raw_name = row[0].strip()
        feb = _to_float(row[1]) if len(row) > 1 else None
        agu = _to_float(row[2]) if len(row) > 2 else None
        if raw_name.upper() == "INDONESIA":
            nasional_2026 = {
                "tpt_februari_2026": feb if feb is not None else 0.0,
                "tpt_agustus_2026": agu if agu is not None else 0.0,
            }
            continue
        if feb is None or agu is None:
            continue
        norm_name = normalize_province_name(raw_name)
        geo = PROVINCE_GEO.get(norm_name, {})
        prov_rows.append(
            {
                "provinsi": norm_name,
                "nama_asli_bps_2026": raw_name,
                "tpt_februari_2026": round(feb, 2),
                "tpt_agustus_2026": round(agu, 2),
                "perubahan_2026": round(agu - feb, 2),
                "tahun_data": 2026,
                "lat": geo.get("lat"),
                "lon": geo.get("lon"),
                "pulau": geo.get("pulau", "Lainnya"),
                "ibu_kota": geo.get("ibu_kota", "-"),
            }
        )

    df_prov_2026 = pd.DataFrame(prov_rows)

    # 2. Parsing Dataset Kabupaten/Kota & Provinsi menurut Jenis Kelamin 2025
    prov_2025_rows: list[dict[str, object]] = []
    kab_2025_ordered: dict[str, dict[str, object]] = {}
    nasional_2025: dict[str, float] = {}
    duplicate_dob_count = 0

    with kab_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        raw_kab = list(reader)

    current_province = ""
    for row in raw_kab[4:]:
        if not row or not row[0].strip():
            continue
        raw_name = row[0].strip()
        tpt_l = _to_float(row[1]) if len(row) > 1 else None
        tpt_p = _to_float(row[2]) if len(row) > 2 else None
        tpt_total = _to_float(row[3]) if len(row) > 3 else None

        if raw_name.upper() == "INDONESIA":
            nasional_2025 = {
                "tpt_laki_laki_2025": tpt_l if tpt_l is not None else 0.0,
                "tpt_perempuan_2025": tpt_p if tpt_p is not None else 0.0,
                "tpt_total_2025": tpt_total if tpt_total is not None else 0.0,
            }
            continue

        if tpt_l is None or tpt_p is None or tpt_total is None:
            continue

        is_province_row = raw_name == raw_name.upper() and any(ch.isalpha() for ch in raw_name)
        if is_province_row:
            current_province = normalize_province_name(raw_name)
            prov_2025_rows.append(
                {
                    "provinsi": current_province,
                    "tpt_laki_laki_2025": round(tpt_l, 2),
                    "tpt_perempuan_2025": round(tpt_p, 2),
                    "tpt_total_2025": round(tpt_total, 2),
                    "selisih_gender_2025": round(tpt_p - tpt_l, 2),
                    "tahun_data_gender": 2025,
                }
            )
        else:
            # Catatan BPS: 26 Kab/Kota DOB Papua muncul dua kali (di provinsi induk & provinsi DOB).
            # Entri terakhir merupakan pemetaan resmi pada provinsi DOB baru.
            key = raw_name.strip().lower()
            if key in kab_2025_ordered:
                duplicate_dob_count += 1
            tipe = "Kota" if raw_name.startswith("Kota ") else "Kabupaten"
            geo = PROVINCE_GEO.get(current_province, {})
            kab_2025_ordered[key] = {
                "kabupaten_kota": raw_name,
                "tipe_wilayah": tipe,
                "provinsi": current_province,
                "pulau": geo.get("pulau", "Lainnya"),
                "tpt_laki_laki": round(tpt_l, 2),
                "tpt_perempuan": round(tpt_p, 2),
                "tpt_total": round(tpt_total, 2),
                "selisih_gender": round(tpt_p - tpt_l, 2),
                "tahun_data": 2025,
            }

    df_prov_2025 = pd.DataFrame(prov_2025_rows)
    df_kab_2025 = pd.DataFrame(list(kab_2025_ordered.values()))

    # 3. Gabungkan Provinsi 2026 + Gender 2025 (dengan penanda tahun jelas sesuai RB-03)
    df_prov_merged = df_prov_2026.merge(df_prov_2025, on="provinsi", how="left")

    metadata = {
        "file_provinsi_2026": prov_path.name,
        "file_kabkota_2025": kab_path.name,
        "jumlah_provinsi": int(len(df_prov_2026)),
        "jumlah_kabkota": int(len(df_kab_2025)),
        "jumlah_duplikat_dob_dibersihkan": duplicate_dob_count,
        "tahun_provinsi_terbaru": 2026,
        "tahun_kabkota_gender": 2025,
        "sumber": "Badan Pusat Statistik (BPS)",
        "catatan_pembersihan": (
            f"Berhasil memuat {len(df_prov_2026)} provinsi (2026) dan {len(df_kab_2025)} "
            f"kabupaten/kota unik (2025). Sebanyak {duplicate_dob_count} entri ganda wilayah "
            "Daerah Otonomi Baru (DOB) Papua telah dideduplikasi ke provinsi resmi terbaru, "
            "serta nama provinsi lintas tahun (KEP. RIAU -> KEPULAUAN RIAU, D I YOGYAKARTA -> DI YOGYAKARTA) telah dinormalisasi."
        ),
    }

    return BPSDatasetBundle(
        provinsi_2026=df_prov_2026,
        nasional_2026=nasional_2026,
        provinsi_2025=df_prov_2025,
        kabkota_2025=df_kab_2025,
        nasional_2025=nasional_2025,
        provinsi_gabungan=df_prov_merged,
        metadata=metadata,
    )


def load_bps_datasets_auto(base_dir: str | Path | None = None) -> BPSDatasetBundle:
    """Memuat dataset BPS: utamakan WebAPI, fallback ke CSV ``data/raw/``.

    - Bila ``BPS_API_KEY`` tersedia DAN ``data/bps_api_config.json`` valid,
      data diambil dari WebAPI BPS (snapshot disimpan ke ``data/cache/``).
    - Pada kegagalan apa pun (key kosong, config belum ada, API error),
      sistem otomatis memakai CSV cadangan dan metadata mencatat sumbernya.
    """
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent.parent

    try:
        from src import bps_api

        bundle = bps_api.fetch_bps_bundle(root)
    except Exception:
        bundle = None

    if bundle is not None:
        return bundle

    bundle = load_bps_datasets(root)
    metadata = dict(bundle.metadata)
    metadata["sumber_data"] = "CSV cadangan (data/raw)"
    metadata["waktu_snapshot"] = None
    bundle.metadata = metadata
    return bundle
