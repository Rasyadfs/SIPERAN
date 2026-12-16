"""Halaman 2 — Profil Wilayah: pencarian, perbandingan, grafik gender/tren."""

from __future__ import annotations

import difflib
import html as html_lib

import pandas as pd
import plotly.express as px
import streamlit as st

from src.ui_common import (
    AppContext,
    recommendation_expander,
    render_section_header,
    render_stat_grid,
    style_plotly_fig,
    tahun_label_kabkota,
    zone_badge_html,
)


def _search_select(names: list[str], level_label: str, placeholder: str, key_prefix: str) -> str | None:
    c1, c2 = st.columns([1.15, 1.85])
    with c1:
        query = st.text_input(f"Cari {level_label}:", placeholder=placeholder, key=f"{key_prefix}_q").strip()
    filtered = [n for n in names if query.lower() in n.lower()] if query else names
    if query and not filtered:
        with c2:
            st.warning(f"Wilayah **'{query}'** tidak ditemukan dalam dataset BPS (sistem tidak membuat asumsi otomatis).")
            suggestions = difflib.get_close_matches(query, names, n=5, cutoff=0.35)
            if suggestions:
                st.info("Mungkin yang Anda maksud: " + ", ".join(f"**{s}**" for s in suggestions))
        return None
    if len(filtered) == 1 and query:
        with c2:
            st.markdown(
                f'<div style="padding-top:1.85rem"><span class="section-tag">Terpilih otomatis: {html_lib.escape(filtered[0])}</span></div>',
                unsafe_allow_html=True,
            )
        return filtered[0]
    with c2:
        return st.selectbox(f"Pilih {level_label}:", options=filtered, key=f"{key_prefix}_sel")


