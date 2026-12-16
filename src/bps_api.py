"""Modul integrasi WebAPI BPS (webapi.bps.go.id) untuk data TPT.

Alur kerja:
1. API key dibaca dari ``st.secrets["BPS_API_KEY"]`` atau environment variable
   ``BPS_API_KEY``. Key tidak pernah ditulis ke log, audit, maupun berkas ekspor.
2. Spesifikasi tabel dinamis diambil dari ``data/bps_api_config.json``
   (lihat ``DEFAULT_CONFIG_TEMPLATE``). ID domain/var/th dapat ditemukan dengan
   helper ``discover_candidates`` atau perintah ``python -m src.bps_api``.
3. Setiap tabel diambil sebagai payload JSON ``model=data``, diurai menjadi
   baris rapi (wilayah x dimensi x periode), disimpan sebagai snapshot CSV di
   ``data/cache/``, lalu dirakit menjadi :class:`BPSDatasetBundle`.
4. Bila key kosong, config belum ada, atau API gagal, fungsi mengembalikan
   ``None`` sehingga pemanggil dapat fallback ke CSV di ``data/raw/``.

Catatan API: parameter ``th`` (rentang ID periode, mis. ``"115:116"``)
wajib diisi untuk model ``data``; maksimal 2 tahun per permintaan.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from src.data_loader import BPSDatasetBundle, normalize_province_name
from src.geo_data import PROVINCE_GEO

BASE_URL = "https://webapi.bps.go.id/v1/"
REQUEST_TIMEOUT_SECONDS = 30
CACHE_DIRNAME = "cache"
CONFIG_FILENAME = "bps_api_config.json"
WIB = timezone(timedelta(hours=7))


class BPSAPIError(Exception):
    """Kesalahan umum saat berkomunikasi dengan WebAPI BPS."""


class BPSNotConfigured(BPSAPIError):
    """API key atau konfigurasi tabel belum tersedia."""


# ---------------------------------------------------------------------------
# API key & HTTP client
# ---------------------------------------------------------------------------


def get_api_key() -> str | None:
    """Membaca API key BPS dari st.secrets atau environment variable.

    Mengembalikan ``None`` bila tidak ditemukan atau kosong. Nilai key tidak
    pernah dicetak atau disimpan.
    """
    # Environment variable dibaca lebih dulu: mengakses st.secrets dapat
    # menyinkronkan os.environ dengan isi secrets.toml (termasuk nilai kosong).
    env_value = os.environ.get("BPS_API_KEY", "").strip()
    try:
        import streamlit as st

        secrets = getattr(st, "secrets", None)
        if secrets is not None:
            value = secrets.get("BPS_API_KEY") if hasattr(secrets, "get") else None
            if isinstance(value, str) and value.strip():
                return value.strip()
    except Exception:
        pass
    return env_value or None


def _get_json(path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    """GET endpoint WebAPI BPS dan mengembalikan payload JSON.

    Token hanya dikirim di path URL sesuai dokumentasi API; URL tidak pernah
    dicatat ke log.
    """
    query = f"?{requests.compat.urlencode(params)}" if params else ""
    url = f"{BASE_URL}{path.lstrip('/')}{query}"
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise BPSAPIError(f"Gagal terhubung ke WebAPI BPS: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise BPSAPIError(f"WebAPI BPS mengembalikan HTTP {resp.status_code}")
    try:
        payload = resp.json()
    except ValueError as exc:
        raise BPSAPIError("Respons WebAPI BPS bukan JSON valid") from exc
    if not isinstance(payload, dict) or payload.get("status") != "OK":
        message = payload.get("message") if isinstance(payload, dict) else "respons tidak dikenal"
        raise BPSAPIError(f"WebAPI BPS menolak permintaan: {message}")
    return payload


def _list_endpoint(
    token: str,
    model: str,
    domain: str = "0000",
    keyword: str = "",
    page: int = 1,
    var: str = "",
    th: str = "",
    perpage: int = 100000,
) -> dict[str, Any]:
    """Memanggil endpoint ``api/list/model/{model}`` WebAPI BPS."""
    path = (
        f"api/list/model/{model}/perpage/{perpage}/lang/ind/domain/{domain}"
        f"/key/{token}/keyword/{keyword}/page/{page}/var/{var}"
    )
    if th:
        path += f"/th/{th}"
    return _get_json(path)


# ---------------------------------------------------------------------------
# Endpoint publik: discovery & fetch
# ---------------------------------------------------------------------------


def list_domains(token: str) -> pd.DataFrame:
    """Daftar seluruh domain BPS (nasional, provinsi, kabupaten/kota)."""
    payload = _get_json(f"api/domain/type/all/key/{token}/")
    rows, _ = _extract_rows(payload)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["domain_id"] = df["domain_id"].astype(str).str.zfill(4)
    df["level"] = "kabupaten/kota"
    df.loc[df["domain_id"].str.endswith("00"), "level"] = "provinsi"
    df.loc[df["domain_id"] == "0000", "level"] = "nasional"
    return df[["domain_id", "domain_name", "domain_url", "level"]]


def _extract_rows(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Mengambil baris data dan jumlah halaman dari respons list model BPS.

    Format respons: ``data`` = ``[{pages, total, ...}, [baris...]]``.
    """
    data = payload.get("data")
    if not isinstance(data, list) or len(data) < 2:
        return [], 1
    meta = data[0] if isinstance(data[0], dict) else {}
    rows = data[1] if isinstance(data[1], list) else []
    pages = int(meta.get("pages") or 1)
    return [r for r in rows if isinstance(r, dict)], max(pages, 1)


