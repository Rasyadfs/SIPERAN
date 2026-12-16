"""Modul integrasi indikator BPS tambahan SIPERAN (impor CSV/Excel resmi).

Indikator pendukung di luar TPT — misalnya TPAK, tingkat kemiskinan, populasi
menurut pendidikan, lapangan pekerjaan utama, penduduk bekerja/menganggur —
diimpor manual dari publikasi resmi BPS karena WebAPI BPS tidak selalu
menyediakan seluruh dimensinya per kabupaten/kota.

Format berkas (CSV/XLSX), format panjang (satu baris = satu nilai):

    provinsi,kabupaten_kota,tahun,periode,indikator,kategori,nilai,satuan,sumber
    JAWA BARAT,,2024,Tahunan,TPAK,,77.4,%,BPS Sakernas
    JAWA BARAT,Kab. Bogor,2024,Tahunan,Tingkat Kemiskinan,,11.2,%,BPS Susenas
    JAWA BARAT,,2024,Tahunan,Pendidikan,SMA/SMK,30.1,%,BPS Susenas

- ``kabupaten_kota`` boleh kosong -> data tingkat provinsi.
- ``kategori`` opsional untuk indikator multi-kategori (pendidikan, lapangan
  pekerjaan).
- Sistem memvalidasi nama wilayah (kanon BPS + normalisasi singkatan),
  mendeteksi duplikat, dan mencatat sumber/periode/waktu impor di
  ``data/indicators/metadata.json``.

Bila belum ada berkas yang diimpor, status = "belum tersedia"; aplikasi tidak
pernah mengisi angka rekaan.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.data_loader import normalize_province_name
from src.geojson_map import _norm, canon_province_key, canon_province_name

WIB = timezone(timedelta(hours=7))

INDICATOR_DIRNAME = "indicators"
DATA_FILENAME = "indikator_terpadu.csv"
METADATA_FILENAME = "metadata.json"

# Indikator yang didukung/dikenal (label tampilan + satuan umum yang diharapkan).
KNOWN_INDICATORS: dict[str, dict[str, str]] = {
    "tpak": {"label": "TPAK (Tingkat Partisipasi Angkatan Kerja)", "satuan": "%"},
    "kemiskinan": {"label": "Tingkat Kemiskinan", "satuan": "%"},
    "pendidikan": {"label": "Penduduk Menurut Pendidikan", "satuan": "%"},
    "lapangan_pekerjaan": {"label": "Lapangan Pekerjaan Utama", "satuan": "%"},
    "penduduk_bekerja": {"label": "Penduduk Bekerja", "satuan": "jiwa"},
    "penduduk_menganggur": {"label": "Penduduk Menganggur", "satuan": "jiwa"},
    "tingkat_pengangguran_terbuka": {"label": "TPT", "satuan": "%"},
}

COLUMN_ALIASES: dict[str, list[str]] = {
    "provinsi": ["provinsi", "nama_provinsi", "propinsi", "province"],
    "kabupaten_kota": [
        "kabupaten_kota", "kabkota", "nama_kabupaten_kota", "nama_kabkota",
        "kabupaten", "kota", "nama_wilayah", "wilayah",
    ],
    "tahun": ["tahun", "year"],
    "periode": ["periode", "bulan", "period"],
    "indikator": ["indikator", "indicator", "variabel", "variable", "nama_indikator"],
    "kategori": ["kategori", "category", "golongan", "jenjang", "lapangan"],
    "nilai": ["nilai", "value", "angka", "persentase", "jumlah", "total"],
    "satuan": ["satuan", "unit"],
    "sumber": ["sumber", "source"],
}


class IndicatorDataError(ValueError):
    """Kesalahan validasi data indikator yang diimpor."""


@dataclass
class IndicatorStatus:
    """Status ketersediaan indikator tambahan."""

    tersedia: bool
    path: Path | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    jumlah_baris: int = 0
    indikator_tersedia: list[str] = field(default_factory=list)
    pesan: str = ""


def _norm_col(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).strip().lower())


def _to_float(value: Any) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().replace(",", ".")
    if text in ("", "-", "...", "N/A", "n/a", "nan", "None"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def normalize_kabkota_name(name: Any) -> str:
    """Menormalkan singkatan umum nama kab/kota agar cocok dengan ejaan BPS."""
    n = re.sub(r"\s+", " ", str(name).strip())
    n = re.sub(r"^Kab\.\s*", "Kabupaten ", n, flags=re.IGNORECASE)
    n = re.sub(r"^Kab\s+(?=[A-Z])", "Kabupaten ", n)
    n = re.sub(r"^Kota\s+Adm\.?\s*", "Kota Administrasi ", n, flags=re.IGNORECASE)
    return n


def _kab_match_key(name: Any) -> tuple[str, str]:
    """Kunci pencocokan nama kab/kota: (nama_dasar ternormalisasi, tipe)."""
    n = normalize_kabkota_name(name)
    up = n.upper()
    if up.startswith("KABUPATEN"):
        return _norm(n[len("Kabupaten"):]), "KAB"
    if up.startswith("KAB "):
        return _norm(n[len("Kab"):]), "KAB"
    if up.startswith("KOTA ADMINISTRASI"):
        return _norm(n[len("Kota Administrasi"):]), "KOTA"
    if up.startswith("KOTA "):
        return _norm(n[len("Kota"):]), "KOTA"
    return _norm(n), ""


def _resolve_input_file(uploaded) -> tuple[str, bytes]:
    if hasattr(uploaded, "name") and hasattr(uploaded, "getvalue"):
        return str(uploaded.name), uploaded.getvalue()
    path = Path(uploaded)
    return path.name, path.read_bytes()


def _read_table(filename: str, content: bytes) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    from io import BytesIO

    if suffix in (".xlsx", ".xls"):
        try:
            return pd.read_excel(BytesIO(content))
        except ImportError as exc:
            raise IndicatorDataError(
                "Membaca berkas Excel memerlukan paket 'openpyxl'. "
                "Jalankan: pip install openpyxl"
            ) from exc
    if suffix == ".csv" or suffix == "":
        for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
            try:
                return pd.read_csv(BytesIO(content), encoding=enc)
            except UnicodeDecodeError:
                continue
        raise IndicatorDataError("Berkas CSV tidak dapat dibaca (encoding tidak dikenal).")
    raise IndicatorDataError(f"Format berkas '{suffix}' tidak didukung. Gunakan CSV atau XLSX.")


def _map_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename: dict[str, str] = {}
    used: set[str] = set()
    for col in df.columns:
        key = _norm_col(col)
        for target, aliases in COLUMN_ALIASES.items():
            if target in used:
                continue
            if key in {_norm_col(a) for a in aliases}:
                rename[col] = target
                used.add(target)
                break
    return df.rename(columns=rename)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_") or "indikator"


def validate_indicator_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Membersihkan & memvalidasi DataFrame indikator hasil pemetaan kolom."""
    if df.empty:
        raise IndicatorDataError("Berkas tidak berisi baris data.")
    mapped = _map_columns(df)

    required = ["provinsi", "tahun", "indikator", "nilai"]
    missing = [c for c in required if c not in mapped.columns]
    if missing:
        raise IndicatorDataError(
            "Kolom wajib tidak ditemukan: " + ", ".join(missing) +
            ". Wajib: provinsi, tahun, indikator, nilai. Opsional: kabupaten_kota, "
            "periode, kategori, satuan, sumber."
        )

    for col in ("tahun", "nilai"):
        mapped[col] = mapped[col].apply(_to_float)

    def _cell_str(v: Any) -> str:
        if v is None:
            return ""
        try:
            if bool(pd.isna(v)):
                return ""
        except (TypeError, ValueError):
            pass
        return str(v).strip()

    rows: list[dict[str, Any]] = []
    dropped = 0
    for _, raw in mapped.iterrows():
        prov_raw = _cell_str(raw.get("provinsi"))
        tahun = raw.get("tahun")
        indikator = _cell_str(raw.get("indikator"))
        nilai = raw.get("nilai")
        if not prov_raw or tahun is None or not indikator or nilai is None:
            dropped += 1
            continue
        prov_canon = canon_province_name(normalize_province_name(prov_raw))
        kab_raw = _cell_str(raw.get("kabupaten_kota"))
        level = "kabkota" if kab_raw else "provinsi"
        if level == "kabkota":
            kab_clean = normalize_kabkota_name(kab_raw)
        else:
            kab_clean = prov_canon
        rows.append({
            "provinsi": prov_canon,
            "kabupaten_kota": kab_clean,
            "level": level,
            "tahun": int(tahun),
            "periode": _cell_str(raw.get("periode")) or "Tahunan",
            "indikator": indikator,
            "kategori": _cell_str(raw.get("kategori")) or "Total",
            "nilai": float(nilai),
            "satuan": _cell_str(raw.get("satuan")) or "%",
            "sumber": _cell_str(raw.get("sumber")),
        })

    if not rows:
        raise IndicatorDataError(
            "Tidak ada baris valid: pastikan kolom provinsi, tahun, indikator, dan nilai terisi."
        )

    clean = pd.DataFrame(rows)
    clean["slug"] = clean["indikator"].map(_slug)
    before = len(clean)
    grouped = (
        clean.groupby(
            ["provinsi", "kabupaten_kota", "level", "tahun", "periode", "indikator", "kategori", "slug"],
            as_index=False,
        )
        .agg({"nilai": "mean", "satuan": "first", "sumber": "first"})
    )
    stats = {
        "jumlah_baris_masuk": int(len(mapped)),
        "jumlah_baris_valid": int(len(clean)),
        "jumlah_duplikat_digabung": int(before - len(grouped)),
        "jumlah_baris_dibuang": int(dropped),
        "indikator_tersedia": sorted(clean["slug"].unique().tolist()),
        "tahun_min": int(clean["tahun"].min()),
        "tahun_max": int(clean["tahun"].max()),
        "jumlah_wilayah": int(clean.groupby(["provinsi", "kabupaten_kota"]).ngroups),
    }
    return grouped, stats


