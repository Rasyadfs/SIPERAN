"""Modul klasterisasi wilayah menjadi Red Zone, Yellow Zone, dan Green Zone (FR-02, RB-02)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

GREEN_ZONE = "Green Zone"
YELLOW_ZONE = "Yellow Zone"
RED_ZONE = "Red Zone"

# Ambang batas baku sesuai Proposal Rancangan Agen Cerdas SIPERAN (FR-02 & Hipotesis 1.7)
DEFAULT_THRESHOLD_GREEN_MAX = 3.18
DEFAULT_THRESHOLD_YELLOW_MAX = 4.70

ZONE_LABELS_ID: dict[str, str] = {
    RED_ZONE: "Red Zone (Kerentanan Tinggi)",
    YELLOW_ZONE: "Yellow Zone (Kerentanan Sedang / Waspada)",
    GREEN_ZONE: "Green Zone (Kerentanan Rendah / Stabil)",
}

ZONE_COLORS: dict[str, str] = {
    RED_ZONE: "#DC2626",
    YELLOW_ZONE: "#EAB308",
    GREEN_ZONE: "#16A34A",
}

ZONE_ORDER = [RED_ZONE, YELLOW_ZONE, GREEN_ZONE]

# Fitur multi-variat untuk K-Means (selain TPT total/acuan).
FEATURE_KABKOTA = ["tpt_total", "tpt_laki_laki", "tpt_perempuan", "selisih_gender"]
FEATURE_PROVINSI_STATIC = ["tpt_laki_laki_2025", "tpt_perempuan_2025", "selisih_gender_2025", "perubahan_2026"]


@dataclass
class ClusteringSummary:
    """Ringkasan hasil klasterisasi beserta nilai ambang batas matematis."""

    metode: str
    nama_metode: str
    kolom_acuan: str
    ambang_hijau_maks: float
    ambang_kuning_maks: float
    jumlah_total: int
    jumlah_red: int
    jumlah_yellow: int
    jumlah_green: int
    rata_rata: float
    median: float
    minimum: float
    maksimum: float
    centroid_kmeans: list[float] | None = None


def classify_tpt_value(
    tpt_value: float,
    ambang_hijau_maks: float = DEFAULT_THRESHOLD_GREEN_MAX,
    ambang_kuning_maks: float = DEFAULT_THRESHOLD_YELLOW_MAX,
) -> str:
    """Menentukan kategori zona secara deterministik sesuai batas ambang matematis."""
    val = round(float(tpt_value), 4)
    if val <= round(ambang_hijau_maks, 4):
        return GREEN_ZONE
    if val <= round(ambang_kuning_maks, 4):
        return YELLOW_ZONE
    return RED_ZONE


# ---------------------------------------------------------------------------
# Klasterisasi multi-fitur (metode utama SIPERAN)
# ---------------------------------------------------------------------------

KMEANS_RANDOM_STATE = 42


@dataclass
class MultiClusterSummary:
    """Ringkasan klasterisasi multi-fitur K-Means.

    Menyediakan field yang kompatibel dengan :class:`ClusteringSummary`
    (ambang_* besifat deskriptif: nilai maksimum kolom acuan per zona),
    ditambah metrik multi-fitur (silhouette, inertia, centroid_table).
    """

    metode: str
    nama_metode: str
    feature_cols: list[str]
    jumlah_total: int
    jumlah_red: int
    jumlah_yellow: int
    jumlah_green: int
    silhouette: float
    inertia: float
    centroid_table: pd.DataFrame | None = None
    # --- Field kompatibilitas ClusteringSummary ---
    kolom_acuan: str = ""
    ambang_hijau_maks: float = 0.0
    ambang_kuning_maks: float = 0.0
    rata_rata: float = 0.0
    median: float = 0.0
    minimum: float = 0.0
    maksimum: float = 0.0
    centroid_kmeans: list[float] | None = None


def prepare_feature_matrix(df: pd.DataFrame, feature_cols: list[str]) -> tuple[pd.DataFrame, list[str]]:
    """Menyiapkan matriks fitur numerik (imputasi median untuk NaN).

    Mengembalikan (DataFrame fitur yang dipakai, daftar kolom yang benar-benar ada).
    """
    available = [c for c in feature_cols if c in df.columns]
    if len(available) < 2:
        raise ValueError(
            f"Diperlukan minimal 2 fitur untuk klasterisasi multi-fitur, ditemukan: {available}"
        )
    X = df[available].apply(pd.to_numeric, errors="coerce")
    medians = X.median(numeric_only=True)
    X = X.fillna(medians).fillna(0.0)
    return X, available


def _feature_display_name(col: str) -> str:
    mapping = {
        "tpt_total": "TPT Total",
        "tpt_agustus_2026": "TPT Agustus 2026",
        "tpt_februari_2026": "TPT Februari 2026",
        "tpt_laki_laki": "TPT Laki-Laki",
        "tpt_perempuan": "TPT Perempuan",
        "tpt_laki_laki_2025": "TPT Laki-Laki 2025",
        "tpt_perempuan_2025": "TPT Perempuan 2025",
        "selisih_gender": "Selisih Gender (P-L)",
        "selisih_gender_2025": "Selisih Gender 2025 (P-L)",
        "perubahan_2026": "Perubahan TPT Feb→Agu 2026",
    }
    return mapping.get(col, col)


def cluster_dataframe_multi(
    df: pd.DataFrame,
    feature_cols: list[str],
    reference_col: str | None = None,
) -> tuple[pd.DataFrame, MultiClusterSummary]:
    """K-Means multi-fitur (metode utama): StandardScaler + k=3, deterministik.

    Urutan zona ditentukan oleh rata-rata centroid ternormalisasi:
    terendah = Green, tengah = Yellow, tertinggi = Red.
    """
    X_raw, used_cols = prepare_feature_matrix(df, feature_cols)
    scaler = StandardScaler()
    X = scaler.fit_transform(X_raw)

    model = KMeans(n_clusters=3, random_state=KMEANS_RANDOM_STATE, n_init=10)
    raw_labels = model.fit_predict(X)

    # Urutkan klaster berdasarkan rata-rata centroid ternormalisasi.
    center_scores = {c: float(model.cluster_centers_[c].mean()) for c in range(3)}
    order = sorted(center_scores, key=lambda c: center_scores[c])
    mapping = {order[0]: GREEN_ZONE, order[1]: YELLOW_ZONE, order[2]: RED_ZONE}

    result = df.copy()
    result["zona"] = [mapping[int(lbl)] for lbl in raw_labels]
    result["label_zona"] = result["zona"].map(ZONE_LABELS_ID)

    # Jarak tiap baris ke centroid klasternya (untuk penjelasan).
    assigned_centers = model.cluster_centers_[raw_labels]
    dist = np.linalg.norm(X - assigned_centers, axis=1)
    result["jarak_pusat_klaster"] = np.round(dist, 3)

    # Penjelasan singkat per wilayah: fitur dengan penyimpangan z-score terbesar.
    z = pd.DataFrame(X, columns=used_cols, index=df.index)
    alasan_list: list[str] = []
    for idx in df.index:
        row_z = z.loc[idx]
        top = row_z.abs().sort_values(ascending=False).head(2)
        parts = [
            f"{_feature_display_name(col)} (z={row_z[col]:+.2f})"
            for col in top.index
            if abs(row_z[col]) >= 0.3
        ]
        if parts:
            alasan_list.append(
                f"Profil menonjol pada " + ", ".join(parts) + f"; posisi klaster relatif terhadap {len(df)} wilayah."
            )
        else:
            alasan_list.append("Seluruh indikator berada dekat rata-rata; masuk zona berdasarkan posisi klaster gabungan.")
    result["alasan_zona"] = alasan_list

    # Tabel centroid: rata-rata nilai mentah per zona + skor centroid ternormalisasi.
    centroid_rows = []
    for zone in ZONE_ORDER:
        mask = result["zona"] == zone
        if not mask.any():
            continue
        row: dict[str, Any] = {"zona": zone, "jumlah_wilayah": int(mask.sum())}
        for col in used_cols:
            row[_feature_display_name(col)] = round(float(X_raw.loc[mask, col].mean()), 2)
        centroid_rows.append(row)
    centroid_table = pd.DataFrame(centroid_rows) if centroid_rows else None

    counts = result["zona"].value_counts()

    # Statistik deskriptif pada kolom acuan (untuk kompatibilitas ringkasan).
    ref_col = reference_col if reference_col in result.columns else used_cols[0]
    ref_values = pd.to_numeric(result[ref_col], errors="coerce").dropna()
    green_vals = result.loc[result["zona"] == GREEN_ZONE, ref_col].apply(pd.to_numeric, errors="coerce")
    yellow_vals = result.loc[result["zona"] == YELLOW_ZONE, ref_col].apply(pd.to_numeric, errors="coerce")
    ambang_hijau = round(float(green_vals.max()), 2) if green_vals.notna().any() else 0.0
    ambang_kuning = round(float(yellow_vals.max()), 2) if yellow_vals.notna().any() else 0.0

    summary = MultiClusterSummary(
        metode="kmeans_multi",
        nama_metode="K-Means Multi-Fitur (StandardScaler, k=3)",
        feature_cols=used_cols,
        jumlah_total=int(len(result)),
        jumlah_red=int(counts.get(RED_ZONE, 0)),
        jumlah_yellow=int(counts.get(YELLOW_ZONE, 0)),
        jumlah_green=int(counts.get(GREEN_ZONE, 0)),
        silhouette=round(float(silhouette_score(X, raw_labels)), 4),
        inertia=round(float(model.inertia_), 2),
        centroid_table=centroid_table,
        kolom_acuan=ref_col,
        ambang_hijau_maks=ambang_hijau,
        ambang_kuning_maks=ambang_kuning,
        rata_rata=round(float(ref_values.mean()), 2) if len(ref_values) else 0.0,
        median=round(float(ref_values.median()), 2) if len(ref_values) else 0.0,
        minimum=round(float(ref_values.min()), 2) if len(ref_values) else 0.0,
        maksimum=round(float(ref_values.max()), 2) if len(ref_values) else 0.0,
        centroid_kmeans=[round(s, 4) for s in sorted(center_scores.values())],
    )
    return result, summary


def evaluate_kmeans_k(
    df: pd.DataFrame,
    feature_cols: list[str],
    k_range: range = range(2, 9),
) -> pd.DataFrame:
    """Evaluasi K-Means untuk berbagai k: inertia (elbow) & silhouette score.

    Mengembalikan DataFrame berisi k, inertia, dan silhouette agar pengguna dapat
    memilih jumlah klaster yang paling sesuai (bukan selalu k=3 secara membabi buta).
    """
    X_raw, used_cols = prepare_feature_matrix(df, feature_cols)
    X = StandardScaler().fit_transform(X_raw)
    rows: list[dict[str, Any]] = []
    for k in k_range:
        if k >= len(X):
            break
        model = KMeans(n_clusters=k, random_state=KMEANS_RANDOM_STATE, n_init=10)
        labels = model.fit_predict(X)
        try:
            sil = float(silhouette_score(X, labels))
        except ValueError:
            sil = float("nan")
        rows.append({"k": int(k), "inertia": round(float(model.inertia_), 2), "silhouette": round(sil, 4)})
    return pd.DataFrame(rows)