def _profile_kabkota(ctx: AppContext) -> None:
    df = ctx.df_kab
    tahun = tahun_label_kabkota(ctx.bundle)
    names = sorted(df["kabupaten_kota"].astype(str).tolist())
    selected = _search_select(names, "kabupaten/kota", "cth: Kota Bekasi, Medan, Makassar", "prof_kab")
    if not selected:
        return
    row = df[df["kabupaten_kota"] == selected].iloc[0]
    prov_parent = str(row["provinsi"])
    prov_df = df[df["provinsi"] == prov_parent]
    prov_avg = float(prov_df["tpt_total"].mean())
    nas_avg = float(ctx.bundle.nasional_2025.get("tpt_total_2025", 0.0))
    rank = int((prov_df["tpt_total"] > float(row["tpt_total"])).sum()) + 1

    st.markdown(
        f'<div class="region-spotlight">'
        f'<div><h3>{html_lib.escape(selected)}</h3>'
        f'<div class="region-meta-sub">Provinsi {html_lib.escape(prov_parent)} &bull; Dataset BPS {tahun} &bull; Peringkat {rank} dari {len(prov_df)} wilayah</div></div>'
        f'<div>{zone_badge_html(str(row["zona"]))}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    delta_nas = float(row["tpt_total"]) - nas_avg
    render_stat_grid([
        {
            "label": "TPT Total",
            "value": f"{float(row['tpt_total']):.2f}%",
            "sub": f"Rata-rata provinsi: {prov_avg:.2f}%",
            "accent": "#153B65",
            "icon_bg": "#EAF2FA",
            "icon_color": "#153B65",
            "icon": "pin",
            "spark": "bars",
            "spark_color": "#2879B9",
        },
        {
            "label": "TPT Laki-Laki",
            "value": f"{float(row['tpt_laki_laki']):.2f}%",
            "sub": f"Dataset {tahun}",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "users",
            "spark": "bars",
            "spark_color": "#55A9DC",
        },
        {
            "label": "TPT Perempuan",
            "value": f"{float(row['tpt_perempuan']):.2f}%",
            "sub": f"Selisih P−L: {float(row['tpt_perempuan']) - float(row['tpt_laki_laki']):+.2f} poin",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "users",
            "spark": "bars",
            "spark_color": "#55A9DC",
        },
        {
            "label": "Nasional",
            "value": f"{nas_avg:.2f}%",
            "sub": f"Selisih wilayah: {delta_nas:+.2f} poin",
            "sub_color": "#DC2626" if delta_nas > 0 else "#16A34A",
            "accent": "#1D5488",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "globe",
            "spark": "line",
            "spark_color": "#2879B9",
        },
    ])

    c1, c2 = st.columns(2)
    with c1:
        comp = pd.DataFrame(
            {
                "Indikator": [f"{selected} (L)", f"{selected} (P)", f"{selected} (Total)", f"Rata-rata {prov_parent}", "Nasional"],
                "Nilai TPT (%)": [
                    float(row["tpt_laki_laki"]), float(row["tpt_perempuan"]), float(row["tpt_total"]),
                    round(prov_avg, 2), nas_avg,
                ],
            }
        )
        fig = px.bar(
            comp, x="Indikator", y="Nilai TPT (%)",
            text=comp["Nilai TPT (%)"].map(lambda v: f"{v:.2f}%"),
            color="Indikator",
            color_discrete_sequence=["#55A9DC", "#2879B9", "#153B65", "#647B93", "#94B3CE"],
            title="Perbandingan terhadap Provinsi & Nasional",
        )
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(margin=dict(t=42, b=14, l=12, r=12))
        style_plotly_fig(fig, height=340, showlegend=False)
        st.plotly_chart(fig, width="stretch")
    with c2:
        fig2 = px.histogram(
            prov_df, x="tpt_total", nbins=20,
            color_discrete_sequence=["#2879B9"],
            title=f"Posisi {selected} di antara {len(prov_df)} wilayah {prov_parent}",
        )
        fig2.add_vline(x=float(row["tpt_total"]), line_dash="dash", line_color="#153B65", line_width=2.5,
                       annotation_text=f"{selected}: {float(row['tpt_total']):.2f}%")
        fig2.update_layout(margin=dict(t=42, b=14, l=12, r=12), xaxis_title="TPT (%)", yaxis_title="Jumlah wilayah")
        style_plotly_fig(fig2, height=340)
        st.plotly_chart(fig2, width="stretch")

    st.caption(f"Peringkat TPT di {prov_parent}: **{rank} dari {len(prov_df)}** wilayah.")
    recommendation_expander(row, "kabkota")


def _profile_provinsi(ctx: AppContext) -> None:
    df = ctx.df_prov
    names = sorted(df["provinsi"].astype(str).tolist())
    selected = _search_select(names, "provinsi", "cth: Jawa Barat, Bali, Papua", "prof_prov")
    if not selected:
        return
    row = df[df["provinsi"] == selected].iloc[0]

    st.markdown(
        f'<div class="region-spotlight">'
        f'<div><h3>Provinsi {html_lib.escape(selected)}</h3>'
        f'<div class="region-meta-sub">Kepulauan {html_lib.escape(str(row.get("pulau", "-")))} &bull; Ibu Kota: {html_lib.escape(str(row.get("ibu_kota", "-")))}</div></div>'
        f'<div>{zone_badge_html(str(row["zona"]))}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    delta_26 = float(row.get("perubahan_2026", 0))
    render_stat_grid([
        {
            "label": f"TPT {ctx.label_periode_prov}",
            "value": f"{float(row[ctx.kolom_prov_tpt]):.2f}%",
            "sub": "Acuan Klasterisasi",
            "accent": "#153B65",
            "icon_bg": "#EAF2FA",
            "icon_color": "#153B65",
            "icon": "globe",
            "spark": "bars",
            "spark_color": "#153B65",
        },
        {
            "label": "TPT Feb 2026",
            "value": f"{float(row.get('tpt_februari_2026', 0)):.2f}%",
            "sub": "Periode Semester I",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "chart",
            "spark": "bars",
            "spark_color": "#55A9DC",
        },
        {
            "label": "TPT Agu 2026",
            "value": f"{float(row.get('tpt_agustus_2026', 0)):.2f}%",
            "sub": f"Perubahan: {delta_26:+.2f} poin",
            "sub_color": "#DC2626" if delta_26 > 0 else "#16A34A",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "trending",
            "spark": "line",
            "spark_color": "#2879B9",
        },
        {
            "label": "TPT Perempuan 2025",
            "value": f"{float(row.get('tpt_perempuan_2025', 0)):.2f}%",
            "sub": f"Laki-Laki: {float(row.get('tpt_laki_laki_2025', 0)):.2f}%",
            "accent": "#1D5488",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "users",
            "spark": "bars",
            "spark_color": "#2879B9",
        },
    ])

    c1, c2 = st.columns(2)
    with c1:
        comp = pd.DataFrame(
            {
                "Periode": [f"{selected} Feb", f"{selected} Agu", "Nasional Feb", "Nasional Agu"],
                "Nilai TPT (%)": [
                    float(row.get("tpt_februari_2026", 0)), float(row.get("tpt_agustus_2026", 0)),
                    float(ctx.bundle.nasional_2026.get("tpt_februari_2026", 0)),
                    float(ctx.bundle.nasional_2026.get("tpt_agustus_2026", 0)),
                ],
            }
        )
        fig = px.bar(
            comp, x="Periode", y="Nilai TPT (%)",
            text=comp["Nilai TPT (%)"].map(lambda v: f"{v:.2f}%"),
            color="Periode",
            color_discrete_sequence=["#55A9DC", "#2879B9", "#647B93", "#153B65"],
            title="Tren TPT 2026 vs Nasional",
        )
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(margin=dict(t=42, b=14, l=12, r=12))
        style_plotly_fig(fig, height=340, showlegend=False)
        st.plotly_chart(fig, width="stretch")
    with c2:
        if "tpt_laki_laki_2025" in df.columns and "tpt_perempuan_2025" in df.columns:
            fig2 = px.scatter(
                df, x="tpt_laki_laki_2025", y="tpt_perempuan_2025", hover_name="provinsi",
                color_discrete_sequence=["#647B93"],
                title="Posisi Gender TPT antar-Provinsi (2025)",
            )
            fig2.update_traces(marker=dict(size=8, opacity=0.65))
            fig2.add_scatter(
                x=[float(row.get("tpt_laki_laki_2025", 0))], y=[float(row.get("tpt_perempuan_2025", 0))],
                mode="markers", marker=dict(size=14, color="#2879B9", line=dict(width=2.5, color="#153B65")),
                name=selected,
            )
            fig2.update_layout(margin=dict(t=42, b=14, l=12, r=12), xaxis_title="TPT Laki-Laki (%)", yaxis_title="TPT Perempuan (%)")
            style_plotly_fig(fig2, height=340)
            st.plotly_chart(fig2, width="stretch")

    recommendation_expander(row, "provinsi")


def render_profile_page(ctx: AppContext) -> None:
    render_section_header(
        "Pemilihan & Pencarian Wilayah",
        "Pilih tingkat wilayah (Kabupaten/Kota atau Provinsi) untuk melihat profil statistik dan rekomendasi kebijakan.",
        badge="Profil Detail",
    )
    level = st.radio("Tingkat Wilayah:", ["Kabupaten/Kota", "Provinsi"], horizontal=True, key="prof_level")
    if level == "Kabupaten/Kota":
        _profile_kabkota(ctx)
    else:
        _profile_provinsi(ctx)