def import_indicator_file(
    uploaded,
    sumber: str,
    periode_ref: str = "",
    base_dir: str | Path | None = None,
) -> IndicatorStatus:
    """Mengimpor berkas indikator, memvalidasi, menyimpan snapshot + metadata."""
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent.parent
    filename, content = _resolve_input_file(uploaded)
    table = _read_table(filename, content)
    clean, stats = validate_indicator_dataframe(table)

    ind_dir = root / "data" / INDICATOR_DIRNAME
    ind_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(filename).name)
    dest = ind_dir / safe_name
    dest.write_bytes(content)

    now = datetime.now(WIB).isoformat(timespec="seconds")
    metadata = {
        "file": safe_name,
        "sumber": sumber.strip() or "Tidak disebutkan",
        "periode_referensi": periode_ref.strip() or "-",
        "waktu_impor": now,
        "validasi": stats,
        "catatan": (
            "Data indikator BPS tambahan diimpor manual dari publikasi resmi BPS "
            "(Sakernas, Susenas, WebAPI BPS). Angka bukan data rekaan."
        ),
    }
    (ind_dir / METADATA_FILENAME).write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    clean.to_csv(ind_dir / DATA_FILENAME, index=False)

    return IndicatorStatus(
        tersedia=True,
        path=dest,
        metadata=metadata,
        jumlah_baris=int(len(clean)),
        indikator_tersedia=stats["indikator_tersedia"],
        pesan=(
            f"Berhasil mengimpor {len(clean)} baris, {len(stats['indikator_tersedia'])} indikator "
            f"({', '.join(stats['indikator_tersedia'][:5])}{'…' if len(stats['indikator_tersedia']) > 5 else ''}), "
            f"tahun {stats['tahun_min']}-{stats['tahun_max']}. "
            f"Duplikat digabung: {stats['jumlah_duplikat_digabung']}; baris dibuang: {stats['jumlah_baris_dibuang']}."
        ),
    )


