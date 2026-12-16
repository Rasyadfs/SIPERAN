"""Modul analisis statistik SIPERAN: korelasi, regresi, dan tren.

Seluruh fungsi bekerja pada DataFrame hasil penyatuan dataset (TPT BPS +
indikator tambahan hasil impor). Tidak ada nilai yang direkayasa: bila sampel
tidak mencukupi atau variabel tidak tersedia, fungsi mengembalikan status
``mencukupi=False`` beserta penjelasan.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

MIN_OBSERVATIONS = 8


@dataclass
class CorrelationResult:
    x_col: str
    y_col: str
    n: int
    pearson_r: float | None
    pearson_p: float | None
    spearman_rho: float | None
    spearman_p: float | None
    mencukupi: bool
    catatan: str = ""


@dataclass
class RegressionResult:
    x_col: str
    y_col: str
    n: int
    intercept: float | None
    slope: float | None
    r_squared: float | None
    slope_p: float | None
    mencukupi: bool
    catatan: str = ""

    @property
    def persamaan(self) -> str:
        if self.slope is None or self.intercept is None:
            return "-"
        return f"Y = {self.intercept:.4f} + {self.slope:.4f} · X"


def _clean_pair(df: pd.DataFrame, x_col: str, y_col: str) -> pd.DataFrame:
    if x_col not in df.columns or y_col not in df.columns:
        return pd.DataFrame()
    sub = df[[x_col, y_col]].apply(pd.to_numeric, errors="coerce").dropna()
    return sub[(sub[x_col] != 0) | (sub[y_col] != 0)]


def correlation_analysis(df: pd.DataFrame, x_col: str, y_col: str) -> CorrelationResult:
    """Korelasi Pearson & Spearman antara dua variabel numerik."""
    sub = _clean_pair(df, x_col, y_col)
    n = int(len(sub))
    if n < MIN_OBSERVATIONS:
        return CorrelationResult(
            x_col=x_col, y_col=y_col, n=n, pearson_r=None, pearson_p=None,
            spearman_rho=None, spearman_p=None, mencukupi=False,
            catatan=(
                f"Hanya {n} observasi berpasangan (minimal {MIN_OBSERVATIONS}). "
                "Perbanyak cakupan wilayah/indikator yang diimpor untuk analisis korelasi."
            ),
        )
    x = sub[x_col].to_numpy(dtype=float)
    y = sub[y_col].to_numpy(dtype=float)
    pr, pp = scipy_stats.pearsonr(x, y)
    sr, sp = scipy_stats.spearmanr(x, y)
    return CorrelationResult(
        x_col=x_col, y_col=y_col, n=n,
        pearson_r=round(float(pr), 4), pearson_p=round(float(pp), 6),
        spearman_rho=round(float(sr), 4), spearman_p=round(float(sp), 6),
        mencukupi=True,
        catatan="Korelasi tidak membuktikan hubungan sebab-akibat.",
    )


def linear_regression(df: pd.DataFrame, x_col: str, y_col: str) -> RegressionResult:
    """Regresi linear sederhana Y ~ X dengan uji signifikansi kemiringan."""
    sub = _clean_pair(df, x_col, y_col)
    n = int(len(sub))
    if n < MIN_OBSERVATIONS:
        return RegressionResult(
            x_col=x_col, y_col=y_col, n=n, intercept=None, slope=None,
            r_squared=None, slope_p=None, mencukupi=False,
            catatan=f"Hanya {n} observasi (minimal {MIN_OBSERVATIONS} diperlukan).",
        )
    x = sub[x_col].to_numpy(dtype=float)
    y = sub[y_col].to_numpy(dtype=float)
    slope, intercept, r_value, p_value, _std_err = scipy_stats.linregress(x, y)
    return RegressionResult(
        x_col=x_col, y_col=y_col, n=n,
        intercept=round(float(intercept), 6), slope=round(float(slope), 6),
        r_squared=round(float(r_value ** 2), 4),
        slope_p=round(float(p_value), 6),
        mencukupi=True,
        catatan=(
            "Regresi observasional tidak membuktikan kausalitas; hasil dipengaruhi "
            "faktor lain yang tidak dimodelkan (kemiskinan, kepadatan, pendidikan)."
        ),
    )


def regression_scatter_data(
    df: pd.DataFrame, x_col: str, y_col: str, n_points: int = 60
) -> tuple[list[float], list[float], list[float], list[float]]:
    """Data scatter + garis tren regresi untuk divisualisasikan.

    Mengembalikan (x, y, x_line, y_line). Kosong bila data tidak cukup.
    """
    sub = _clean_pair(df, x_col, y_col)
    if len(sub) < MIN_OBSERVATIONS:
        return [], [], [], []
    reg = linear_regression(df, x_col, y_col)
    if not reg.mencukupi:
        return [], [], [], []
    x = sub[x_col].to_numpy(dtype=float)
    y = sub[y_col].to_numpy(dtype=float)
    x_min, x_max = float(x.min()), float(x.max())
    xs = np.linspace(x_min, x_max, n_points)
    ys = reg.intercept + reg.slope * xs
    return (
        [round(float(v), 4) for v in x],
        [round(float(v), 4) for v in y],
        [round(float(v), 4) for v in xs],
        [round(float(v), 4) for v in ys],
    )


def trend_by_year(df: pd.DataFrame, value_col: str, year_col: str = "tahun") -> pd.DataFrame:
    """Agregasi nilai per tahun untuk grafik tren."""
    if df.empty or value_col not in df.columns or year_col not in df.columns:
        return pd.DataFrame()
    sub = df[[year_col, value_col]].copy()
    sub[year_col] = pd.to_numeric(sub[year_col], errors="coerce")
    sub[value_col] = pd.to_numeric(sub[value_col], errors="coerce")
    sub = sub.dropna()
    if sub.empty:
        return pd.DataFrame()
    return (
        sub.groupby(year_col)[value_col]
        .agg(["mean", "sum", "count"])
        .rename(columns={"mean": f"rata_rata_{value_col}", "sum": f"total_{value_col}", "count": "jumlah_wilayah"})
        .reset_index()
        .sort_values(year_col)
    )


def interpret_correlation(r: float | None) -> str:
    """Interpretasi kekuatan & arah korelasi (deskriptif, non-kausal)."""
    if r is None:
        return "Tidak dapat dihitung."
    a = abs(r)
    if a < 0.3:
        kekuatan = "lemah"
    elif a < 0.7:
        kekuatan = "sedang"
    else:
        kekuatan = "kuat"
    arah = "positif" if r >= 0 else "negatif"
    return f"Korelasi {kekuatan} dan {arah} (r = {r:.3f})."