def list_variables(token: str, domain: str = "0000", keyword: str = "") -> pd.DataFrame:
    """Daftar variabel tabel dinamis pada sebuah domain (untuk discovery)."""
    rows: list[dict[str, Any]] = []
    page = 1
    while True:
        payload = _list_endpoint(token, model="var", domain=domain, keyword=keyword, page=page)
        page_rows, pages = _extract_rows(payload)
        rows.extend(page_rows)
        if page >= pages:
            break
        page += 1
    return pd.DataFrame(rows)


def discover_candidates(token: str, keyword: str = "pengangguran") -> pd.DataFrame:
    """Mencari variabel tabel dinamis bertema pengangguran di domain nasional
    dan seluruh domain provinsi. Dipakai untuk menyusun ``bps_api_config.json``.
    """
    frames: list[pd.DataFrame] = []
    domains = ["0000"]
    try:
        prov = list_domains(token)
        domains += prov.loc[prov["level"] == "provinsi", "domain_id"].astype(str).tolist()
    except BPSAPIError:
        pass
    for domain in domains:
        try:
            df = list_variables(token, domain=domain, keyword=keyword)
        except BPSAPIError:
            continue
        if df.empty:
            continue
        df = df.copy()
        df["domain_id"] = domain
        keep = [c for c in ("var_id", "title", "sub_name", "unit", "domain_id") if c in df.columns]
        frames.append(df[keep])
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def fetch_dynamic_payload(token: str, domain: str, var_id: str | int, th: str = "") -> dict[str, Any]:
    """Mengambil payload mentah ``model=data`` untuk satu variabel dinamis."""
    var = str(var_id)
    if not th:
        raise BPSNotConfigured(
            "Parameter periode 'th' wajib diisi untuk model data WebAPI BPS "
            "(contoh: '115:116' untuk dua tahun terakhir)."
        )
    return _list_endpoint(token, model="data", domain=domain, var=var, th=th)


# ---------------------------------------------------------------------------
# Parser payload -> DataFrame rapi
# ---------------------------------------------------------------------------


