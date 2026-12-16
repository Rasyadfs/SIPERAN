"""Halaman 1 — Peta Utama: peta Leaflet zona kerentanan + kartu detail wilayah."""

from __future__ import annotations

import html as html_lib
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.components.v1 import declare_component

from src.clustering import (
    GREEN_ZONE,
    RED_ZONE,
    YELLOW_ZONE,
    ZONE_COLORS,
    ZONE_LABELS_ID,
    ZONE_ORDER,
)
from src.ui_common import (
    AppContext,
    recommendation_expander,
    render_kpi_cards_buttons,
    render_section_header,
    render_styled_table,
    style_plotly_fig,
    tahun_label_kabkota,
    zone_badge_html,
)

ZONE_TANPA_DATA = "Tanpa Data"
ZONE_TAMPA_PETA = "Tanpa Bentuk Peta"
MAP_COLORS = {**ZONE_COLORS, ZONE_TANPA_DATA: "#D1D5DB", ZONE_TAMPA_PETA: "#E5E7EB"}
MAP_LABELS = {**ZONE_LABELS_ID, ZONE_TANPA_DATA: "Tanpa data", ZONE_TAMPA_PETA: "Peta tidak tersedia"}

# Transparansi default polygon zona (diadaptif terhadap zoom di sisi klien).
ZONE_FILL_OPACITY = 0.45


def _apply_filters(
    map_df: pd.DataFrame,
    zona_filter: list[str],
    prov_filter: str | None,
    search: str,
    name_col: str,
) -> pd.DataFrame:
    out = map_df.copy()
    if zona_filter:
        out["zona_tampil"] = out["zona"].where(out["zona"].isin(zona_filter), ZONE_TANPA_DATA)
    else:
        out["zona_tampil"] = ZONE_TANPA_DATA
    if prov_filter and prov_filter != "Semua Provinsi" and "provinsi" in out.columns:
        out.loc[out["provinsi"] != prov_filter, "zona_tampil"] = ZONE_TANPA_DATA
    if search:
        mask = out[name_col].astype(str).str.contains(search, case=False, na=False)
        if "provinsi" in out.columns:
            mask |= out["provinsi"].astype(str).str.contains(search, case=False, na=False)
        out.loc[~mask, "zona_tampil"] = ZONE_TANPA_DATA
    out["label_zona_tampil"] = out["zona_tampil"].map(MAP_LABELS).fillna(out["zona_tampil"])
    return out


# Kolom data opsional yang ditampilkan di popup wilayah (label -> deteksi satuan %).
_POPUP_VALUE_COLS: dict[str, str] = {
    "tpt_total": "TPT Total",
    "tpt_laki_laki": "TPT Laki-Laki",
    "tpt_perempuan": "TPT Perempuan",
    "selisih_gender": "Selisih Gender",
    "tahun_data": "Tahun Data",
    "tpt_februari_2026": "TPT Februari 2026",
    "tpt_agustus_2026": "TPT Agustus 2026",
    "tpt_laki_laki_2025": "TPT Laki-Laki 2025",
    "tpt_perempuan_2025": "TPT Perempuan 2025",
    "perubahan_2026": "Perubahan TPT",
    "pulau": "Kepulauan",
}


def _esc(value: object) -> str:
    return html_lib.escape(str(value), quote=True)


