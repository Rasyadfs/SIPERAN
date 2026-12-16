"""Halaman Analisis — Statistik, Gender, Tren & Evaluasi K-Means."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from src.clustering import (
    FEATURE_KABKOTA,
    RED_ZONE,
    YELLOW_ZONE,
    GREEN_ZONE,
    evaluate_kmeans_k,
)
from src.ui_common import (
    AppContext,
    render_section_header,
    render_stat_grid,
    render_styled_table,
    style_plotly_fig,
    tahun_label_kabkota,
)


def _dashboard_section(ctx: AppContext) -> None:
    render_section_header(
        "1. Dashboard Statistik Pengangguran Nasional",
        f"Sumber: BPS — TPT Provinsi ({ctx.label_periode_prov}) & TPT Kab/Kota menurut Jenis Kelamin ({tahun_label_kabkota(ctx.bundle)}).",
        badge="Statistik BPS",
    )
    df_kab = ctx.df_kab
    df_prov = ctx.df_prov
    n26 = ctx.bundle.nasional_2026
    n25 = ctx.bundle.nasional_2025

    top_prov = df_prov.loc[df_prov[ctx.kolom_prov_tpt].idxmax()] if len(df_prov) else None
    bot_prov = df_prov.loc[df_prov[ctx.kolom_prov_tpt].idxmin()] if len(df_prov) else None
    top_kab = df_kab.loc[df_kab["tpt_total"].idxmax()] if len(df_kab) else None

    render_stat_grid([
        {
            "label": "Provinsi Dianalisis",
            "value": f"{len(df_prov)}",
            "sub": "Cakupan Nasional",
            "sub_color": "#2879B9",
            "accent": "#153B65",
            "icon_bg": "#EAF2FA",
            "icon_color": "#153B65",
            "icon": "layers",
            "spark": "bars",
            "spark_color": "#55A9DC",
        },
        {
            "label": "Kabupaten/Kota Dianalisis",
            "value": f"{len(df_kab)}",
            "sub": f"Dataset {tahun_label_kabkota(ctx.bundle)}",
            "sub_color": "#2879B9",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "pin",
            "spark": "bars",
            "spark_color": "#2879B9",
        },
        {
            "label": f"TPT Nasional {ctx.label_periode_prov}",
            "value": f"{n26.get('tpt_agustus_2026', 0):.2f}%",
            "sub": "Tingkat Provinsi",
            "sub_color": "#1D5488",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "globe",
            "spark": "line",
            "spark_color": "#2879B9",
        },
        {
            "label": "TPT Nasional 2025 (Kab/Kota)",
            "value": f"{n25.get('tpt_total_2025', 0):.2f}%",
            "sub": "Acuan Kab/Kota",
            "sub_color": "#1D5488",
            "accent": "#1D5488",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "chart",
            "spark": "line",
            "spark_color": "#55A9DC",
        },
    ])

    render_stat_grid([
        {
            "label": "Provinsi TPT Tertinggi",
            "value": f"{float(top_prov[ctx.kolom_prov_tpt]):.2f}%" if top_prov is not None else "-",
            "sub": str(top_prov["provinsi"])[:26] if top_prov is not None else "-",
            "sub_color": "#DC2626",
            "accent": "#DC2626",
            "icon_bg": "#FEF2F2",
            "icon_color": "#DC2626",
            "icon": "trending",
        },
        {
            "label": "Provinsi TPT Terendah",
            "value": f"{float(bot_prov[ctx.kolom_prov_tpt]):.2f}%" if bot_prov is not None else "-",
            "sub": str(bot_prov["provinsi"])[:26] if bot_prov is not None else "-",
            "sub_color": "#16A34A",
            "accent": "#16A34A",
            "icon_bg": "#F0FDF4",
            "icon_color": "#16A34A",
            "icon": "check",
        },
        {
            "label": "Kab/Kota TPT Tertinggi",
            "value": f"{float(top_kab['tpt_total']):.2f}%" if top_kab is not None else "-",
            "sub": str(top_kab["kabupaten_kota"])[:26] if top_kab is not None else "-",
            "sub_color": "#DC2626",
            "accent": "#DC2626",
            "icon_bg": "#FEF2F2",
            "icon_color": "#DC2626",
            "icon": "alert",
        },
        {
            "label": "Rata-rata TPT Kab/Kota",
            "value": f"{float(df_kab['tpt_total'].mean()):.2f}%",
            "sub": f"Median: {float(df_kab['tpt_total'].median()):.2f}%",
            "sub_color": "#1D5488",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "chart",
            "spark": "line",
            "spark_color": "#2879B9",
        },
    ])

    zone_meta = [
        (RED_ZONE, "#DC2626", "#FEF2F2", "#DC2626", "alert"),
        (YELLOW_ZONE, "#EAB308", "#FEFCE8", "#CA8A04", "shield"),
        (GREEN_ZONE, "#16A34A", "#F0FDF4", "#16A34A", "check"),
    ]
    z_cards = []
    for zona, accent, ibg, icolor, icon_k in zone_meta:
        n = int((df_prov["zona"] == zona).sum())
        pct = f"{n / len(df_prov) * 100:.0f}% dari {len(df_prov)} provinsi" if len(df_prov) else "-"
        z_cards.append({
            "label": f"Zona {zona.split()[0]} (Provinsi)",
            "value": f"{n}",
            "sub": pct,
            "sub_color": icolor,
            "accent": accent,
            "icon_bg": ibg,
            "icon_color": icolor,
            "icon": icon_k,
        })
    render_stat_grid(z_cards)


def _gender_section(ctx: AppContext) -> None:
    render_section_header(
        "2. Analisis TPT Laki-Laki vs Perempuan",
        "Perbandingan tingkat pengangguran terbuka menurut jenis kelamin pada dataset BPS Agustus 2025.",
        badge="Disparitas Gender",
    )
    df = ctx.df_kab
    sub = df[["kabupaten_kota", "provinsi", "tpt_laki_laki", "tpt_perempuan", "tpt_total", "zona"]].dropna(
        subset=["tpt_laki_laki", "tpt_perempuan"]
    )
    if sub.empty:
        st.info("Data gender belum tersedia.")
        return
    sub = sub.copy()
    sub["selisih_p_l"] = sub["tpt_perempuan"] - sub["tpt_laki_laki"]

    render_stat_grid([
        {
            "label": "Rata-rata TPT Laki-Laki",
            "value": f"{sub['tpt_laki_laki'].mean():.2f}%",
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
            "value": f"{sub['tpt_perempuan'].mean():.2f}%",
            "sub": "Kab/Kota BPS 2025",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "users",
            "spark": "bars",
            "spark_color": "#55A9DC",
        },
        {
            "label": "Selisih Rata-rata (P−L)",
            "value": f"{sub['selisih_p_l'].mean():+.2f} poin",
            "sub": "Perempuan dikurangi Laki-Laki",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "chart",
            "spark": "line",
            "spark_color": "#2879B9",
        },
        {
            "label": "TPT Perempuan > Laki-Laki",
            "value": f"{int((sub['selisih_p_l'] > 0).sum())}",
            "sub": f"dari {len(sub)} wilayah",
            "accent": "#EAB308",
            "icon_bg": "#FEFCE8",
            "icon_color": "#CA8A04",
            "icon": "pin",
            "spark": "bars",
            "spark_color": "#EAB308",
        },
    ])

    fig = px.scatter(
        sub, x="tpt_laki_laki", y="tpt_perempuan", color="zona",
        color_discrete_map={
            RED_ZONE: "#DC2626", YELLOW_ZONE: "#EAB308", GREEN_ZONE: "#16A34A",
        },
        hover_data=["kabupaten_kota", "provinsi", "tpt_total", "selisih_p_l"],
        labels={"tpt_laki_laki": "TPT Laki-Laki (%)", "tpt_perempuan": "TPT Perempuan (%)"},
        title="TPT Laki-Laki vs Perempuan per Kabupaten/Kota (warna = zona)",
    )
    lim = max(sub["tpt_laki_laki"].max(), sub["tpt_perempuan"].max()) * 1.05
    fig.add_shape(type="line", x0=0, y0=0, x1=lim, y1=lim,
                  line=dict(dash="dash", color="#94A3B8", width=1.5))
    fig.update_traces(marker=dict(size=8, opacity=0.82, line=dict(width=0.6, color="#FFFFFF")))
    fig.update_layout(margin=dict(t=42, b=14, l=12, r=12), legend_title_text="Zona")
    style_plotly_fig(fig, height=440)
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "Titik di atas garis putus-putus berarti TPT perempuan lebih tinggi. "
        "Data gender mengacu periode Agustus 2025 sesuai dataset BPS."
    )

    c1, c2 = st.columns(2)
    with c1:
        top_p = sub.nlargest(8, "tpt_perempuan").sort_values("tpt_perempuan")
        fig1 = px.bar(top_p, x="tpt_perempuan", y="kabupaten_kota", orientation="h",
                      color="zona", color_discrete_map={
                          RED_ZONE: "#DC2626", YELLOW_ZONE: "#EAB308", GREEN_ZONE: "#16A34A"},
                      text=top_p["tpt_perempuan"].map(lambda v: f"{v:.2f}%"),
                      title="8 Wilayah TPT Perempuan Tertinggi",
                      labels={"tpt_perempuan": "TPT (%)", "kabupaten_kota": ""})
        fig1.update_traces(textposition="outside", cliponaxis=False)
        fig1.update_layout(margin=dict(t=42, b=12, l=10, r=42))
        style_plotly_fig(fig1, height=340, showlegend=False)
        st.plotly_chart(fig1, width="stretch")
    with c2:
        gap = sub.reindex(sub["selisih_p_l"].abs().sort_values(ascending=False).index).head(8)
        fig2 = px.bar(gap, x="selisih_p_l", y="kabupaten_kota", orientation="h",
                      color="selisih_p_l", color_continuous_scale="RdBu_r",
                      color_continuous_midpoint=0,
                      text=gap["selisih_p_l"].map(lambda v: f"{v:+.2f}"),
                      title="8 Wilayah dengan Kesenjangan Gender Terbesar",
                      labels={"selisih_p_l": "Selisih TPT (P−L, poin)", "kabupaten_kota": ""})
        fig2.update_traces(textposition="outside", cliponaxis=False)
        fig2.update_layout(margin=dict(t=42, b=12, l=10, r=42),
                           coloraxis_colorbar=dict(title="Poin"))
        style_plotly_fig(fig2, height=340)
        st.plotly_chart(fig2, width="stretch")


def _trend_section(ctx: AppContext) -> None:
    render_section_header(
        "3. Analisis Tren TPT",
        "Dinamika perubahan TPT antar-periode 2026 dan peringkat TPT seluruh provinsi pada periode terpilih.",
        badge="Tren 2026",
    )
    df = ctx.df_prov
    st.markdown("**a. Tren provinsi 2026 (Februari → Agustus)**")
    trend = df[["provinsi", "tpt_februari_2026", "tpt_agustus_2026", "perubahan_2026"]].copy()
    trend = trend.sort_values("perubahan_2026", ascending=False)
    fig = px.bar(
        trend, x="provinsi", y="perubahan_2026",
        color="perubahan_2026", color_continuous_scale="RdYlGn_r",
        color_continuous_midpoint=0,
        labels={"provinsi": "", "perubahan_2026": "Perubahan TPT (poin)"},
        title="Perubahan TPT Februari → Agustus 2026 per Provinsi",
    )
    fig.update_layout(margin=dict(t=42, b=45, l=10, r=10),
                      xaxis_tickangle=-55, coloraxis_colorbar=dict(title="Poin"))
    style_plotly_fig(fig, height=400)
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "Batang hijau = TPT turun (membaik), merah = TPT naik (memburuk)."
    )

    st.markdown("**b. Perbandingan TPT antar-provinsi (periode terpilih)**")
    tpt_col = ctx.kolom_prov_tpt
    fig2 = px.bar(
        df.sort_values(tpt_col), x=tpt_col, y="provinsi", orientation="h",
        color="zona", color_discrete_map={
            RED_ZONE: "#DC2626", YELLOW_ZONE: "#EAB308", GREEN_ZONE: "#16A34A"},
        labels={tpt_col: "TPT (%)", "provinsi": ""},
        title=f"TPT per Provinsi — {ctx.label_periode_prov}",
    )
    fig2.update_layout(margin=dict(t=42, b=14, l=10, r=16))
    style_plotly_fig(fig2, height=620, showlegend=False)
    st.plotly_chart(fig2, width="stretch")


def _kmeans_eval_section(ctx: AppContext) -> None:
    render_section_header(
        "4. Evaluasi K-Means (Elbow Method & Silhouette Score)",
        "Membandingkan kualitas klaster untuk k = 2..8 pada fitur multi-variat yang sama dengan klasterisasi aktif (StandardScaler + K-Means).",
        badge="Validasi Klaster",
    )
    is_prov = st.toggle("Tingkat provinsi", value=False, key="kmeans_eval_level")
    df_aktif = ctx.df_prov if is_prov else ctx.df_kab
    if is_prov:
        feat = [ctx.kolom_prov_tpt] + [c for c in
               ["tpt_laki_laki_2025", "tpt_perempuan_2025", "selisih_gender_2025", "perubahan_2026"]
               if c in df_aktif.columns]
    else:
        feat = FEATURE_KABKOTA
    try:
        ev = evaluate_kmeans_k(df_aktif, feat)
    except Exception as exc:
        st.error(f"Evaluasi gagal: {exc}")
        return
    c1, c2 = st.columns(2)
    with c1:
        fig = px.line(ev, x="k", y="inertia", markers=True,
                      title="Elbow Method (Inertia)", labels={"k": "Jumlah Klaster (k)", "inertia": "Inertia"})
        fig.update_traces(line=dict(color="#1D5488", width=3), marker=dict(size=8, color="#55A9DC", line=dict(width=1.5, color="#153B65")))
        fig.update_layout(margin=dict(t=42, b=14, l=12, r=12))
        style_plotly_fig(fig, height=320)
        st.plotly_chart(fig, width="stretch")
    with c2:
        fig2 = px.line(ev, x="k", y="silhouette", markers=True,
                       title="Silhouette Score per k", labels={"k": "Jumlah Klaster (k)", "silhouette": "Silhouette"})
        fig2.update_traces(line=dict(color="#2879B9", width=3), marker=dict(size=8, color="#153B65", line=dict(width=1.5, color="#55A9DC")))
        fig2.update_layout(margin=dict(t=42, b=14, l=12, r=12), yaxis=dict(range=[0, 1]))
        style_plotly_fig(fig2, height=320)
        st.plotly_chart(fig2, width="stretch")

    render_styled_table(ev)
    best = ev.loc[ev["silhouette"].idxmax()]
    st.caption(
        f"Silhouette tertinggi pada **k={int(best['k'])}** ({best['silhouette']:.3f}). "
        "Aplikasi tetap memakai k=3 (Zona Kerentanan Pengangguran Rendah/Sedang/Tinggi) "
        "sesuai rancangan; grafik ini membantu menilai apakah pemisahan 3 zona cukup bermakna."
    )


def render_analysis_page(ctx: AppContext) -> None:
    _dashboard_section(ctx)
    st.divider()
    _gender_section(ctx)
    st.divider()
    _trend_section(ctx)
    st.divider()
    _kmeans_eval_section(ctx)