def _parse_number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", ".")
    if text in ("", "-", "...", "N/A", "n/a"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _label_map(items: Any) -> dict[str, str]:
    """Mengubah daftar {'val','label'} menjadi peta val -> label."""
    result: dict[str, str] = {}
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and "val" in item:
                result[str(item["val"])] = str(item.get("label", item["val"]))
    return result


def parse_dynamic_payload(payload: dict[str, Any], var_id: str | int) -> pd.DataFrame:
    """Mengurai payload ``model=data`` menjadi baris rapi.

    Struktur kunci ``datacontent`` adalah gabungan ID tanpa pemisah
    (``vervar + var + turvar + tahun + turtahun``). Fungsi ini membangun ulang
    setiap kombinasi dimensi dan mencocokkan nilainya.

    Kolom hasil: ``wilayah_id``, ``wilayah``, ``dimensi_id``, ``dimensi``,
    ``periode_id``, ``periode``, ``nilai``.
    """
    datacontent = payload.get("datacontent") or {}
    if not isinstance(datacontent, dict) or not datacontent:
        return pd.DataFrame(
            columns=[
                "wilayah_id", "wilayah", "is_header", "dimensi_id", "dimensi",
                "periode_id", "periode", "turunan_periode", "nilai",
            ]
        )

    vervar_map = _label_map(payload.get("vervar"))
    turvar_map = _label_map(payload.get("turvar")) or {"": ""}
    tahun_map = _label_map(payload.get("tahun"))
    turtahun_map = _label_map(payload.get("turtahun") or payload.get("turth")) or {"": ""}

    def _clean(label: Any) -> str:
        return re.sub(r"<[^>]+>", "", str(label)).strip()

    var = str(var_id)
    keys = set(datacontent.keys())
    rows: list[dict[str, Any]] = []

    for v_id, v_label in vervar_map.items():
        clean_wilayah = _clean(v_label)
        # Baris header provinsi pada tabel hierarkis ditandai <b>...</b>.
        is_header = "<b>" in str(v_label)
        for t_id, t_label in turvar_map.items():
            for th_id, th_label in tahun_map.items():
                for tt_id, tt_label in turtahun_map.items():
                    candidate = f"{v_id}{var}{t_id}{th_id}{tt_id}"
                    raw = datacontent.get(candidate)
                    if raw is None:
                        # Cadangan: kecocokan prefiks (beberapa API mengisi sufiks tambahan).
                        matches = [k for k in keys if k.startswith(candidate)]
                        if matches:
                            raw = datacontent[matches[0]]
                    value = _parse_number(raw)
                    if value is None and raw is None:
                        continue
                    rows.append(
                        {
                            "wilayah_id": v_id,
                            "wilayah": clean_wilayah,
                            "is_header": is_header,
                            "dimensi_id": t_id,
                            "dimensi": _clean(t_label),
                            "periode_id": th_id,
                            "periode": _clean(th_label),
                            "turunan_periode": _clean(tt_label),
                            "nilai": value,
                        }
                    )
    return pd.DataFrame(rows)


def assign_province_headers(tidy: pd.DataFrame) -> pd.DataFrame:
    """Menandai baris hierarkis provinsi→kab/kota (tabel gabungan BPS).

    Baris dengan ``is_header=True`` (label ``<b>PROVINSI</b>``) menjadi baris
    provinsi itu sendiri; baris berikutnya mewarisi provinsi terakhir hingga
    header berikutnya. Kolom baru: ``provinsi`` (kanonik BPS).
    """
    if tidy.empty or "is_header" not in tidy.columns:
        tidy = tidy.copy()
        tidy["provinsi"] = None
        return tidy
    out = tidy.copy()
    # Urutkan berdasarkan ID wilayah numerik (header provinsi selalu kelipatan 100).
    out["_wid_num"] = pd.to_numeric(out["wilayah_id"], errors="coerce")
    out = out.sort_values("_wid_num", kind="stable").reset_index(drop=True)
    provinsi: list[str | None] = []
    current: str | None = None
    for _, row in out.iterrows():
        if bool(row["is_header"]):
            current = normalize_province_name(str(row["wilayah"]))
            provinsi.append(current)
        else:
            provinsi.append(current)
    out["provinsi"] = provinsi
    out = out.drop(columns=["_wid_num"])
    return out


# ---------------------------------------------------------------------------
# Konfigurasi tabel & perakitan bundle
# ---------------------------------------------------------------------------

#: Template konfigurasi ``data/bps_api_config.json``. Salin dan isi
#: ``domain``/``var_id``/``th`` hasil discovery sebelum memakai API.
DEFAULT_CONFIG_TEMPLATE: dict[str, Any] = {
    "tables": [
        {
            "key": "provinsi",
            "role": "provinsi",
            "domain": "0000",
            "var_id": "543",
            "th": "125:126",
            "tahun": 2026,
            "periods": {"tpt_februari_2026": "Februari 2026", "tpt_agustus_2026": "Agustus 2026"},
            "dimensi_total": "Total",
        },
        {
            "key": "kabkota",
            "role": "kabkota",
            "domain": "0000",
            "var_id": "2824",
            "th": "125",
            "tahun": 2025,
            "hierarki_provinsi": True,
            "periode": "Tahun 2025",
            "dimensi": {"tpt_laki_laki": "Laki-Laki", "tpt_perempuan": "Perempuan", "tpt_total": "Jumlah"},
        },
        {
            "key": "provinsi_gender",
            "role": "provinsi_gender",
            "domain": "0000",
            "var_id": "2824",
            "th": "125",
            "tahun": 2025,
            "hierarki_provinsi": True,
            "periode": "Tahun 2025",
            "dimensi": {
                "tpt_laki_laki_2025": "Laki-Laki",
                "tpt_perempuan_2025": "Perempuan",
                "tpt_total_2025": "Jumlah",
            },
        },
    ]
}


def load_api_config(base_dir: str | Path) -> dict[str, Any] | None:
    """Memuat ``data/bps_api_config.json`` bila tersedia."""
    path = Path(base_dir) / "data" / CONFIG_FILENAME
    if not path.exists():
        return None
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    tables = cfg.get("tables") if isinstance(cfg, dict) else None
    return cfg if isinstance(tables, list) and tables else None


def _snapshot_tidy(tidy: pd.DataFrame, spec_key: str, cache_dir: Path) -> Path | None:
    """Menyimpan snapshot hasil fetch ke ``data/cache/`` sebagai CSV."""
    if tidy.empty:
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(WIB).strftime("%Y%m%d_%H%M%S")
    safe_key = re.sub(r"[^A-Za-z0-9_-]+", "_", spec_key)
    path = cache_dir / f"bps_{safe_key}_{stamp}.csv"
    try:
        tidy.to_csv(path, index=False)
    except OSError:
        return None
    return path


def assemble_bundle(
    tidy_frames: list[pd.DataFrame],
    config: dict[str, Any],
    snapshot_paths: dict[str, Path],
) -> BPSDatasetBundle | None:
    """Merakit DataFrame rapi dari API menjadi :class:`BPSDatasetBundle`.

    Setiap spesifikasi tabel memiliki ``role``:
    - ``provinsi``     : baris provinsi; ``periods`` memetakan kolom output ke label periode.
    - ``provinsi_gender``: opsional, gender provinsi (kolom ``_2025``).
    - ``kabkota``      : baris kab/kota; ``provinsi`` induk & ``dimensi`` memetakan kolom.
    - ``nasional``     : baris INDONESIA untuk ringkasan nasional.

    Mengembalikan ``None`` bila komponen wajib tidak lengkap.
    """
    if not tidy_frames:
        return None
    tidy = pd.concat(tidy_frames, ignore_index=True)
    tidy["_dim_norm"] = tidy["dimensi"].astype(str).str.strip().str.lower()
    if "periode_lengkap" not in tidy.columns:
        tur = tidy["turunan_periode"].astype(str).str.strip() if "turunan_periode" in tidy.columns else ""
        tidy["periode_lengkap"] = (tur + " " + tidy["periode"].astype(str).str.strip()).str.strip()
    if "is_header" not in tidy.columns:
        tidy["is_header"] = False
    specs = {t.get("key"): t for t in config.get("tables", []) if isinstance(t, dict)}

    def _role_dim(role: str, dim_label: str) -> pd.DataFrame:
        return tidy[(tidy["role"] == role) & (tidy["_dim_norm"] == str(dim_label).strip().lower())]

    def _match_period(part: pd.DataFrame, label: str) -> pd.DataFrame:
        return part[part["periode_lengkap"].astype(str).str.contains(str(label), case=False, na=False)]

    def _drop_nasional(part: pd.DataFrame) -> pd.DataFrame:
        return part[~part["wilayah"].astype(str).str.strip().str.upper().isin(["INDONESIA", "INDONESIA."])]

    prov_spec = next((s for s in specs.values() if s.get("role") == "provinsi"), None)
    kab_spec = next((s for s in specs.values() if s.get("role") == "kabkota"), None)
    if prov_spec is None or kab_spec is None:
        return None

    # --- Provinsi: satu baris per provinsi, kolom sesuai `periods` ---
    periods: dict[str, str] = prov_spec.get("periods") or {}
    if not periods:
        return None
    prov_frames = []
    prov_nasional_rows: list[pd.DataFrame] = []
    dim_total_label = str(prov_spec.get("dimensi_total", "Total")).strip().lower()
    for out_col, periode_label in periods.items():
        # "Total" diperlakukan sebagai wildcard: tabel tanpa rincian dimensi
        # (mis. var 543 hanya punya dimensi "Tidak ada") tetap terbaca.
        if dim_total_label in ("", "total"):
            part = tidy[tidy["role"] == "provinsi"]
        else:
            part = _role_dim("provinsi", dim_total_label)
        part = _match_period(part, periode_label)
        prov_nasional_rows.append(part[part["wilayah"].astype(str).str.strip().str.upper().isin(["INDONESIA", "INDONESIA."])])
        part = _drop_nasional(part)
        if part.empty:
            return None
        piece = part[["wilayah", "nilai"]].rename(columns={"nilai": out_col})
        prov_frames.append(piece)
    df_prov = prov_frames[0]
    for extra in prov_frames[1:]:
        df_prov = df_prov.merge(extra, on="wilayah", how="outer")

    df_prov = df_prov.rename(columns={"wilayah": "provinsi"})
    df_prov["provinsi"] = df_prov["provinsi"].map(normalize_province_name)
    tahun_list = sorted({int(re.search(r"(19|20)\d{2}", c).group(0)) for c in periods if re.search(r"(19|20)\d{2}", c)})
    if tahun_list:
        df_prov["tahun_data"] = max(tahun_list)
    # Kolom geografi referensi (pulau/ibu kota/koordinat) dari kamus internal.
    for geo_col in ("pulau", "ibu_kota", "lat", "lon"):
        df_prov[geo_col] = df_prov["provinsi"].map(lambda p: PROVINCE_GEO.get(p, {}).get(geo_col))

    # --- Provinsi gender (opsional) ---
    df_prov_gender = pd.DataFrame()
    gender_spec = next((s for s in specs.values() if s.get("role") == "provinsi_gender"), None)
    if gender_spec is not None:
        gperiod = (gender_spec.get("periods") or {}).get("tpt_total") or gender_spec.get("periode")
        dim_map = gender_spec.get("dimensi") or {}
        for out_col, dim_label in dim_map.items():
            # Hanya baris header provinsi dari tabel hierarkis.
            part = _role_dim("provinsi_gender", dim_label)
            part = part[part["is_header"] == True]  # noqa: E712
            part = _drop_nasional(part)
            if gperiod:
                part = _match_period(part, gperiod)
            if part.empty:
                continue
            piece = part[["wilayah", "nilai"]].rename(columns={"nilai": out_col})
            df_prov_gender = piece if df_prov_gender.empty else df_prov_gender.merge(piece, on="wilayah", how="outer")
        if not df_prov_gender.empty:
            df_prov_gender = df_prov_gender.rename(columns={"wilayah": "provinsi"})
            df_prov_gender["provinsi"] = df_prov_gender["provinsi"].map(normalize_province_name)
            df_prov = df_prov.merge(df_prov_gender, on="provinsi", how="left")
            gender_cols = {"tpt_perempuan_2025", "tpt_laki_laki_2025"}
            if gender_cols <= set(df_prov_gender.columns):
                df_prov_gender["selisih_gender_2025"] = (
                    df_prov_gender["tpt_perempuan_2025"] - df_prov_gender["tpt_laki_laki_2025"]
                ).round(2)
                df_prov_gender["tahun_data_gender"] = int(gender_spec.get("tahun") or 2025)
                df_prov = df_prov.drop(columns=["selisih_gender_2025"], errors="ignore")
                df_prov = df_prov.merge(
                    df_prov_gender[["provinsi", "selisih_gender_2025", "tahun_data_gender"]],
                    on="provinsi", how="left",
                )
            if gender_cols <= set(df_prov.columns):
                df_prov["selisih_gender_2025"] = (
                    df_prov["tpt_perempuan_2025"] - df_prov["tpt_laki_laki_2025"]
                ).round(2)

    # --- Kabupaten/Kota: dukung banyak spec (satu per domain provinsi) ---
    kab_specs = [s for s in specs.values() if s.get("role") == "kabkota"]
    if not kab_specs:
        return None
    kab_frames: list[pd.DataFrame] = []
    for spec in kab_specs:
        skey = str(spec.get("key") or "")
        sub = tidy[tidy["spec_key"] == skey] if skey else tidy[tidy["role"] == "kabkota"]
        # Baris non-header saja untuk level kab/kota.
        sub = sub[sub["is_header"] == False]  # noqa: E712
        dim_map = spec.get("dimensi") or {}
        periode = spec.get("periode")
        prov_induk = str(spec.get("provinsi") or "").strip()
        has_row_prov = "provinsi" in sub.columns and sub["provinsi"].notna().any()
        spec_frames = []
        for out_col, dim_label in dim_map.items():
            part = sub[sub["_dim_norm"] == str(dim_label).strip().lower()]
            if periode:
                part = _match_period(part, periode)
            part = _drop_nasional(part)
            if part.empty:
                continue
            keep_cols = ["wilayah", "nilai"] + (["provinsi"] if has_row_prov else [])
            piece = part[keep_cols].rename(columns={"nilai": out_col})
            spec_frames.append(piece)
        if not spec_frames:
            continue
        merged = spec_frames[0]
        on_cols = ["wilayah", "provinsi"] if has_row_prov else ["wilayah"]
        for extra in spec_frames[1:]:
            merged = merged.merge(extra, on=on_cols, how="outer")
        if not has_row_prov:
            merged["provinsi"] = normalize_province_name(prov_induk) if prov_induk else None
        kab_frames.append(merged)
    if not kab_frames:
        return None
    df_kab = pd.concat(kab_frames, ignore_index=True)
    df_kab = df_kab.rename(columns={"wilayah": "kabupaten_kota"})
    # Dedup wilayah DOB Papua (nama sama di bawah provinsi induk & provinsi DOB):
    # pertahankan kemunculan terakhir, meniru perilaku loader CSV.
    jumlah_sebelum_dedup = int(len(df_kab))
    df_kab = df_kab.drop_duplicates(subset=["kabupaten_kota"], keep="last").reset_index(drop=True)
    jumlah_dedup_dob = jumlah_sebelum_dedup - int(len(df_kab))
    df_kab["provinsi"] = df_kab["provinsi"].map(
        lambda v: normalize_province_name(v) if isinstance(v, str) and v.strip() else None
    )
    df_kab["tipe_wilayah"] = df_kab["kabupaten_kota"].astype(str).map(
        lambda n: "Kota" if str(n).startswith("Kota ") else "Kabupaten"
    )
    df_kab["pulau"] = df_kab["provinsi"].map(lambda p: PROVINCE_GEO.get(p, {}).get("pulau", "Lainnya") if isinstance(p, str) else "Lainnya")
    kab_tahun = next((int(s["tahun"]) for s in kab_specs if s.get("tahun")), 2025)
    df_kab["tahun_data"] = kab_tahun
    if {"tpt_perempuan", "tpt_laki_laki"} <= set(df_kab.columns):
        df_kab["selisih_gender"] = (df_kab["tpt_perempuan"] - df_kab["tpt_laki_laki"]).round(2)

    # Gabungan provinsi (trend + gender) meniru struktur CSV loader.
    df_prov_gabungan = df_prov.copy()
    first_period_col = next(iter(periods.keys()))
    last_period_col = list(periods.keys())[-1]
    if last_period_col != first_period_col:
        df_prov_gabungan["perubahan_2026"] = (
            df_prov_gabungan[last_period_col] - df_prov_gabungan[first_period_col]
        ).round(2)
        df_prov["perubahan_2026"] = df_prov_gabungan["perubahan_2026"]

    # Statistik nasional diambil dari baris "INDONESIA" pada tabel yang sama.
    nasional: dict[str, float] = {}
    for out_col, nas_rows in zip(periods.keys(), prov_nasional_rows):
        if nas_rows.empty:
            continue
        val = _parse_number(nas_rows["nilai"].dropna().iloc[0]) if nas_rows["nilai"].notna().any() else None
        if val is not None:
            nasional[out_col] = val
    nasional_2025: dict[str, float] = {}
    for kab_spec in kab_specs:
        skey = str(kab_spec.get("key") or "")
        sub = tidy[tidy["spec_key"] == skey] if skey else tidy[tidy["role"] == "kabkota"]
        nas = sub[sub["wilayah"].astype(str).str.strip().str.upper().isin(["INDONESIA", "INDONESIA."])]
        for out_col, dim_label in (kab_spec.get("dimensi") or {}).items():
            part = nas[nas["_dim_norm"] == str(dim_label).strip().lower()]
            if not part.empty and part["nilai"].notna().any():
                key_2025 = out_col if out_col.endswith("_2025") else f"{out_col}_2025"
                nasional_2025[key_2025] = float(part["nilai"].dropna().iloc[0])

    # Nama file snapshot untuk kunci metadata yang konsisten dengan loader CSV
    # (``file_provinsi_2026``/``file_kabkota_2025``) agar konsumen metadata
    # (Agen SIPERAN, laporan) tidak bergantung pada mode sumber data.
    prov_spec_key = str(prov_spec.get("key") or "")
    kab_spec_keys = [str(s.get("key") or "") for s in kab_specs]
    prov_snap = snapshot_paths.get(prov_spec_key)
    kab_snap = next((snapshot_paths[k] for k in kab_spec_keys if k in snapshot_paths), None)

    metadata = {
        "sumber": "Badan Pusat Statistik (BPS) — WebAPI",
        "sumber_data": "API BPS",
        "waktu_snapshot": datetime.now(WIB).isoformat(timespec="seconds"),
        "config_file": CONFIG_FILENAME,
        "snapshot_files": {k: str(p) for k, p in snapshot_paths.items()},
        "file_provinsi_2026": prov_snap.name if prov_snap else "API BPS (snapshot data/cache)",
        "file_kabkota_2025": kab_snap.name if kab_snap else "API BPS (snapshot data/cache)",
        "jumlah_provinsi": int(len(df_prov)),
        "jumlah_kabkota": int(len(df_kab)),
        "jumlah_duplikat_dob_dibersihkan": jumlah_dedup_dob,
        "catatan_pembersihan": "Data dimuat langsung dari WebAPI BPS sesuai konfigurasi bps_api_config.json.",
    }

    return BPSDatasetBundle(
        provinsi_2026=df_prov,
        nasional_2026={k: nasional.get(k, 0.0) for k in periods.keys()},
        provinsi_2025=df_prov_gender,
        kabkota_2025=df_kab,
        nasional_2025=nasional_2025,
        provinsi_gabungan=df_prov_gabungan,
        metadata=metadata,
    )


def fetch_bps_bundle(base_dir: str | Path) -> BPSDatasetBundle | None:
    """Mengambil seluruh dataset dari WebAPI BPS.

    Mengembalikan ``None`` (sinyal fallback ke CSV) bila:
    - API key kosong/tidak ada,
    - ``data/bps_api_config.json`` belum ada atau tidak valid,
    - konfigurasi masih berupa template (placeholder ``<...>``), atau
    - perakitan bundle tidak lengkap.
    """
    token = get_api_key()
    if not token:
        return None
    config = load_api_config(base_dir)
    if config is None:
        return None
    serialized = json.dumps(config)
    if "<" in serialized and ">" in serialized:
        return None  # masih template placeholder

    root = Path(base_dir)
    cache_dir = root / "data" / CACHE_DIRNAME
    tidy_frames: list[pd.DataFrame] = []
    snapshot_paths: dict[str, Path] = {}
    payload_cache: dict[tuple[str, str, str], dict[str, Any]] = {}

    for spec in config.get("tables", []):
        key = str(spec.get("key") or spec.get("role") or "tabel")
        cache_key = (str(spec.get("domain", "0000")), str(spec.get("var_id", "")), str(spec.get("th", "")))
        if cache_key not in payload_cache:
            payload_cache[cache_key] = fetch_dynamic_payload(
                token, domain=cache_key[0], var_id=cache_key[1], th=cache_key[2]
            )
        tidy = parse_dynamic_payload(payload_cache[cache_key], spec.get("var_id", ""))
        role = str(spec.get("role", key))
        if role in ("kabkota", "provinsi_gender") or spec.get("hierarki_provinsi"):
            tidy = assign_province_headers(tidy)
        tidy["role"] = role
        tidy["spec_key"] = key
        # Label periode gabungan: "Agustus 2026" (turunan + tahun).
        tidy["periode_lengkap"] = (
            tidy["turunan_periode"].astype(str).str.strip()
            + " "
            + tidy["periode"].astype(str).str.strip()
        ).str.strip()
        path = _snapshot_tidy(tidy, key, cache_dir)
        if path is not None:
            snapshot_paths[key] = path
        tidy_frames.append(tidy)

    bundle = assemble_bundle(tidy_frames, config, snapshot_paths)
    return bundle


# ---------------------------------------------------------------------------
# CLI helper untuk discovery (opsional, untuk menyusun config)
# ---------------------------------------------------------------------------


def _main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Discovery helper WebAPI BPS SIPERAN")
    parser.add_argument("--keyword", default="pengangguran", help="Kata kunci pencarian variabel")
    parser.add_argument("--domain", default=None, help="Domain ID spesifik (opsional)")
    args = parser.parse_args()

    token = get_api_key()
    if not token:
        print("BPS_API_KEY belum diisi (st.secrets atau environment variable).")
        return
    if args.domain:
        df = list_variables(token, domain=args.domain, keyword=args.keyword)
    else:
        df = discover_candidates(token, keyword=args.keyword)
    if df.empty:
        print("Tidak ada variabel yang cocok.")
        return
    cols = [c for c in ("domain_id", "var_id", "title", "sub_name", "unit") if c in df.columns]
    print(df[cols].to_string(index=False))


if __name__ == "__main__":
    _main()