def _fmt_value(col: str, value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if col in ("tahun_data",):
            return str(int(value))
        text = f"{float(value):.2f}"
        if col.startswith("tpt") or col.startswith("tpak") or col == "selisih_gender" or col == "perubahan_2026":
            text += "%"
        return text
    return str(value)


def _popup_html(row: pd.Series, footer_html: str = "") -> str:
    """HTML popup Leaflet untuk satu wilayah."""
    nama = _esc(row.get("nama_wilayah", "-"))
    zona_label = _esc(row.get("label_zona_tampil", row.get("zona_tampil", "-")))
    zona_color = MAP_COLORS.get(str(row.get("zona_tampil", "")), "#6B7280")
    prov_html = ""
    if pd.notna(row.get("provinsi")) and str(row.get("provinsi", "")) not in ("", "nan"):
        prov_html = f'<div style="font-size:11px;color:#94A3B8;margin-top:2px">{_esc(row["provinsi"])}</div>'

    rows_html: list[str] = []
    for col, label in _POPUP_VALUE_COLS.items():
        if col not in row.index:
            continue
        text = _fmt_value(col, row.get(col))
        if text is None or text in ("", "nan"):
            continue
        rows_html.append(
            f'<div style="display:flex;justify-content:space-between;align-items:center;'
            f'gap:14px;padding:3.5px 0;border-bottom:1px solid #EAF2FA">'
            f'<span style="color:#647B93;font-size:12px">{_esc(label)}</span>'
            f'<b style="color:#19334F;font-size:12px;font-variant-numeric:tabular-nums">{_esc(text)}</b>'
            f'</div>'
        )

    return (
        f'<div style="font-family:Inter,Segoe UI,Arial,sans-serif;min-width:240px;'
        f'border-radius:11px;overflow:hidden;margin:-4px -6px">'
        f'<div style="background:linear-gradient(125deg,#153B65,#2879B9);padding:9px 12px;color:#FFFFFF;border-bottom:2px solid #55A9DC">'
        f'<div style="font-weight:700;font-size:13.5px;line-height:1.25">{nama}</div>'
        f'{prov_html}'
        f'</div>'
        f'<div style="padding:9px 12px;background:#FFFFFF">'
        f'<div style="margin-bottom:7px">'
        f'<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;'
        f'background:{zona_color}1A;color:{zona_color};font-weight:700;border:1px solid {zona_color}55">'
        f'{zona_label}</span></div>'
        f'{"".join(rows_html)}'
        f'{footer_html}'
        f'</div></div>'
    )


_LEAFLET_COMPONENT = declare_component(
    "siperan_leaflet_map",
    path=str(Path(__file__).resolve().parents[2] / "static" / "components" / "leaflet_map"),
)


def _prov_drill_stats(ctx: AppContext) -> dict[str, dict]:
    """Statistik drill-down per provinsi: jumlah kab/kota, rata-rata TPT, sebaran zona."""
    stats: dict[str, dict] = {}
    meta = ctx.prov_map.get("meta")
    if meta is None or ctx.df_kab.empty or "provinsi" not in ctx.df_kab.columns:
        return stats
    df = ctx.df_kab
    tpt_col = "tpt_total" if "tpt_total" in df.columns else None
    tipe_col = "tipe_wilayah" if "tipe_wilayah" in df.columns else None
    for _, m in meta.iterrows():
        pid = str(m["map_id"])
        pname = str(m["provinsi_bps"])
        sub = df[df["provinsi"] == pname]
        stats[pid] = {
            "nama": pname,
            "n_kab": int((sub[tipe_col] == "Kabupaten").sum()) if tipe_col and not sub.empty else 0,
            "n_kota": int((sub[tipe_col] == "Kota").sum()) if tipe_col and not sub.empty else 0,
            "n_total": int(len(sub)),
            "avg_tpt": float(sub[tpt_col].mean()) if tpt_col and not sub.empty else None,
            "zona": sub["zona"].value_counts().to_dict() if "zona" in df.columns else {},
        }
    return stats


def _prov_drill_footer(st: dict, map_id: str) -> str:
    """Footer popup provinsi: ringkasan wilayah + tombol drill-down."""
    nama = _esc(st.get("nama", ""))
    rows = [
        f'<div style="display:flex;justify-content:space-between;gap:14px;padding:2px 0">'
        f'<span style="color:#647B93;font-size:12px">Kabupaten / Kota</span>'
        f'<b style="color:#19334F;font-size:12px">{st.get("n_kab", 0)} / {st.get("n_kota", 0)}</b></div>',
        f'<div style="display:flex;justify-content:space-between;gap:14px;padding:2px 0">'
        f'<span style="color:#647B93;font-size:12px">Total Wilayah Data</span>'
        f'<b style="color:#19334F;font-size:12px">{st.get("n_total", 0)}</b></div>',
    ]
    if st.get("avg_tpt") is not None:
        rows.append(
            f'<div style="display:flex;justify-content:space-between;gap:14px;padding:2px 0">'
            f'<span style="color:#647B93;font-size:12px">Rata-rata TPT</span>'
            f'<b style="color:#19334F;font-size:12px">{st["avg_tpt"]:.2f}%</b></div>'
        )
    zc = st.get("zona", {})
    chips = " ".join(
        f'<span style="display:inline-block;padding:1px 8px;border-radius:999px;font-size:10.5px;'
        f'background:{MAP_COLORS.get(z, "#D1D5DB")}1A;color:{MAP_COLORS.get(z, "#6B7280")};'
        f'font-weight:700;margin-right:4px">{ZONE_LABELS_ID.get(z, z)} {zc.get(z, 0)}</span>'
        for z in ZONE_ORDER
    )
    if chips:
        rows.append(f'<div style="padding:4px 0 2px">{chips}</div>')
    btn = (
        f'<button class="siperan-act" data-action="drill" data-key="{_esc(map_id)}" '
        f'data-nama="{nama}">Lihat Kabupaten/Kota &#8594;</button>'
    )
    return (
        '<div style="border-top:1px solid #EAF2FA;margin-top:8px;padding-top:8px">'
        + "".join(rows) + btn + "</div>"
    )


def _kab_detail_footer(nama_bps: str) -> str:
    """Footer popup kab/kota: tombol buka kartu detail wilayah."""
    return (
        '<div style="border-top:1px solid #EAF2FA;margin-top:8px;padding-top:8px;text-align:center">'
        f'<button class="siperan-act" data-action="detail" data-nama="{_esc(nama_bps)}">'
        'Lihat Detail Wilayah &#8594;</button></div>'
    )


def _handle_map_action(ctx: AppContext, val: object) -> None:
    """Menangani event klik dari komponen peta (drill provinsi / detail kab-kota).

    Nilai komponen persisten antar-run, jadi hanya ditindaklanjuti bila berubah
    (dibandingkan via timestamp ``ts`` yang dikirim frontend).
    """
    if not isinstance(val, dict):
        return
    if st.session_state.get("_map_action_last") == val:
        return
    st.session_state["_map_action_last"] = val
    act = val.get("action")
    if act == "drill" and val.get("key"):
        st.session_state["map_drill"] = str(val["key"])
        st.session_state["kpi_card_active"] = None
        st.rerun()
    elif act == "detail" and val.get("nama"):
        nama = str(val["nama"])
        opts = set(ctx.df_kab["kabupaten_kota"].astype(str)) if not ctx.df_kab.empty else set()
        if nama in opts:
            st.session_state["detail_kab"] = nama
            st.rerun()


_ZONE_MEMBER_TITLES = {
    "total": "Detail Seluruh Wilayah",
    RED_ZONE: "Daftar Wilayah Red Zone",
    YELLOW_ZONE: "Daftar Wilayah Yellow Zone",
    GREEN_ZONE: "Daftar Wilayah Green Zone",
}

_ZONE_MEMBER_DESC = {
    "total": "Seluruh wilayah yang sudah memiliki hasil klasterisasi K-Means Multi-Fitur.",
    RED_ZONE: "Wilayah dengan zona kerentanan tinggi — indikator pengangguran & pemutihan di atas rata-rata klaster gabungan.",
    YELLOW_ZONE: "Wilayah dengan zona kerentanan sedang — profil indikator berada di posisi tengah klaster.",
    GREEN_ZONE: "Wilayah dengan zona kerentanan rendah — indikator di bawah rata-rata klaster gabungan.",
}

_ZONE_MEMBER_ORDER = {RED_ZONE: 0, YELLOW_ZONE: 1, GREEN_ZONE: 2}


def _kpi_focus_row(map_id: str, nama: str, level: str, detail_key: str) -> None:
    """Callback tombol 'Lihat di Peta': fokuskan peta & sinkron kartu detail wilayah."""
    if map_id:
        st.session_state["map_focus"] = {"level": level, "map_id": map_id, "nama": nama}
    st.session_state[detail_key] = nama


def _zone_members_df(ctx: AppContext, is_prov: bool, active_key: str) -> pd.DataFrame:
    """Dataframe anggota kartu KPI yang diklik — langsung dari hasil K-Means yang sama dengan peta."""
    df = ctx.df_prov if is_prov else ctx.df_kab
    if df.empty:
        return df
    out = df.copy()
    if active_key != "total":
        out = out[out["zona"] == active_key]
    name_col = "provinsi" if is_prov else "kabupaten_kota"
    tpt_col = ctx.kolom_prov_tpt if is_prov else "tpt_total"
    keep = [c for c in dict.fromkeys(
        [name_col, "provinsi" if not is_prov else "pulau", "zona", "label_zona", "map_id",
         tpt_col, "jarak_pusat_klaster", "alasan_zona"]
    ) if c in out.columns]
    return out[keep].reset_index(drop=True)


def _render_zone_members_panel(ctx: AppContext, is_prov: bool, active_key: str, level: str) -> None:
    """Panel daftar wilayah anggota kartu KPI: pencarian, filter, urut, paginasi, fokus peta."""
    members = _zone_members_df(ctx, is_prov, active_key)
    if members.empty:
        st.info("Tidak ada wilayah pada kategori ini.")
        return

    level_key = "prov" if is_prov else "kab"
    title = _ZONE_MEMBER_TITLES.get(active_key, "Detail Wilayah")
    desc = _ZONE_MEMBER_DESC.get(active_key, "")
    n_unit = "Provinsi" if is_prov else "Kabupaten/Kota"
    render_section_header(f"{title} ({len(members)} {n_unit})", desc, badge=level)

    name_col = "provinsi" if is_prov else "kabupaten_kota"
    tpt_col = ctx.kolom_prov_tpt if is_prov else "tpt_total"
    unit_name = "Provinsi" if is_prov else "Kabupaten/Kota"

    f1, f2, f3, f4 = st.columns([1.4, 1.2, 1.0, 0.8])
    search = f1.text_input(
        "Cari wilayah:", key=f"kpi_search_{level_key}_{active_key}",
        placeholder=f"Nama {unit_name.lower()}…",
    )
    filtered = members.copy()
    if search:
        mask = filtered[name_col].astype(str).str.contains(search, case=False, na=False)
        if not is_prov and "provinsi" in filtered.columns:
            mask |= filtered["provinsi"].astype(str).str.contains(search, case=False, na=False)
        elif is_prov and "pulau" in filtered.columns:
            mask |= filtered["pulau"].astype(str).str.contains(search, case=False, na=False)
        filtered = filtered[mask]

    if is_prov:
        if "pulau" in filtered.columns and filtered["pulau"].notna().any():
            pulau_opts = sorted(filtered["pulau"].dropna().unique().tolist())
            pulau_pick = f2.multiselect("Kepulauan:", options=pulau_opts,
                                        default=pulau_opts, key=f"kpi_pulau_{level_key}_{active_key}")
            filtered = filtered[filtered["pulau"].isin(pulau_pick)] if pulau_pick else filtered
        sort_key = None
    else:
        prov_opts = ["Semua Provinsi"] + sorted(filtered["provinsi"].dropna().unique().tolist())
        prov_pick = f2.selectbox("Provinsi:", options=prov_opts, key=f"kpi_prov_{level_key}_{active_key}")
        if prov_pick != "Semua Provinsi":
            filtered = filtered[filtered["provinsi"] == prov_pick]

    sort_mode = f3.selectbox(
        "Urutkan:",
        ["TPT Tertinggi", "TPT Terendah", "Nama A-Z", "Zona (R→G)"],
        key=f"kpi_sort_{level_key}_{active_key}",
    )
    if sort_mode == "TPT Tertinggi":
        filtered = filtered.sort_values(tpt_col, ascending=False, na_position="last")
    elif sort_mode == "TPT Terendah":
        filtered = filtered.sort_values(tpt_col, ascending=True, na_position="last")
    elif sort_mode == "Nama A-Z":
        filtered = filtered.sort_values(name_col, ascending=True)
    else:
        filtered = filtered.assign(_zo(filtered["zona"].map(_ZONE_MEMBER_ORDER).fillna(9))).sort_values(["_zo", tpt_col], ascending=[True, False]).drop(columns="_zo")

    per_page = int(f4.selectbox("Per halaman:", [15, 25, 50], index=1, key=f"kpi_pp_{level_key}_{active_key}"))
    total_rows = len(filtered)
    n_pages = max(1, -(-total_rows // per_page))
    page = st.number_input("Halaman:", min_value=1, max_value=n_pages, value=1, step=1,
                           key=f"kpi_page_{level_key}_{active_key}")
    page_df = filtered.iloc[(page - 1) * per_page: page * per_page]

    detail_key = "detail_prov" if is_prov else "detail_kab"

    def _row_html(r: pd.Series, no: int) -> str:
        nama = _esc(r.get(name_col, "-"))
        prov_span = ""
        if not is_prov and "provinsi" in r.index:
            prov_span = (
                f'<span style="color:#94A3B8;font-size:11.5px;min-width:120px">'
                f'{_esc(r.get("provinsi", "-"))}</span>'
            )
        zona_val = str(r.get("zona", ""))
        zona_html = zone_badge_html(zona_val) if zona_val in ZONE_ORDER else '<span style="color:#94A3B8;font-size:12px">-</span>'
        tpt_txt = _fmt_value(tpt_col, r.get(tpt_col)) or "-"
        jarak_txt = _fmt_value("jarak_pusat_klaster", r.get("jarak_pusat_klaster")) or "-"
        alasan = str(r.get("alasan_zona", "") or "")
        alasan_short = (alasan[:80] + "…") if len(alasan) > 80 else (alasan or "-")
        return (
            f'<div style="display:flex;align-items:center;gap:10px;padding:7px 12px;'
            f'border:1px solid #EDF2F8;border-radius:10px;background:#fff;margin-bottom:4px">'
            f'<span style="width:26px;flex-shrink:0;color:#94A3B8;font-size:12px;text-align:center">{no}</span>'
            f'<span style="flex:1.5;min-width:0;font-weight:600;color:#19334F;font-size:13px;'
            f'overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{nama}</span>'
            f'{prov_span}'
            f'<span style="flex-shrink:0">{zona_html}</span>'
            f'<span style="flex-shrink:0;min-width:64px;text-align:right;font-weight:700;'
            f'color:#153B65;font-variant-numeric:tabular-nums">{_esc(tpt_txt)}</span>'
            f'<span style="flex-shrink:0;min-width:74px;text-align:right;color:#647B93;'
            f'font-size:11.5px;font-variant-numeric:tabular-nums">{_esc(jarak_txt)}</span>'
            f'<span style="flex:1;min-width:0;color:#647B93;font-size:11px;overflow:hidden;'
            f'text-overflow:ellipsis;white-space:nowrap" title="{_esc(alasan)}">{_esc(alasan_short)}</span>'
            f'</div>'
        )

    head_cells = (
        f'<span style="flex:1.5;min-width:0">{_esc(unit_name)}</span>'
        + ('<span style="min-width:120px">Provinsi</span>' if not is_prov else "")
        + '<span>Zona</span>'
        '<span style="min-width:64px;text-align:right">TPT</span>'
        '<span style="min-width:74px;text-align:right">Jarak Klaster</span>'
        '<span style="flex:1">Detail Cluster</span>'
    )
    st.markdown(
        '<div style="display:flex;align-items:center;gap:10px;padding:6px 12px 6px 48px;'
        'font-size:11px;font-weight:700;color:#153B65;text-transform:uppercase;letter-spacing:.04em">'
        f'{head_cells}</div>',
        unsafe_allow_html=True,
    )

    start_no = (page - 1) * per_page + 1
    for j, (_, r) in enumerate(page_df.iterrows()):
        no = start_no + j
        nama_asli = str(r.get(name_col, "-"))
        mid = str(r.get("map_id", "") or "")
        c_txt, c_btn = st.columns([5, 1])
        with c_txt:
            st.markdown(_row_html(r, no), unsafe_allow_html=True)
        with c_btn:
            st.button(
                "Lihat di Peta",
                key=f"kpi_row_{level_key}_{active_key}_{no}",
                on_click=_kpi_focus_row,
                args=(mid, nama_asli, level, detail_key),
                disabled=not mid,
                use_container_width=True,
            )

    st.markdown(
        f'<div style="font-size:12px;color:#647B93;margin:2px 0 8px">'
        f'Menampilkan {len(page_df)} dari {total_rows} wilayah.</div>',
        unsafe_allow_html=True,
    )
    b1, b2 = st.columns(2)
    for col, label in ((b1, "Tutup Detail"), (b2, "Kembali ke Ringkasan")):
        with col:
            if st.button(label, key=f"kpi_close_{level_key}_{active_key}_{label[:5]}"):
                st.session_state["kpi_card_active"] = None
                st.rerun()


def _leaflet_map(
    map_df: pd.DataFrame,
    geojson: dict,
    is_prov: bool,
    show_labels: bool,
    fill_opacity: float,
    focus_map_id: str | None = None,
    view_key: str = "",
    prov_extras: dict[str, dict] | None = None,
) -> object:
    """Render peta Leaflet via custom component (event klik -> Python).

    - Tile OSM selalu di lapisan terbawah.
    - Polygon zona: fillOpacity memudar saat zoom dalam (min 35% base).
    - Label: provinsi selalu tampil; kab/kota saat zoom >= 8.
    - ``view_key`` berubah -> fitBounds dengan animasi (ganti level/drill).
    - Popup provinsi dapat membawa footer ringkasan + tombol drill-down;
      popup kab/kota membawa tombol "Lihat Detail Wilayah".
    Mengembalikan nilai event terakhir dari komponen (atau None).
    """
    info: dict[str, dict] = {}
    for _, row in map_df.iterrows():
        mid = str(row.get("map_id", ""))
        if not mid:
            continue
        color = MAP_COLORS.get(str(row.get("zona_tampil", "")), "#D1D5DB")
        footer = ""
        if is_prov and prov_extras and mid in prov_extras:
            footer = _prov_drill_footer(prov_extras[mid], mid)
        elif not is_prov:
            kn = row.get("kabupaten_kota")
            if pd.notna(kn) and str(kn).strip():
                footer = _kab_detail_footer(str(kn).strip())
        info[mid] = {
            "color": color,
            "popup": _popup_html(row, footer),
            "label": _esc(row.get("nama_wilayah", "")),
        }

    features_out = []
    for feat in geojson.get("features", []):
        fid = str(feat.get("id") or (feat.get("properties") or {}).get("id") or "")
        meta = info.get(fid)
        props = dict(feat.get("properties") or {})
        props["_color"] = meta["color"] if meta else "#E5E7EB"
        props["_popup"] = meta["popup"] if meta else "<i>Wilayah tanpa data</i>"
        props["_label"] = meta["label"] if meta else _esc(props.get("nama", ""))
        features_out.append({**feat, "properties": props})
    gj = {"type": "FeatureCollection", "features": features_out}

    label_mode = "always" if (is_prov and show_labels) else ("zoom8" if (not is_prov and show_labels) else "off")

    # Key unik per view: tiap tingkat peta (provinsi / kab-kota / drill provinsi)
    # mendapat instance iframe sendiri. Tanpa ini, perpindahan posisi DOM saat
    # drill membuat iframe di-reload dengan listener parent yang yatim.
    return _LEAFLET_COMPONENT(
        geojson=gj,
        labelMode=label_mode,
        fillOpacity=float(fill_opacity),
        focusId=focus_map_id or "",
        viewKey=view_key,
        key=f"siperan_leaflet_map::{view_key or 'default'}",
    )


def _map_df_provinsi(ctx: AppContext) -> pd.DataFrame:
    meta = ctx.prov_map["meta"][["map_id", "provinsi_bps"]].rename(columns={"provinsi_bps": "nama_wilayah"})
    cols = [
        "map_id", "provinsi", "zona", "label_zona", ctx.kolom_prov_tpt,
        "tpt_laki_laki_2025", "tpt_perempuan_2025", "perubahan_2026", "pulau",
        "tpt_februari_2026", "tpt_agustus_2026",
    ]
    cols = [c for c in dict.fromkeys(cols) if c in ctx.df_prov.columns]
    data = ctx.df_prov[cols].copy()
    data["provinsi"] = data["provinsi"].astype(str)
    out = meta.merge(data, on="map_id", how="left")
    out["nama_wilayah"] = out["nama_wilayah"].fillna(out["provinsi"]).fillna("Tanpa Data")
    out["zona"] = out["zona"].fillna(ZONE_TANPA_DATA)
    out["label_zona"] = out["label_zona"].fillna(ZONE_TANPA_DATA)
    out["label_tampil"] = out["nama_wilayah"]
    return out


def _map_df_kabkota(ctx: AppContext) -> pd.DataFrame:
    meta = ctx.kab_map["meta"][["map_id", "nama_peta", "provinsi_peta"]].rename(
        columns={"nama_peta": "nama_wilayah", "provinsi_peta": "provinsi"}
    )
    cols = [
        "map_id", "kabupaten_kota", "zona", "label_zona", "tpt_total",
        "tpt_laki_laki", "tpt_perempuan", "selisih_gender", "tahun_data",
    ]
    cols = [c for c in cols if c in ctx.df_kab.columns]
    data = ctx.df_kab[cols].copy()
    out = meta.merge(data, on="map_id", how="left")
    out["zona"] = out["zona"].fillna(ZONE_TANPA_DATA)
    out["label_zona"] = out["label_zona"].fillna(ZONE_TANPA_DATA)
    out["label_tampil"] = out["nama_wilayah"]
    return out


def _detail_card_provinsi(ctx: AppContext) -> None:
    names = sorted(ctx.df_prov["provinsi"].astype(str).tolist())
    if not names:
        return
    pilihan = st.selectbox("Pilih wilayah untuk kartu detail:", options=names, key="detail_prov")
    row = ctx.df_prov[ctx.df_prov["provinsi"] == pilihan].iloc[0]
    st.markdown(
        f'<div class="region-spotlight">'
        f'<div><h3>{_esc(pilihan)}</h3>'
        f'<div class="region-meta-sub">Kepulauan {_esc(row.get("pulau", "-"))} &bull; Ibu Kota: {_esc(row.get("ibu_kota", "-"))}</div></div>'
        f'<div>{zone_badge_html(str(row["zona"]))}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(f"TPT {ctx.label_periode_prov}", f"{float(row[ctx.kolom_prov_tpt]):.2f}%")
    m2.metric("TPT Feb 2026", f"{float(row.get('tpt_februari_2026', 0)):.2f}%")
    m3.metric("TPT Agu 2026", f"{float(row.get('tpt_agustus_2026', 0)):.2f}%", f"{float(row.get('perubahan_2026', 0)):+.2f} poin")
    m4.metric("Rata-rata Nasional Agu", f"{ctx.bundle.nasional_2026.get('tpt_agustus_2026', 0):.2f}%")
    if "alasan_zona" in row and pd.notna(row.get("alasan_zona")):
        st.info(f"**Mengapa zona ini:** {row['alasan_zona']}")
    recommendation_expander(row, "provinsi")


def _detail_card_kabkota(ctx: AppContext) -> None:
    names = sorted(ctx.df_kab["kabupaten_kota"].astype(str).tolist())
    if not names:
        return
    tahun = tahun_label_kabkota(ctx.bundle)
    pilihan = st.selectbox("Pilih kabupaten/kota untuk kartu detail:", options=names, key="detail_kab")
    row = ctx.df_kab[ctx.df_kab["kabupaten_kota"] == pilihan].iloc[0]
    st.markdown(
        f'<div class="region-spotlight">'
        f'<div><h3>{_esc(pilihan)}</h3>'
        f'<div class="region-meta-sub">Provinsi {_esc(row["provinsi"])} &bull; Dataset BPS {tahun}</div></div>'
        f'<div>{zone_badge_html(str(row["zona"]))}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    prov_avg = float(ctx.df_kab[ctx.df_kab["provinsi"] == row["provinsi"]]["tpt_total"].mean())
    nas_avg = float(ctx.bundle.nasional_2025.get("tpt_total_2025", 0))
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(f"TPT Total ({tahun})", f"{float(row['tpt_total']):.2f}%")
    m2.metric("TPT Laki-Laki", f"{float(row['tpt_laki_laki']):.2f}%")
    m3.metric("TPT Perempuan", f"{float(row['tpt_perempuan']):.2f}%")
    m4.metric("Rata-rata Nasional", f"{nas_avg:.2f}%", f"{float(row['tpt_total']) - nas_avg:+.2f} poin")
    st.caption(f"Rata-rata provinsi {row['provinsi']}: {prov_avg:.2f}% ({float(row['tpt_total']) - prov_avg:+.2f} poin)")
    if "alasan_zona" in row and pd.notna(row.get("alasan_zona")):
        st.info(f"**Mengapa zona ini:** {row['alasan_zona']}")
    recommendation_expander(row, "kabkota")


def _render_zone_charts(plot_df: pd.DataFrame, name_col: str, tpt_col: str) -> None:
    """Dua grafik pendukung: distribusi zona + 10 TPT tertinggi."""
    st.divider()
    render_section_header(
        "Ringkasan Distribusi & Peringkat TPT",
        "Perbandingan jumlah wilayah per zona kerentanan dan 10 wilayah dengan tingkat pengangguran tertinggi.",
    )
    c1, c2 = st.columns(2)
    with c1:
        counts = plot_df["zona"].value_counts().reindex(ZONE_ORDER, fill_value=0).reset_index()
        counts.columns = ["Zona", "Jumlah"]
        fig = px.bar(counts, x="Jumlah", y="Zona", orientation="h", color="Zona",
                     color_discrete_map=ZONE_COLORS, text="Jumlah",
                     title="Jumlah Wilayah per Zona Kerentanan", labels={"Zona": "", "Jumlah": "Wilayah"})
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(margin=dict(t=42, b=14, l=10, r=28), yaxis=dict(categoryorder="array", categoryarray=list(reversed(ZONE_ORDER))))
        style_plotly_fig(fig, height=290, showlegend=False)
        st.plotly_chart(fig, width="stretch")
    with c2:
        top10 = plot_df.sort_values(tpt_col, ascending=False).head(10).sort_values(tpt_col)
        fig2 = px.bar(top10, x=tpt_col, y=name_col, orientation="h", color="zona",
                      color_discrete_map=ZONE_COLORS, text=top10[tpt_col].map(lambda v: f"{v:.2f}%"),
                      title="10 Wilayah TPT Tertinggi", labels={tpt_col: "TPT (%)", name_col: ""})
        fig2.update_traces(textposition="outside", cliponaxis=False)
        fig2.update_layout(margin=dict(t=42, b=14, l=10, r=44))
        style_plotly_fig(fig2, height=340, showlegend=False)
        st.plotly_chart(fig2, width="stretch")


def _clear_drill() -> None:
    st.session_state["map_drill"] = None


def _render_drilldown_view(ctx: AppContext, drill_key: str) -> None:
    """Tampilan drill-down: provinsi -> seluruh kabupaten/kota di provinsi tsb."""
    meta = ctx.prov_map["meta"]
    m = meta[meta["map_id"] == drill_key]
    prov_name = str(m.iloc[0]["provinsi_bps"]) if not m.empty else drill_key
    stats = _prov_drill_stats(ctx).get(drill_key, {})

    # Breadcrumb: Peta Indonesia > Provinsi > (Kab/Kota terpilih)
    detail_kab = st.session_state.get("detail_kab")
    show_kab_crumb = False
    if detail_kab and not ctx.df_kab.empty:
        sub = ctx.df_kab[ctx.df_kab["kabupaten_kota"].astype(str) == str(detail_kab)]
        show_kab_crumb = bool(len(sub) and str(sub.iloc[0].get("provinsi", "")) == prov_name)
    crumbs = ['<span style="color:#647B93">Peta Indonesia</span>', f'<b style="color:#153B65">{_esc(prov_name)}</b>']
    if show_kab_crumb:
        crumbs.append(f'<span style="color:#647B93">{_esc(str(detail_kab))}</span>')
    bc_left, bc_right = st.columns([4, 1])
    with bc_left:
        st.markdown(
            '<div class="siperan-breadcrumb" style="margin-bottom:0.4rem">'
            '<div class="bc-trail">' + ' <span class="bc-sep">›</span> '.join(crumbs) + '</div></div>',
            unsafe_allow_html=True,
        )
    with bc_right:
        st.button("← Kembali ke Peta Indonesia", key="drill_back", use_container_width=True,
                  on_click=_clear_drill)

    # Kartu ringkasan provinsi
    zc = stats.get("zona", {})
    zona_txt = " &nbsp;•&nbsp; ".join(
        f'<span style="color:{MAP_COLORS.get(z, "#6B7280")};font-weight:700">{zc.get(z, 0)}</span> {ZONE_LABELS_ID.get(z, z)}'
        for z in ZONE_ORDER
    )
    avg_txt = f'{stats["avg_tpt"]:.2f}%' if stats.get("avg_tpt") is not None else "-"
    st.markdown(
        f'<div class="region-spotlight" style="margin-bottom:0.6rem">'
        f'<div><h3>{_esc(prov_name)}</h3>'
        f'<div class="region-meta-sub">Drill-down kabupaten/kota &bull; '
        f'{stats.get("n_kab", 0)} Kabupaten &bull; {stats.get("n_kota", 0)} Kota &bull; '
        f'Total {stats.get("n_total", 0)} wilayah berdata</div></div>'
        f'<div style="text-align:right"><div style="font-size:11px;color:#647B93;text-transform:uppercase;'
        f'letter-spacing:.04em">Rata-rata TPT</div><div style="font-size:20px;font-weight:800;'
        f'color:#153B65">{avg_txt}</div></div></div>',
        unsafe_allow_html=True,
    )
    if any(zc.get(z, 0) for z in ZONE_ORDER):
        st.markdown(
            f'<div style="font-size:12px;color:#647B93;margin:-0.4rem 0 0.6rem">'
            f'Distribusi zona: {zona_txt}</div>',
            unsafe_allow_html=True,
        )

    # Filter khusus drill (zona + pencarian kab/kota)
    f1, f2 = st.columns([1.6, 1.4])
    zona_opts = [ZONE_LABELS_ID[z] for z in ZONE_ORDER]
    zona_pick = f1.multiselect("Zona Kerentanan:", options=zona_opts, default=zona_opts, key="flt_zona_drill")
    zona_keys = [k for k, v in ZONE_LABELS_ID.items() if v in zona_pick]
    search = f2.text_input("Cari kabupaten/kota:", key="search_drill_kab",
                           placeholder="cth: Bekasi, Bandung")

    c_opt1, c_opt2 = st.columns([1.2, 1.8])
    with c_opt1:
        show_labels = st.checkbox(
            "Tampilkan label nama wilayah di peta", value=True, key="map_labels_drill",
            help="Label kab/kota muncul saat zoom cukup dalam (≥ level kecamatan).",
        )
    with c_opt2:
        fill_opacity = st.slider(
            "Kepadatan warna zona saat peta luas (kecil = lebih transparan)",
            min_value=0.15, max_value=0.9, value=ZONE_FILL_OPACITY, step=0.05,
            key="zone_opacity_drill",
        )

    prefix = f"{drill_key}|"
    kab_full = _map_df_kabkota(ctx)
    drill_df = kab_full[kab_full["map_id"].astype(str).str.startswith(prefix)].copy()
    filtered = _apply_filters(drill_df, zona_keys, None, search, "nama_wilayah")

    st.markdown(
        f'<div id="peta-gis" class="gis-map-header">'
        f'<div class="gis-map-title">'
        f'<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg>'
        f'<span>Peta Kabupaten/Kota — {_esc(prov_name)}</span></div>'
        f'<div class="gis-map-hint"><span class="gis-map-pill">{len(drill_df)} wilayah</span>'
        f'<span>Base Map: OpenStreetMap</span></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    drill_features = [
        f for f in ctx.kab_map["geojson"].get("features", [])
        if str(f.get("id") or (f.get("properties") or {}).get("id") or "").startswith(prefix)
    ]
    drill_gj = {"type": "FeatureCollection", "features": drill_features}

    map_val = _leaflet_map(
        filtered, drill_gj, is_prov=False,
        show_labels=show_labels, fill_opacity=fill_opacity,
        view_key=f"drill:{drill_key}",
    )
    _handle_map_action(ctx, map_val)

    st.divider()
    render_section_header(
        "Kartu Detail Wilayah",
        "Klik polygon kabupaten/kota lalu tombol \"Lihat Detail Wilayah\" pada popup, atau pilih langsung di bawah.",
        badge="Kabupaten/Kota",
    )
    _detail_card_kabkota(ctx)
    _render_zone_charts(filtered if not filtered.empty else drill_df, "nama_wilayah", "tpt_total")


def render_map_page(ctx: AppContext) -> None:
    render_section_header(
        "Ringkasan & Kontrol Pemetaan Spasial",
        "Pilih tingkat wilayah untuk menampilkan sebaran zona kerentanan pengangguran di peta GIS.",
        badge="Choropleth Interaktif",
    )

    level = st.radio("Tingkat Wilayah:", ["Provinsi", "Kabupaten/Kota"], horizontal=True, key="map_level")
    is_prov = level == "Provinsi"

    df_aktif = ctx.df_prov if is_prov else ctx.df_kab
    summary = ctx.summary_prov if is_prov else ctx.summary_kab
    map_df = _map_df_provinsi(ctx) if is_prov else _map_df_kabkota(ctx)
    geojson = ctx.prov_map["geojson"] if is_prov else ctx.kab_map["geojson"]

    if is_prov:
        tpt_nas = float(ctx.bundle.nasional_2026.get(ctx.kolom_prov_tpt, 0.0))
        kpi_label = f"TPT Nasional {ctx.label_periode_prov}"
    else:
        tpt_nas = float(ctx.bundle.nasional_2025.get("tpt_total_2025", 0.0))
        tahun = tahun_label_kabkota(ctx.bundle)
        kpi_label = f"TPT Nasional {tahun}"
    render_kpi_cards_buttons(df_aktif, tpt_nas, kpi_label)
    active_card = st.session_state.get("kpi_card_active")
    if active_card:
        _render_zone_members_panel(ctx, is_prov, active_card, level)

    with st.expander("Info Klasterisasi K-Means & Tabel Centroid", expanded=False):
        st.markdown(f"**Metode aktif:** {summary.nama_metode}")
        if hasattr(summary, "feature_cols") and summary.feature_cols:
            st.markdown("**Fitur:** " + ", ".join(summary.feature_cols))
            st.caption(
                f"Silhouette score: **{summary.silhouette:.3f}** | Inertia: **{summary.inertia:,.0f}** "
                "(semakin dekat 1 dan semakin kecil inertia, semakin rapat klaster)"
            )
            if summary.centroid_table is not None:
                render_styled_table(summary.centroid_table, badge_cols={"zona"})
        st.caption("SIPERAN hanya menggunakan K-Means Multi-Fitur (StandardScaler, k=3) sebagai metode klasterisasi.")

    # --- Drill-down provinsi -> kabupaten/kota (mode Provinsi saja) ---
    if not is_prov:
        st.session_state.pop("map_drill", None)
    drill_key = st.session_state.get("map_drill") if is_prov else None
    if drill_key:
        valid_ids = set(ctx.prov_map["meta"]["map_id"]) if ctx.prov_map else set()
        if drill_key not in valid_ids:
            drill_key = None
            st.session_state.pop("map_drill", None)
    if drill_key:
        _render_drilldown_view(ctx, drill_key)
        return

    # Filter
    f1, f2, f3 = st.columns(3)
    zona_opts = [ZONE_LABELS_ID[z] for z in ZONE_ORDER]
    zona_pick = f1.multiselect("Zona Kerentanan Pengangguran:", options=zona_opts, default=zona_opts, key=f"flt_zona_{level}")
    zona_keys = [k for k, v in ZONE_LABELS_ID.items() if v in zona_pick]
    if is_prov:
        prov_opts = ["Semua Provinsi"] + sorted(df_aktif["pulau"].dropna().unique().tolist())
        prov_pick = f2.multiselect("Kepulauan:", options=prov_opts[1:], default=prov_opts[1:], key="flt_pulau")
        map_df["provinsi"] = map_df["provinsi"].fillna("")
        pulau_map = df_aktif.set_index("provinsi")["pulau"].to_dict() if "pulau" in df_aktif.columns else {}
        map_df["pulau"] = map_df["provinsi"].map(pulau_map)
        search = f3.text_input("Cari wilayah:", key="search_prov", placeholder="cth: Jawa, Papua")
        filtered = _apply_filters(map_df, zona_keys, None, search, "nama_wilayah")
        if prov_pick:
            filtered.loc[~filtered["pulau"].isin(prov_pick), "zona_tampil"] = ZONE_TANPA_DATA
            filtered["label_zona_tampil"] = filtered["zona_tampil"].map(MAP_LABELS)
    else:
        prov_list = ["Semua Provinsi"] + sorted(df_aktif["provinsi"].dropna().unique().tolist())
        prov_pick = f2.selectbox("Provinsi:", options=prov_list, key="flt_prov_kab")
        search = f3.text_input("Cari kabupaten/kota:", key="search_kab", placeholder="cth: Bekasi, Makassar")
        filtered = _apply_filters(map_df, zona_keys, prov_pick, search, "nama_wilayah")

    c_opt1, c_opt2 = st.columns([1.2, 1.8])
    with c_opt1:
        show_labels = st.checkbox(
            "Tampilkan label nama wilayah di peta",
            value=is_prov,
            key="map_labels",
            help="Provinsi: label selalu tampil. Kabupaten/kota: label muncul saat zoom cukup dalam (≥ level kecamatan).",
        )
    with c_opt2:
        fill_opacity = st.slider(
            "Kepadatan warna zona saat peta luas (kecil = lebih transparan)",
            min_value=0.15, max_value=0.9, value=ZONE_FILL_OPACITY, step=0.05,
            key=f"zone_opacity_{level}",
        )

    match_info = ctx.prov_match_stats if is_prov else ctx.kab_match_stats
    matched_txt = f"{match_info.get('matched', len(df_aktif))}/{match_info.get('total', len(df_aktif))} wilayah tercocok"
    st.markdown(
        f'<div id="peta-gis" class="gis-map-header">'
        f'<div class="gis-map-title">'
        f'<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg>'
        f'<span>Peta Kerentanan Pengangguran &mdash; Tingkat {_esc(level)}</span></div>'
        f'<div class="gis-map-hint"><span class="gis-map-pill">{_esc(matched_txt)}</span>'
        f'<span>Base Map: OpenStreetMap (opacity adaptif saat zoom)</span></div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    focus = st.session_state.get("map_focus") or {}
    focus_map_id = focus.get("map_id") if focus.get("level") == level else None
    prov_extras = _prov_drill_stats(ctx) if is_prov else None
    map_val = _leaflet_map(
        filtered, geojson, is_prov=is_prov,
        show_labels=show_labels, fill_opacity=fill_opacity,
        focus_map_id=focus_map_id,
        view_key=f"level:{level}",
        prov_extras=prov_extras,
    )
    _handle_map_action(ctx, map_val)

    st.divider()
    render_section_header(
        "Kartu Detail Wilayah",
        "Wilayah tanpa bentuk batas (±9 kota kecil) tetap tampil lengkap pada kartu detail dan rekomendasi.",
        badge=level,
    )
    if is_prov:
        _detail_card_provinsi(ctx)
    else:
        _detail_card_kabkota(ctx)

    # Grafik pendukung (maksimal 2): distribusi zona + 10 TPT tertinggi
    name_col_df = "provinsi" if is_prov else "kabupaten_kota"
    tpt_col_df = ctx.kolom_prov_tpt if is_prov else "tpt_total"
    _render_zone_charts(df_aktif, name_col_df, tpt_col_df)