def load_indicator_status(base_dir: str | Path | None = None) -> IndicatorStatus:
    """Memuat status indikator tersimpan; kosong bila belum ada impor."""
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent.parent
    ind_dir = root / "data" / INDICATOR_DIRNAME
    data_path = ind_dir / DATA_FILENAME
    meta_path = ind_dir / METADATA_FILENAME
    if not data_path.exists():
        return IndicatorStatus(
            tersedia=False,
            pesan="Belum ada indikator tambahan yang diimpor. Gunakan formulir impor pada halaman Analisis.",
        )
    try:
        df = pd.read_csv(data_path)
        metadata = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    except Exception as exc:
        return IndicatorStatus(tersedia=False, pesan=f"Gagal membaca data indikator: {exc}")
    slugs = sorted(df["slug"].unique().tolist()) if "slug" in df.columns else []
    return IndicatorStatus(
        tersedia=True,
        path=data_path,
        metadata=metadata,
        jumlah_baris=int(len(df)),
        indikator_tersedia=slugs,
        pesan="Data indikator tambahan tersedia.",
    )


def load_indicator_dataframe(base_dir: str | Path | None = None) -> pd.DataFrame:
    """DataFrame indikator terbersih, atau DataFrame kosong bila belum ada."""
    status = load_indicator_status(base_dir)
    if not status.tersedia or status.path is None:
        return pd.DataFrame()
    return pd.read_csv(status.path)


