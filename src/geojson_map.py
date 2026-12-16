"""Modul penggabungan data klasterisasi dengan batas wilayah GeoJSON (BIG).

Sumber berkas (lisensi MIT, lihat ``data/geo/LICENSE``):
- ``data/geo/Provinsi/38 Provinsi Indonesia - Provinsi.json``
- ``data/geo/Kabupaten/38 Provinsi Indonesia - Kabupaten.json``

Catatan penting:
- Kolom ``NAMOBJ`` pada berkas kab/kota adalah nama DESA — diabaikan.
- Entri tanpa geometri atau tanpa nama kab/kota dibuang.
- Kode provinsi ``KODE_PROV`` tidak unik untuk Papua (91/92 dipakai bersama),
  sehingga penggabungan dilakukan lewat NAMA provinsi yang dinormalisasi.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

PROVINSI_GEOJSON = "data/geo/Provinsi/38 Provinsi Indonesia - Provinsi.json"
KABKOTA_GEOJSON = "data/geo/Kabupaten/38 Provinsi Indonesia - Kabupaten.json"

# Label wilayah yang tidak memiliki bentuk pada peta.
NO_GEOMETRY_LABEL = "Tanpa Bentuk Peta"


def _norm(s: Any) -> str:
    """Normalisasi nama: huruf besar, hanya huruf/angka."""
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


# Nama provinsi GeoJSON (title case) -> nama kanonik BPS (UPPERCASE).
# Kunci = hasil _norm() dari nama GeoJSON; nilai = provinsi kanonik BPS.
_GEO_PROV_TO_BPS: dict[str, str] = {
    "DAERAHISTIMEWAYOGYAKARTA": "DI YOGYAKARTA",
    "DKIJAKARTA": "DKI JAKARTA",
    "KEPULAUANBANGKABELITUNG": "KEP. BANGKA BELITUNG",
    "KEPULAUANRIAU": "KEPULAUAN RIAU",
}

# Varian ejaan nama provinsi BPS -> kunci kanonik _norm().
_BPS_PROV_VARIANTS: dict[str, str] = {
    _norm("KEP. BANGKA BELITUNG"): "KEPBANGKABELITUNG",
    _norm("KEPULAUAN BANGKA BELITUNG"): "KEPBANGKABELITUNG",
    _norm("KEP. RIAU"): "KEPULAUANRIAU",
    _norm("KEPULAUAN RIAU"): "KEPULAUANRIAU",
    _norm("D I YOGYAKARTA"): "DIYOGYAKARTA",
    _norm("DI YOGYAKARTA"): "DIYOGYAKARTA",
    _norm("D.I. YOGYAKARTA"): "DIYOGYAKARTA",
    _norm("DAERAH ISTIMEWA YOGYAKARTA"): "DIYOGYAKARTA",
    _norm("DKI JAKARTA"): "DKIJAKARTA",
}

# Kunci kanonik provinsi -> nama kanonik BPS untuk kolom data.
_CANON_KEY_TO_BPS: dict[str, str] = {
    "ACEH": "ACEH",
    "SUMATERAUTARA": "SUMATERA UTARA",
    "SUMATERABARAT": "SUMATERA BARAT",
    "RIAU": "RIAU",
    "JAMBI": "JAMBI",
    "SUMATERASELATAN": "SUMATERA SELATAN",
    "BENGKULU": "BENGKULU",
    "LAMPUNG": "LAMPUNG",
    "KEPBANGKABELITUNG": "KEP. BANGKA BELITUNG",
    "KEPULAUANRIAU": "KEPULAUAN RIAU",
    "DKIJAKARTA": "DKI JAKARTA",
    "JAWABARAT": "JAWA BARAT",
    "JAWATENGAH": "JAWA TENGAH",
    "DIYOGYAKARTA": "DI YOGYAKARTA",
    "JAWATIMUR": "JAWA TIMUR",
    "BANTEN": "BANTEN",
    "BALI": "BALI",
    "NUSATENGGARABARAT": "NUSA TENGGARA BARAT",
    "NUSATENGGARATIMUR": "NUSA TENGGARA TIMUR",
    "KALIMANTANBARAT": "KALIMANTAN BARAT",
    "KALIMANTANTENGAH": "KALIMANTAN TENGAH",
    "KALIMANTANSELATAN": "KALIMANTAN SELATAN",
    "KALIMANTANTIMUR": "KALIMANTAN TIMUR",
    "KALIMANTANUTARA": "KALIMANTAN UTARA",
    "SULAWESIUTARA": "SULAWESI UTARA",
    "SULAWESITENGAH": "SULAWESI TENGAH",
    "SULAWESISELATAN": "SULAWESI SELATAN",
    "SULAWESITENGGARA": "SULAWESI TENGGARA",
    "GORONTALO": "GORONTALO",
    "SULAWESIBARAT": "SULAWESI BARAT",
    "MALUKU": "MALUKU",
    "MALUKUUTARA": "MALUKU UTARA",
    "PAPUABARAT": "PAPUA BARAT",
    "PAPUABARATDAYA": "PAPUA BARAT DAYA",
    "PAPUA": "PAPUA",
    "PAPUASELATAN": "PAPUA SELATAN",
    "PAPUATENGAH": "PAPUA TENGAH",
    "PAPUAPEGUNUNGAN": "PAPUA PEGUNUNGAN",
}


def canon_province_key(name: Any) -> str:
    """Mengembalikan kunci kanonik provinsi (tanpa spasi) dari nama apa pun."""
    n = _norm(name)
    if n in _CANON_KEY_TO_BPS:
        return n
    if n in _GEO_PROV_TO_BPS:
        return _norm(_GEO_PROV_TO_BPS[n])
    variant = _BPS_PROV_VARIANTS.get(n)
    if variant:
        return variant
    return n


def canon_province_name(name: Any) -> str:
    """Nama provinsi kanonik BPS (UPPERCASE) dari nama GeoJSON atau BPS."""
    return _CANON_KEY_TO_BPS.get(canon_province_key(name), str(name).strip().upper())


# Alias nama kab/kota: (kunci_provinsi_kanonik, _norm(nama_BPS)) -> WADMKK GeoJSON.
# Hanya untuk kasus yang TIDAK cocok setelah normalisasi; ejaan yang hanya
# berbeda spasi/tanda baca sudah otomatis cocok berkat _norm().
KAB_NAME_ALIASES: dict[tuple[str, str], str] = {
    ("SUMATERAUTARA", _norm("Toba Samosir / Toba")): "Toba",
    ("DKIJAKARTA", _norm("Kep. Seribu")): "Administrasi Kepulauan Seribu",
    ("DKIJAKARTA", _norm("Kota Jakarta Selatan")): "Kota Administrasi Jakarta Selatan",
    ("DKIJAKARTA", _norm("Kota Jakarta Timur")): "Kota Administrasi Jakarta Timur",
    ("DKIJAKARTA", _norm("Kota Jakarta Pusat")): "Kota Administrasi Jakarta Pusat",
    ("DKIJAKARTA", _norm("Kota Jakarta Barat")): "Kota Administrasi Jakarta Barat",
    ("DKIJAKARTA", _norm("Kota Jakarta Utara")): "Kota Administrasi Jakarta Utara",
    ("SULAWESIUTARA", _norm("Siau Tagulandang Biaro")): "Kepulauan Siau Tagulandang Biaro",
    ("SULAWESISELATAN", _norm("Pangkajene dan Kepulauan")): "Pangkajene Kepulauan",
    ("SULAWESISELATAN", _norm("Kota Makasar")): "Kota Makassar",
    ("MALUKU", _norm("Maluku Tenggara Barat / Kepulauan Tanimbar")): "Kepulauan Tanimbar",
}


def _resolve_geojson_path(base_dir: Path, relative: str) -> Path:
    path = base_dir / relative
    if not path.exists():
        raise FileNotFoundError(f"Berkas GeoJSON tidak ditemukan: {path}")
    return path


def _polygons_from_geometry(geom: dict[str, Any]) -> list[list[Any]]:
    """Mengembalikan daftar polygon (masing-masing list ring) dari geometri."""
    if not isinstance(geom, dict):
        return []
    gtype = geom.get("type")
    coords = geom.get("coordinates")
    if gtype == "Polygon" and isinstance(coords, list):
        return [coords]
    if gtype == "MultiPolygon" and isinstance(coords, list):
        return [poly for poly in coords if isinstance(poly, list)]
    if gtype == "GeometryCollection":
        out: list[list[Any]] = []
        for part in geom.get("geometries", []) or []:
            out.extend(_polygons_from_geometry(part))
        return out
    return []


def _round_coords(obj: Any, digits: int = 3) -> Any:
    """Membulatkan koordinat untuk memperkecil ukuran GeoJSON (performa peta)."""
    if isinstance(obj, (int, float)):
        return round(float(obj), digits)
    if isinstance(obj, list):
        return [_round_coords(v, digits) for v in obj]
    return obj


def _load_features(base_dir: Path, relative: str) -> list[dict[str, Any]]:
    path = _resolve_geojson_path(base_dir, relative)
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("features", [])


def _centroid_of_feature(feat: dict[str, Any]) -> tuple[float, float] | None:
    """Perkiraan centroid (lat, lon) fitur untuk penempatan label peta.

    Rata-rata simpul ring terluar dari polygon terbesar — cukup akurat untuk
    label choropleth dan jauh lebih ringan daripada centroid sejati.
    """
    polygons = _polygons_from_geometry(feat.get("geometry"))
    if not polygons:
        return None
    # Pilih polygon dengan jumlah simpul terbanyak (daratan utama).
    best = max(polygons, key=lambda poly: len(poly[0]) if poly else 0)
    ring = best[0] if best else []
    pts = [(float(c[1]), float(c[0])) for c in ring if isinstance(c, (list, tuple)) and len(c) >= 2]
    if not pts:
        return None
    lat = sum(p[0] for p in pts) / len(pts)
    lon = sum(p[1] for p in pts) / len(pts)
    return lat, lon


def _feature_centroids(features: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """Peta feature_id -> (lat, lon) centroid untuk semua fitur."""
    out: dict[str, tuple[float, float]] = {}
    for feat in features:
        props = feat.get("properties") or {}
        fid = props.get("id") or feat.get("id")
        if not fid:
            continue
        c = _centroid_of_feature(feat)
        if c is not None:
            out[str(fid)] = c
    return out


def _merge_feature_group(features: list[dict[str, Any]], feature_id: str, props: dict[str, Any]) -> dict[str, Any]:
    """Menggabungkan beberapa feature menjadi satu MultiPolygon."""
    polygons: list[Any] = []
    for feat in features:
        polygons.extend(_polygons_from_geometry(feat.get("geometry")))
    merged_props = {"id": feature_id, **props}
    return {
        "type": "Feature",
        # Plotly.js mencocokkan `locations` dengan anggota `id` top-level
        # (bukan properties.id), jadi keduanya diisi.
        "id": feature_id,
        "properties": merged_props,
        "geometry": {"type": "MultiPolygon", "coordinates": _round_coords(polygons)},
    }


def build_province_map(base_dir: str | Path) -> dict[str, Any]:
    """Membangun GeoJSON provinsi yang sudah digabung per nama kanonik.

    Mengembalikan dict: ``geojson`` (FeatureCollection), ``meta`` (DataFrame
    id/nama/kode), ``id_to_name``.
    """
    root = Path(base_dir)
    features = _load_features(root, PROVINSI_GEOJSON)
    groups: dict[str, list[dict[str, Any]]] = {}
    meta_rows: list[dict[str, Any]] = []
    for feat in features:
        props = feat.get("properties") or {}
        nama_geo = str(props.get("PROVINSI") or "").strip()
        if not nama_geo:
            continue
        key = canon_province_key(nama_geo)
        groups.setdefault(key, []).append(feat)
        meta_rows.append(
            {
                "map_id": key,
                "nama_peta": nama_geo,
                "provinsi_bps": canon_province_name(nama_geo),
                "kode_geo": props.get("KODE_PROV"),
            }
        )
    out_features = [
        _merge_feature_group(
            groups[key],
            feature_id=key,
            props={"nama": canon_province_name(next(iter(groups[key]))["properties"]["PROVINSI"]), "level": "provinsi"},
        )
        for key in sorted(groups)
    ]
    meta = pd.DataFrame(meta_rows).drop_duplicates("map_id")
    return {
        "geojson": {"type": "FeatureCollection", "features": out_features},
        "meta": meta,
        "id_to_name": dict(zip(meta["map_id"], meta["provinsi_bps"])),
        "centroids": _feature_centroids(out_features),
    }


def build_kabkota_map(base_dir: str | Path) -> dict[str, Any]:
    """Membangun GeoJSON kab/kota yang sudah digabung per (provinsi, nama).

    Entri tanpa geometri atau tanpa ``WADMKK`` dibuang.
    """
    root = Path(base_dir)
    features = _load_features(root, KABKOTA_GEOJSON)
    groups: dict[str, list[dict[str, Any]]] = {}
    meta_rows: list[dict[str, Any]] = []
    for feat in features:
        props = feat.get("properties") or {}
        wadmkk = str(props.get("WADMKK") or "").strip()
        wadmpr = str(props.get("WADMPR") or "").strip()
        if not wadmkk or not wadmpr or not _polygons_from_geometry(feat.get("geometry")):
            continue
        prov_key = canon_province_key(wadmpr)
        kab_key = _norm(wadmkk)
        map_id = f"{prov_key}|{kab_key}"
        groups.setdefault(map_id, []).append(feat)
        meta_rows.append(
            {
                "map_id": map_id,
                "nama_peta": wadmkk,
                "provinsi_peta": canon_province_name(wadmpr),
                "provinsi_key": prov_key,
                "kode_kdpka": props.get("KDPKAB"),
            }
        )
    out_features = [
        _merge_feature_group(
            groups[key],
            feature_id=key,
            props={
                "nama": next(iter(groups[key]))["properties"].get("WADMKK", ""),
                "provinsi": next(iter(groups[key]))["properties"].get("WADMPR", ""),
                "level": "kabkota",
            },
        )
        for key in sorted(groups)
    ]
    meta = pd.DataFrame(meta_rows).drop_duplicates("map_id")
    return {
        "geojson": {"type": "FeatureCollection", "features": out_features},
        "meta": meta,
        "id_to_name": dict(zip(meta["map_id"], meta["nama_peta"])),
        "centroids": _feature_centroids(out_features),
    }


def kab_map_id(provinsi: Any, nama_kabkota: Any) -> str | None:
    """Kunci peta untuk baris data BPS kab/kota (dengan alias nama)."""
    prov_key = canon_province_key(provinsi)
    name_key = _norm(nama_kabkota)
    alias = KAB_NAME_ALIASES.get((prov_key, name_key))
    target = _norm(alias) if alias else name_key
    return f"{prov_key}|{target}"


def match_kabkota_to_map(
    df_kab: pd.DataFrame,
    kab_map: dict[str, Any],
) -> tuple[pd.DataFrame, list[str], dict[str, Any]]:
    """Menandai baris data BPS kab/kota dengan ``map_id`` yang cocok.

    Mengembalikan (df_dengan_map_id, daftar nama tak tercocok, statistik).
    """
    valid_ids = set(kab_map["meta"]["map_id"])
    ids = [kab_map_id(p, n) for p, n in zip(df_kab["provinsi"], df_kab["kabupaten_kota"])]
    df = df_kab.copy()
    df["map_id"] = [i if i in valid_ids else None for i in ids]
    unmatched = sorted(
        df.loc[df["map_id"].isna(), "kabupaten_kota"].astype(str).unique().tolist()
    )
    matched = int(df["map_id"].notna().sum())
    total = int(len(df))
    stats = {
        "total": total,
        "matched": matched,
        "unmatched": total - matched,
        "pct": round(matched / total * 100, 1) if total else 0.0,
        "unmatched_names": unmatched,
        "geo_features": int(len(kab_map["meta"])),
    }
    return df, unmatched, stats


def match_provinsi_to_map(
    df_prov: pd.DataFrame,
    prov_map: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Menandai baris data provinsi dengan ``map_id`` kanonik."""
    valid_ids = set(prov_map["meta"]["map_id"])
    df = df_prov.copy()
    df["map_id"] = df["provinsi"].map(lambda p: canon_province_key(p) if canon_province_key(p) in valid_ids else None)
    matched = int(df["map_id"].notna().sum())
    total = int(len(df))
    stats = {
        "total": total,
        "matched": matched,
        "unmatched": total - matched,
        "pct": round(matched / total * 100, 1) if total else 0.0,
        "unmatched_names": sorted(df.loc[df["map_id"].isna(), "provinsi"].astype(str).unique().tolist()),
        "geo_features": int(len(prov_map["meta"])),
    }
    return df, stats