def indicator_label(slug: str, df: pd.DataFrame | None = None) -> str:
    """Label tampilan indikator (dari KNOWN_INDICATORS atau nama mentah)."""
    key = _slug(slug)
    if key in KNOWN_INDICATORS:
        return KNOWN_INDICATORS[key]["label"]
    if df is not None and "indikator" in df.columns:
        hit = df[df["slug"] == key]["indikator"].dropna().unique()
        if len(hit):
            return str(hit[0])
    return slug.replace("_", " ").title()


def _build_kab_lookup(ind_sub: pd.DataFrame) -> tuple[dict, dict]:
    """Lookup exact (prov, nama) dan base+type untuk baris level kabkota."""
    exact: dict[tuple[str, str], Any] = {}
    base: dict[tuple[str, str], dict[str, Any]] = {}
    for _, r in ind_sub.iterrows():
        prov = canon_province_name(r["provinsi"])
        name = r["kabupaten_kota"]
        ekey = (prov, _norm(normalize_kabkota_name(name)))
        exact.setdefault(ekey, r)
        bkey, btype = _kab_match_key(name)
        base.setdefault((prov, bkey), {}).setdefault(btype, r)
    return exact, base


def _lookup_row(exact: dict, base: dict, prov: str, name: Any) -> Any:
    ekey = (prov, _norm(normalize_kabkota_name(name)))
    if ekey in exact:
        return exact[ekey]
    bkey, btype = _kab_match_key(name)
    slot = base.get((prov, bkey))
    if not slot:
        return None
    if btype and btype in slot:
        return slot[btype]
    typed = {k: v for k, v in slot.items() if k}
    if btype and typed:
        return None
    if "" in slot:
        return slot[""]
    return next(iter(typed.values())) if len(typed) == 1 else None


def attach_indicator_to_kabkota(
    df_kab: pd.DataFrame,
    ind_df: pd.DataFrame,
    slug: str,
) -> pd.Series:
    """Mengembalikan Series nilai indikator ``slug`` sejajar index df_kab.

    Level kabkota dicocokkan via provinsi + nama (dengan normalisasi singkatan);
    level provinsi dipakai sebagai fallback untuk wilayah tanpa data kab/kota.
    """
    out = pd.Series([None] * len(df_kab), index=df_kab.index, dtype="object")
    if ind_df.empty or "slug" not in ind_df.columns:
        return out
    sub = ind_df[ind_df["slug"] == slug]
    if sub.empty:
        return out
    # Ambil periode/tahun terbaru per wilayah.
    sub = sub.sort_values(["tahun", "periode"])
    sub = sub.groupby(["provinsi", "kabupaten_kota", "level"], as_index=False).tail(1)

    kab_rows = sub[sub["level"] == "kabkota"]
    prov_rows = sub[sub["level"] == "provinsi"]
    exact, base = _build_kab_lookup(kab_rows)
    prov_lookup = {canon_province_name(r["provinsi"]): float(r["nilai"]) for _, r in prov_rows.iterrows()}

    for idx, row in df_kab.iterrows():
        prov = canon_province_name(row.get("provinsi", ""))
        kab_name = row.get("kabupaten_kota", "")
        val = None
        hit = _lookup_row(exact, base, prov, kab_name)
        if hit is not None:
            val = float(hit["nilai"])
        if val is None and prov in prov_lookup:
            val = prov_lookup[prov]
        out.loc[idx] = val
    return out
