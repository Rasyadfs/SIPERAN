"""Helper UI bersama dan sistem desain Ocean Blue Living GIS untuk aplikasi SIPERAN."""

from __future__ import annotations

import html as html_lib
import json
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.audit import AuditLogger
from src.bps_api import CONFIG_FILENAME  # noqa: F401  (referensi dokumentasi config)
from src.clustering import (
    ClusteringSummary,
    GREEN_ZONE,
    MultiClusterSummary,
    RED_ZONE,
    YELLOW_ZONE,
    ZONE_COLORS,
    ZONE_LABELS_ID,
)
from src.data_loader import BPSDatasetBundle
from src.geojson_map import build_kabkota_map, build_province_map
from src.recommendations import DISCLAIMER_AKADEMIK

PAGE_TITLE = "SIPERAN — Sistem Pemetaan Pengangguran"

# Palet warna resmi Ocean Blue Living GIS Dashboard
THEME = {
    "deep_ocean": "#153B65",
    "ocean_blue": "#1D5488",
    "royal_blue": "#2879B9",
    "sky_blue": "#55A9DC",
    "ice_blue": "#EAF2FA",
    "soft_blue": "#DCEAF6",
    "cloud_white": "#FFFFFF",
    "dark_slate": "#19334F",
    "text_secondary": "#647B93",
    "border": "#D7E4F0",
}

# Ikon SVG konsisten (stroke 2px, clean vector)
_ICONS: dict[str, str] = {
    "globe": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
    "map": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg>',
    "alert": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
    "shield": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    "check": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
    "chart": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
    "pin": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>',
    "users": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
    "trending": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg>',
    "layers": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
    "info": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
    "bot": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/><line x1="8" y1="16" x2="8.01" y2="16"/><line x1="16" y1="16" x2="16.01" y2="16"/></svg>',
    "file": '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
    "db": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>',
    "sparkles": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/></svg>',
}


def _mini_bars_svg(color: str) -> str:
    return (
        f'<svg width="64" height="36" viewBox="0 0 64 36" fill="none" aria-hidden="true">'
        f'<rect x="2" y="24" width="9" height="12" rx="2.5" fill="{color}" opacity="0.18"/>'
        f'<rect x="15" y="18" width="9" height="18" rx="2.5" fill="{color}" opacity="0.28"/>'
        f'<rect x="28" y="13" width="9" height="23" rx="2.5" fill="{color}" opacity="0.42"/>'
        f'<rect x="41" y="7" width="9" height="29" rx="2.5" fill="{color}" opacity="0.62"/>'
        f'<rect x="54" y="2" width="9" height="34" rx="2.5" fill="{color}" opacity="0.88"/>'
        f'</svg>'
    )


def _mini_line_svg(color: str) -> str:
    return (
        f'<svg width="68" height="36" viewBox="0 0 68 36" fill="none" aria-hidden="true">'
        f'<path d="M3 28 L19 20 L35 23 L50 11 L65 6 L65 34 L3 34 Z" fill="{color}" opacity="0.14"/>'
        f'<polyline points="3,28 19,20 35,23 50,11 65,6" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<circle cx="19" cy="20" r="2.5" fill="#FFFFFF" stroke="{color}" stroke-width="1.8"/>'
        f'<circle cx="50" cy="11" r="2.5" fill="#FFFFFF" stroke="{color}" stroke-width="1.8"/>'
        f'<circle cx="65" cy="6" r="3" fill="{color}"/>'
        f'</svg>'
    )


def _hero_archipelago_svg() -> str:
    """Ilustrasi dekoratif peta Indonesia bercahaya + grafik batang di sisi kanan hero."""
    return (
        '<svg class="hero-geo-art" viewBox="0 0 430 190" fill="none" aria-hidden="true">'
        '<defs>'
        '<radialGradient id="glowCyan" cx="50%" cy="50%" r="50%">'
        '<stop offset="0%" stop-color="#7DD3FC" stop-opacity="0.85"/>'
        '<stop offset="100%" stop-color="#38BDF8" stop-opacity="0"/>'
        '</radialGradient>'
        '<linearGradient id="islandGrad" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#7DD3FC" stop-opacity="0.48"/>'
        '<stop offset="100%" stop-color="#2879B9" stop-opacity="0.22"/>'
        '</linearGradient>'
        '<linearGradient id="barGrad" x1="0" y1="1" x2="0" y2="0">'
        '<stop offset="0%" stop-color="#2879B9" stop-opacity="0.25"/>'
        '<stop offset="100%" stop-color="#7DD3FC" stop-opacity="0.85"/>'
        '</linearGradient>'
        '</defs>'
        # Lengkung jaringan GIS halus
        '<path d="M36 52 Q125 18 195 62 T348 82" stroke="#7DD3FC" stroke-opacity="0.32" stroke-width="1.2" stroke-dasharray="4 4"/>'
        '<path d="M98 118 Q185 88 265 110 T382 96" stroke="#BAE6FD" stroke-opacity="0.26" stroke-width="1" stroke-dasharray="3 4"/>'
        # Siluet kepulauan Indonesia bergaya GIS
        # Sumatera
        '<path d="M26 38 L44 32 L78 68 L96 98 L88 110 L68 95 L42 66 L24 50 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.65" stroke-width="1.2"/>'
        # Jawa
        '<path d="M95 118 L128 117 L166 123 L172 132 L134 130 L98 126 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.65" stroke-width="1.2"/>'
        # Kalimantan
        '<path d="M132 54 L162 42 L188 52 L192 78 L178 96 L146 96 L130 78 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.65" stroke-width="1.2"/>'
        # Sulawesi
        '<path d="M214 54 L244 48 L246 62 L230 68 L242 84 L232 98 L216 92 L220 72 L208 64 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.65" stroke-width="1.2"/>'
        # Bali & Nusa Tenggara
        '<path d="M180 128 L208 130 L242 134 L256 128 L246 140 L214 138 L182 134 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.6" stroke-width="1.1"/>'
        # Maluku
        '<path d="M268 58 L280 54 L286 72 L272 78 Z M264 88 L282 86 L284 96 L266 96 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.55" stroke-width="1.1"/>'
        # Papua
        '<path d="M306 72 L334 68 L368 82 L386 92 L382 122 L356 118 L334 102 L310 92 L298 80 Z" fill="url(#islandGrad)" stroke="#BAE6FD" stroke-opacity="0.65" stroke-width="1.2"/>'
        # Titik-titik node geografis bercahaya
        '<circle cx="48" cy="54" r="11" fill="url(#glowCyan)"/><circle cx="48" cy="54" r="3" fill="#E0F2FE"/>'
        '<circle cx="118" cy="122" r="13" fill="url(#glowCyan)"/><circle cx="118" cy="122" r="3.4" fill="#FFFFFF"/>'
        '<circle cx="164" cy="70" r="12" fill="url(#glowCyan)"/><circle cx="164" cy="70" r="3" fill="#E0F2FE"/>'
        '<circle cx="226" cy="74" r="11" fill="url(#glowCyan)"/><circle cx="226" cy="74" r="3" fill="#E0F2FE"/>'
        '<circle cx="348" cy="92" r="14" fill="url(#glowCyan)"/><circle cx="348" cy="92" r="3.4" fill="#FFFFFF"/>'
        # Grafik batang dekoratif kanan bawah
        '<rect x="332" y="152" width="12" height="32" rx="3" fill="url(#barGrad)"/>'
        '<rect x="350" y="138" width="12" height="46" rx="3" fill="url(#barGrad)"/>'
        '<rect x="368" y="122" width="12" height="62" rx="3" fill="url(#barGrad)"/>'
        '<rect x="386" y="102" width="12" height="82" rx="3" fill="url(#barGrad)"/>'
        '<rect x="404" y="84" width="12" height="100" rx="3" fill="url(#barGrad)"/>'
        '</svg>'
    )


PAGE_META: dict[str, dict[str, str]] = {
    "Peta Utama": {
        "title": "SIPERAN",
        "subtitle_bold": "Sistem Pemetaan Pengangguran",
        "subtitle": "Pemetaan & Klasterisasi Tingkat Pengangguran Terbuka seluruh Indonesia berbasis Data Resmi BPS dengan K-Means Clustering.",
        "breadcrumb": "Peta Utama",
        "tag": "Spatial GIS Explorer",
        "cta_label": "Jelajahi Peta",
        "cta_href": "#peta-gis",
    },
    "Analisis": {
        "title": "Analisis Statistik & Klaster",
        "subtitle_bold": "Dashboard Analitik TPT & Evaluasi K-Means",
        "subtitle": "Eksplorasi ringkasan statistik nasional, disparitas gender, dinamika tren 2026, serta evaluasi Elbow Method dan Silhouette Score.",
        "breadcrumb": "Analisis",
        "tag": "Analytics & Clustering",
    },
    "Profil Wilayah": {
        "title": "Profil & Komparasi Wilayah",
        "subtitle_bold": "Intelijen Ketenagakerjaan Daerah",
        "subtitle": "Telusuri profil TPT per kabupaten/kota atau provinsi beserta posisi relatif terhadap rata-rata provinsi, nasional, dan rekomendasi kebijakan.",
        "breadcrumb": "Profil Wilayah",
        "tag": "Regional Intelligence",
    },
    "Agen SIPERAN": {
        "title": "Agen Cerdas SIPERAN",
        "subtitle_bold": "Asisten Tanya-Jawab Data Resmi BPS",
        "subtitle": "Analisis interaktif berbasis data BPS dengan verifikasi groundedness angka, memori percakapan, dan guardrail keamanan RB-01 s/d RB-06.",
        "breadcrumb": "Agen SIPERAN",
        "tag": "Grounded AI Assistant",
    },
    "Laporan & Metodologi": {
        "title": "Laporan & Metodologi",
        "subtitle_bold": "Dokumentasi, Ekspor & Tata Kelola Data",
        "subtitle": "Unduh laporan eksekutif PDF/CSV, tinjau provenance dataset BPS & BIG, metodologi K-Means Multi-Fitur, serta cakupan kecocokan peta.",
        "breadcrumb": "Laporan & Metodologi",
        "tag": "Reporting & Governance",
    },
    "Admin": {
        "title": "Panel Administrator",
        "subtitle_bold": "Manajemen Sistem & Akun Pengguna",
        "subtitle": "Dashboard statistik keseluruhan sistem, kelola akun admin & user, serta pantau aktivitas audit SIPERAN.",
        "breadcrumb": "Admin",
        "tag": "System Administration",
    },
    "Manajemen Akun": {
        "title": "Manajemen Akun",
        "subtitle_bold": "Pengelolaan Akun Administrator & Pengguna",
        "subtitle": "Pantau seluruh akun SIPERAN, lihat detail akun, serta aktifkan atau nonaktifkan akses pengguna.",
        "breadcrumb": "Manajemen Akun",
        "tag": "Account Management",
    },
    "Audit Log": {
        "title": "Riwayat Aktivitas Sistem",
        "subtitle_bold": "Audit Log & Jejak Aktivitas SIPERAN",
        "subtitle": "Seluruh catatan aktivitas sistem: login, registrasi, administrasi akun, dan pengelolaan data.",
        "breadcrumb": "Audit Log",
        "tag": "System Audit Trail",
    },
}

# Ikon SVG data-URI untuk 5 item navigasi sidebar (urutan sesuai PAGES di app.py)
_NAV_ICON_MAP = (
    # 1. Peta Utama (map)
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolygon points='1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6'/%3E%3Cline x1='8' y1='2' x2='8' y2='18'/%3E%3Cline x1='16' y1='6' x2='16' y2='22'/%3E%3C/svg%3E\")",
    # 2. Analisis (bar-chart)
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cline x1='18' y1='20' x2='18' y2='10'/%3E%3Cline x1='12' y1='20' x2='12' y2='4'/%3E%3Cline x1='6' y1='20' x2='6' y2='14'/%3E%3C/svg%3E\")",
    # 3. Profil Wilayah (map-pin)
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z'/%3E%3Ccircle cx='12' cy='10' r='3'/%3E%3C/svg%3E\")",
    # 4. Agen SIPERAN (bot)
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='11' width='18' height='10' rx='2'/%3E%3Ccircle cx='12' cy='5' r='2'/%3E%3Cpath d='M12 7v4'/%3E%3Cline x1='8' y1='16' x2='8.01' y2='16'/%3E%3Cline x1='16' y1='16' x2='16.01' y2='16'/%3E%3C/svg%3E\")",
    # 5. Laporan & Metodologi (file-text)
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/%3E%3Cpolyline points='14 2 14 8 20 8'/%3E%3Cline x1='16' y1='13' x2='8' y2='13'/%3E%3Cline x1='16' y1='17' x2='8' y2='17'/%3E%3C/svg%3E\")",
    # 6. Admin (shield) — hanya tampil untuk role admin
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z'/%3E%3C/svg%3E\")",
    # 7. Manajemen Akun (users) — hanya tampil untuk role admin
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2'/%3E%3Ccircle cx='9' cy='7' r='4'/%3E%3Cpath d='M23 21v-2a4 4 0 0 0-3-3.87'/%3E%3Cpath d='M16 3.13a4 4 0 0 1 0 7.75'/%3E%3C/svg%3E\")",
    # 8. Audit Log (activity) — hanya tampil untuk role admin
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2393C5FD' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='22 12 18 12 15 21 9 3 6 12 2 12'/%3E%3C/svg%3E\")",
)

_NAV_ICON_ACTIVE_MAP = tuple(
    s.replace("%2393C5FD", "%23FFFFFF") for s in _NAV_ICON_MAP
)

CUSTOM_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

:root {{
    --ocean-deep: #153B65;
    --ocean-blue: #1D5488;
    --ocean-royal: #2879B9;
    --ocean-sky: #55A9DC;
    --ocean-ice: #EAF2FA;
    --ocean-soft: #DCEAF6;
    --ocean-white: #FFFFFF;
    --ocean-slate: #19334F;
    --ocean-muted: #647B93;
    --ocean-border: #D7E4F0;
    --ocean-shadow: 0 6px 20px rgba(21, 59, 101, 0.06);
    --ocean-shadow-hover: 0 12px 30px rgba(21, 59, 101, 0.12);
}}

@keyframes oceanFadeIn {{
    from {{ opacity: 0; transform: translateY(8px); }}
    to {{ opacity: 1; transform: translateY(0); }}
}}

html {{
    scroll-behavior: smooth;
}}

html, body, [class*="css"] {{
    font-family: 'Inter', 'Plus Jakarta Sans', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
    color: var(--ocean-slate);
    accent-color: #2879B9;
}}

/* Sembunyikan elemen bawaan Streamlit di toolbar (Deploy & menu titik tiga) */
[data-testid="stAppDeployButton"],
[data-testid="stMainMenu"] {{
    display: none !important;
}}

/* ======================== LIVING ICE BLUE BACKGROUND ======================== */
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
.stApp {{
    background-color: #EAF2FA !important;
    background-image:
        radial-gradient(circle at 86% 8%, rgba(85, 169, 220, 0.18) 0%, transparent 42%),
        radial-gradient(circle at 12% 76%, rgba(40, 121, 185, 0.10) 0%, transparent 46%),
        radial-gradient(circle at 52% 45%, rgba(255, 255, 255, 0.45) 0%, transparent 55%),
        linear-gradient(rgba(40, 121, 185, 0.03) 1px, transparent 1px),
        linear-gradient(90deg, rgba(40, 121, 185, 0.03) 1px, transparent 1px),
        linear-gradient(135deg, #EAF2FA 0%, #F2F7FC 55%, #E6F0F8 100%) !important;
    background-size: 100% 100%, 100% 100%, 100% 100%, 36px 36px, 36px 36px, 100% 100% !important;
    background-attachment: fixed !important;
}}

[data-testid="stHeader"] {{
    background: rgba(234, 242, 250, 0.82) !important;
    backdrop-filter: blur(10px);
    border-bottom: 1px solid #D7E4F0;
}}

.block-container {{
    padding-top: 1.35rem !important;
    padding-bottom: 3rem !important;
    max-width: 1420px !important;
}}

[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4 {{
    color: var(--ocean-slate);
}}
[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stMain"] [data-testid="stCaptionContainer"] p {{
    color: var(--ocean-muted) !important;
}}

/* ======================== SIDEBAR DEEP OCEAN ======================== */
[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, #153B65 0%, #102D4E 65%, #0D2542 100%) !important;
    border-right: 1px solid rgba(85, 169, 220, 0.22) !important;
    box-shadow: 4px 0 28px rgba(15, 45, 78, 0.20);
}}

[data-testid="stSidebar"] > div:first-child {{
    padding-top: 0.7rem;
}}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{
    gap: 0.45rem !important;
}}

[data-testid="stSidebar"] * {{
    color: #E2EEFA;
}}

[data-testid="stSidebar"] hr {{
    border-color: rgba(215, 228, 240, 0.16) !important;
    margin: 0.45rem 0 !important;
}}

[data-testid="stSidebarCollapseButton"] button,
[data-testid="collapsedControl"] button {{
    color: #19334F !important;
    background: #FFFFFF !important;
    border: 1px solid #D7E4F0 !important;
    border-radius: 10px !important;
    box-shadow: 0 2px 10px rgba(21, 59, 101, 0.10);
}}
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button {{
    background: rgba(255, 255, 255, 0.10) !important;
    border-color: rgba(255, 255, 255, 0.22) !important;
    color: #FFFFFF !important;
}}

/* Branding Sidebar */
.sb-brand {{
    display: flex;
    align-items: center;
    gap: 0.6rem;
    padding: 0.15rem 0.3rem 0.3rem 0.3rem;
    margin-bottom: 0.3rem;
}}
.sb-logo {{
    width: 34px;
    height: 34px;
    border-radius: 10px;
    background: linear-gradient(135deg, #FFFFFF 0%, #DCEAF6 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    color: #2879B9;
    flex-shrink: 0;
    box-shadow: 0 6px 18px rgba(85, 169, 220, 0.35), inset 0 0 0 1px rgba(255, 255, 255, 0.8);
}}
.sb-title {{
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 1.08rem;
    font-weight: 800;
    letter-spacing: 0.03em;
    color: #FFFFFF !important;
    line-height: 1.1;
}}
.sb-sub {{
    font-size: 0.68rem;
    color: #A5C8E8 !important;
    margin-top: 0.06rem;
    line-height: 1.2;
}}
.sb-section-label {{
    font-size: 0.65rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: #93C5FD !important;
    margin: 0.2rem 0 0.3rem 0.25rem;
}}

/* Radio navigasi sidebar */
[data-testid="stSidebar"] div[data-testid="stRadio"] > label {{
    display: none !important;
}}
[data-testid="stSidebar"] div[role="radiogroup"] {{
    gap: 0.16rem !important;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] {{
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.04);
    border-radius: 10px;
    padding: 0.4rem 0.72rem !important;
    margin: 0 !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    cursor: pointer;
    width: 100%;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:hover {{
    background: rgba(85, 169, 220, 0.15);
    border-color: rgba(85, 169, 220, 0.28);
    transform: translateX(3px);
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:has(input:checked) {{
    background: linear-gradient(90deg, #2879B9 0%, #3E92CE 100%) !important;
    border-color: rgba(147, 197, 253, 0.50) !important;
    box-shadow: 0 6px 18px rgba(40, 121, 185, 0.38);
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] > div:first-child {{
    display: none !important;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] p {{
    font-size: 0.83rem !important;
    font-weight: 500 !important;
    color: #DCEAF6 !important;
    display: flex !important;
    align-items: center !important;
    gap: 0.65rem !important;
    margin: 0 !important;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:has(input:checked) p {{
    color: #FFFFFF !important;
    font-weight: 700 !important;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] p::before {{
    content: "";
    display: inline-block;
    width: 16px;
    height: 16px;
    flex-shrink: 0;
    background-repeat: no-repeat;
    background-position: center;
    background-size: contain;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(1) p::before {{ background-image: {_NAV_ICON_MAP[0]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(2) p::before {{ background-image: {_NAV_ICON_MAP[1]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(3) p::before {{ background-image: {_NAV_ICON_MAP[2]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(4) p::before {{ background-image: {_NAV_ICON_MAP[3]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(5) p::before {{ background-image: {_NAV_ICON_MAP[4]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(6) p::before {{ background-image: {_NAV_ICON_MAP[5]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(7) p::before {{ background-image: {_NAV_ICON_MAP[6]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(8) p::before {{ background-image: {_NAV_ICON_MAP[7]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(1):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[0]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(2):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[1]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(3):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[2]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(4):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[3]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(5):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[4]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(6):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[5]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(7):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[6]}; }}
[data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:nth-of-type(8):has(input:checked) p::before {{ background-image: {_NAV_ICON_ACTIVE_MAP[7]}; }}

/* Panel Pengaturan Analisis sidebar */
.sb-card {{
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(215, 228, 240, 0.18);
    border-radius: 11px;
    padding: 0.5rem 0.65rem;
    margin-bottom: 0.4rem;
    backdrop-filter: blur(6px);
}}
.sb-card-hdr {{
    display: flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.78rem;
    font-weight: 700;
    color: #FFFFFF !important;
    margin-bottom: 0.12rem;
}}
.sb-card-hdr svg {{
    color: #7DD3FC;
    flex-shrink: 0;
}}
.sb-card-desc {{
    font-size: 0.71rem;
    color: #BFD7EE !important;
    line-height: 1.3;
}}
.sb-chip {{
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    margin-top: 0.3rem;
    padding: 0.16rem 0.55rem;
    border-radius: 7px;
    background: linear-gradient(90deg, #2879B9 0%, #388FCC 100%);
    border: 1px solid rgba(147, 197, 253, 0.45);
    color: #FFFFFF !important;
    font-size: 0.68rem;
    font-weight: 600;
}}
/* Label selectbox sidebar: teks biasa terang di atas sidebar navy (tanpa badge) */
[data-testid="stSidebar"] [data-testid="stSelectbox"] label[data-testid="stWidgetLabel"] {{
    background: transparent !important;
    border: none !important;
    border-radius: 0;
    padding: 0 !important;
    display: block;
    width: auto;
    margin: 0 0 0.2rem 0.15rem;
}}
[data-testid="stSidebar"] [data-testid="stSelectbox"] label p {{
    color: #DCEAF6 !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    margin: 0 !important;
}}
/* Kotak selectbox sidebar (React Aria ComboBox): putih + teks dark navy kontras tinggi */
[data-testid="stSidebar"] .react-aria-ComboBox div[role="group"] {{
    background-color: #FFFFFF !important;
    border: 1px solid #C2D9EE !important;
    border-radius: 10px !important;
}}
[data-testid="stSidebar"] .react-aria-ComboBox input[role="combobox"] {{
    color: #153B65 !important;
    background: transparent !important;
}}
[data-testid="stSidebar"] .react-aria-ComboBox input[role="combobox"]::placeholder {{
    color: #64748B !important;
}}
[data-testid="stSidebar"] .react-aria-ComboBox svg {{
    color: #153B65 !important;
    fill: #153B65 !important;
}}
/* Dropdown listbox React Aria: teks gelap di atas menu putih */
[role="listbox"] [role="option"],
[role="listbox"] li {{
    color: #153B65 !important;
}}
.sb-skyline {{
    margin-top: 0.3rem;
    opacity: 0.28;
    line-height: 0;
    pointer-events: none;
}}
.sb-footer {{
    background: rgba(13, 37, 66, 0.65);
    border: 1px solid rgba(147, 197, 253, 0.16);
    border-radius: 10px;
    padding: 0.5rem 0.65rem;
    font-size: 0.68rem;
    color: #B4CDE4 !important;
    line-height: 1.4;
}}

/* ======================== AKUN SIDEBAR: KONTRAS & INPUT ======================== */
/* Expander "Ganti Password" punya background putih — teks harus gelap,
   bukan mengikuti warna terang tema sidebar. */
[data-testid="stSidebar"] [data-testid="stExpander"] summary,
[data-testid="stSidebar"] [data-testid="stExpander"] summary span,
[data-testid="stSidebar"] [data-testid="stExpander"] summary div,
[data-testid="stSidebar"] [data-testid="stExpander"] summary p,
[data-testid="stSidebar"] [data-testid="stExpander"] summary svg,
[data-testid="stSidebar"] [data-testid="stExpander"] summary svg path {{
    color: #334155 !important;
    fill: #334155 !important;
    stroke: #334155 !important;
    font-weight: 600;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] label,
[data-testid="stSidebar"] [data-testid="stExpander"] label p,
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stWidgetLabel"] p,
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stWidgetLabel"] span {{
    color: #334155 !important;
    font-weight: 600;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stTextInput"] label p,
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stTextInput"] label span {{
    color: #334155 !important;
    font-weight: 600;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] input {{
    color: #1E293B !important;
    background-color: #F8FAFC !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 10px !important;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] input::placeholder {{
    color: #94A3B8 !important;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] input:focus {{
    border-color: #2563EB !important;
    box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.15) !important;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stCheckbox"] label p,
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stCheckbox"] label span,
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stCheckbox"] svg,
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stCheckbox"] svg path {{
    color: #334155 !important;
    fill: #334155 !important;
    stroke: #334155 !important;
}}
/* Tombol sidebar: primary biru solid, secondary putih dengan teks merah elegan (Keluar) */
[data-testid="stSidebar"] [data-testid="stButton"] button {{
    border-radius: 10px !important;
    font-weight: 600 !important;
    transition: all 0.2s ease !important;
}}
[data-testid="stSidebar"] [data-testid="stButton"] button[kind="primary"] {{
    background: #2563EB !important;
    color: #FFFFFF !important;
    border: 1px solid #2563EB !important;
}}
[data-testid="stSidebar"] [data-testid="stButton"] button[kind="primary"]:hover {{
    background: #1D4ED8 !important;
    border-color: #1D4ED8 !important;
    color: #FFFFFF !important;
    transform: translateY(-1px);
}}
[data-testid="stSidebar"] [data-testid="stButton"] button[kind="secondary"] {{
    background: #FFFFFF !important;
    color: #DC2626 !important;
    border: 1px solid #FECACA !important;
}}
[data-testid="stSidebar"] [data-testid="stButton"] button[kind="secondary"]:hover {{
    background: #FEF2F2 !important;
    border-color: #DC2626 !important;
    color: #DC2626 !important;
}}

/* ======================== BREADCRUMB & HERO BANNER ======================== */
.siperan-breadcrumb {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.65rem;
    margin-bottom: 0.75rem;
    font-size: 0.81rem;
    color: var(--ocean-muted);
}}
.bc-trail {{
    display: inline-flex;
    align-items: center;
    gap: 0.48rem;
    font-weight: 500;
}}
.bc-trail strong {{
    color: var(--ocean-slate);
    font-weight: 700;
}}
.bc-sep {{
    color: #9FB4C8;
}}
.bc-meta {{
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.48rem;
}}

.siperan-hero {{
    position: relative;
    overflow: hidden;
    background: linear-gradient(125deg, #153B65 0%, #1D5488 52%, #2879B9 100%);
    color: #FFFFFF;
    padding: 1.55rem 1.85rem;
    border-radius: 18px;
    border: 1px solid rgba(125, 211, 252, 0.28);
    box-shadow: 0 14px 36px rgba(21, 59, 101, 0.20);
    margin-bottom: 0.95rem;
    animation: oceanFadeIn 0.32s ease-out;
}}
.siperan-hero::before {{
    content: "";
    position: absolute;
    inset: 0;
    background-image:
        radial-gradient(circle at 82% 24%, rgba(85, 169, 220, 0.36) 0%, transparent 45%),
        radial-gradient(circle at 64% 88%, rgba(56, 189, 248, 0.22) 0%, transparent 42%),
        linear-gradient(rgba(255, 255, 255, 0.05) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255, 255, 255, 0.05) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 26px 26px, 26px 26px;
    pointer-events: none;
}}
.hero-inner {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 1.2rem;
}}
.hero-left {{
    flex: 1 1 430px;
    min-width: 0;
}}
.hero-kicker {{
    display: inline-flex;
    align-items: center;
    gap: 0.42rem;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #E0F2FE;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(186, 230, 253, 0.35);
    padding: 0.25rem 0.72rem;
    border-radius: 999px;
    margin-bottom: 0.65rem;
    backdrop-filter: blur(4px);
}}
.siperan-hero h1 {{
    margin: 0;
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: clamp(1.65rem, 2.8vw, 2.25rem);
    font-weight: 800;
    color: #FFFFFF;
    letter-spacing: -0.02em;
    line-height: 1.1;
}}
.hero-sub-bold {{
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: clamp(1.02rem, 1.5vw, 1.24rem);
    font-weight: 700;
    color: #E0F2FE;
    margin-top: 0.2rem;
}}
.siperan-hero p {{
    margin: 0.5rem 0 0 0;
    font-size: 0.91rem;
    color: #DCEAF6;
    line-height: 1.5;
    max-width: 580px;
}}
.hero-actions {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.6rem;
    margin-top: 0.95rem;
}}
.hero-cta-btn {{
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    background: #FFFFFF;
    color: #153B65 !important;
    font-weight: 700;
    font-size: 0.84rem;
    padding: 0.48rem 1.05rem;
    border-radius: 10px;
    text-decoration: none !important;
    box-shadow: 0 6px 18px rgba(15, 45, 78, 0.24);
    transition: transform 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
}}
.hero-cta-btn:hover {{
    transform: translateY(-2px);
    background: #EAF2FA;
    box-shadow: 0 10px 24px rgba(15, 45, 78, 0.30);
}}
.hero-meta-chip {{
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    background: rgba(255, 255, 255, 0.12);
    border: 1px solid rgba(186, 230, 253, 0.28);
    color: #FFFFFF;
    font-size: 0.78rem;
    font-weight: 600;
    padding: 0.4rem 0.8rem;
    border-radius: 10px;
    backdrop-filter: blur(4px);
    font-variant-numeric: tabular-nums;
}}
.hero-right {{
    flex: 0 1 395px;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    justify-content: center;
    pointer-events: none;
}}
.hero-geo-art {{
    width: 100%;
    max-width: 390px;
    height: auto;
    filter: drop-shadow(0 0 14px rgba(85, 169, 220, 0.35));
}}

/* ======================== DISCLAIMER & BADGES ======================== */
.disclaimer-box {{
    display: flex;
    align-items: center;
    gap: 0.75rem;
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    padding: 0.75rem 1.05rem;
    border-radius: 14px;
    font-size: 0.83rem;
    color: var(--ocean-slate);
    line-height: 1.48;
    box-shadow: var(--ocean-shadow);
    margin-bottom: 1.15rem;
}}
.disclaimer-icon {{
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: #EAF2FA;
    color: #2879B9;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}}
.source-badge {{
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.32rem 0.82rem;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
    background-color: #FFFFFF;
    color: var(--ocean-slate);
    border: 1px solid var(--ocean-border);
    box-shadow: 0 2px 6px rgba(21, 59, 101, 0.05);
}}
.source-badge svg {{ color: #2879B9; }}
.source-badge-csv {{
    background-color: #FFFFFF;
    color: var(--ocean-muted);
    border: 1px solid var(--ocean-border);
}}
.period-badge {{
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.32rem 0.82rem;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
    background: #DCEAF6;
    color: #153B65;
    border: 1px solid #C2D9EE;
}}

.zone-badge {{
    padding: 0.28rem 0.82rem;
    border-radius: 999px;
    font-weight: 700;
    font-size: 0.78rem;
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    letter-spacing: 0.01em;
}}
.zone-badge::before {{
    content: "";
    width: 7px;
    height: 7px;
    border-radius: 50%;
    display: inline-block;
}}
.zone-badge-red {{ background-color: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; }}
.zone-badge-red::before {{ background-color: #DC2626; }}
.zone-badge-yellow {{ background-color: #FEFCE8; color: #854D0E; border: 1px solid #FDE047; }}
.zone-badge-yellow::before {{ background-color: #EAB308; }}
.zone-badge-green {{ background-color: #F0FDF4; color: #166534; border: 1px solid #BBF7D0; }}
.zone-badge-green::before {{ background-color: #16A34A; }}
.zone-badge-none {{ background-color: #EAF2FA; color: #647B93; border: 1px solid #D7E4F0; }}
.zone-badge-none::before {{ background-color: #94A3B8; }}

/* ======================== SECTION HEADERS & KPI CARDS ======================== */
.section-hdr {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.55rem;
    margin: 0.35rem 0 0.95rem 0;
    padding: 0.72rem 1.05rem;
    background: rgba(220, 234, 246, 0.72);
    border: 1px solid var(--ocean-border);
    border-radius: 13px;
    backdrop-filter: blur(4px);
}}
.section-hdr h3 {{
    margin: 0;
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 1.08rem;
    font-weight: 700;
    color: var(--ocean-slate);
    display: flex;
    align-items: center;
    gap: 0.55rem;
}}
.section-hdr h3::before {{
    content: "";
    width: 4px;
    height: 1.15rem;
    border-radius: 4px;
    background: linear-gradient(180deg, #2879B9, #55A9DC);
    display: inline-block;
}}
.section-hdr p {{
    margin: 0.22rem 0 0 0.95rem;
    font-size: 0.82rem;
    color: var(--ocean-muted);
}}
.section-tag {{
    font-size: 0.72rem;
    font-weight: 600;
    color: #1D5488;
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    padding: 0.24rem 0.72rem;
    border-radius: 999px;
}}

/* Grid kartu statistik responsif */
.kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
    gap: 0.95rem;
    margin: 0.65rem 0 1.1rem 0;
    animation: oceanFadeIn 0.34s ease-out;
}}
.gis-stat-card {{
    position: relative;
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    border-radius: 16px;
    padding: 0.95rem 1.05rem 0.9rem 1.05rem;
    box-shadow: var(--ocean-shadow);
    transition: transform 0.22s cubic-bezier(0.4, 0, 0.2, 1), box-shadow 0.22s ease, border-color 0.22s ease;
    overflow: hidden;
}}
.gis-stat-card:hover {{
    transform: translateY(-3px);
    box-shadow: var(--ocean-shadow-hover);
    border-color: #93C5FD;
}}
.gis-stat-card::before {{
    content: "";
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 3.5px;
    background: var(--card-accent, #2879B9);
}}
.gis-stat-top {{
    display: flex;
    align-items: center;
    gap: 0.55rem;
}}
.gis-stat-icon {{
    width: 30px;
    height: 30px;
    border-radius: 9px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    background: var(--icon-bg, #EAF2FA);
    color: var(--icon-color, #2879B9);
}}
.gis-stat-label {{
    font-size: 0.74rem;
    font-weight: 700;
    color: var(--ocean-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    line-height: 1.25;
}}
.gis-stat-body {{
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 0.5rem;
    margin-top: 0.45rem;
}}
.gis-stat-val {{
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 1.68rem;
    font-weight: 800;
    color: var(--ocean-slate);
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
}}
.gis-stat-sub {{
    margin-top: 0.34rem;
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--sub-color, #647B93);
}}
.gis-stat-spark {{
    flex-shrink: 0;
    line-height: 0;
}}

/* ======================== WIDGET STREAMLIT POLISH ======================== */
[data-testid="stMetric"] {{
    background: #FFFFFF !important;
    border: 1px solid var(--ocean-border) !important;
    border-radius: 15px !important;
    padding: 0.95rem 1.1rem !important;
    box-shadow: var(--ocean-shadow) !important;
    transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease !important;
}}
[data-testid="stMetric"]:hover {{
    transform: translateY(-2px);
    box-shadow: var(--ocean-shadow-hover) !important;
    border-color: #93C5FD !important;
}}
[data-testid="stMetricLabel"] {{
    font-size: 0.76rem !important;
    font-weight: 600 !important;
    color: var(--ocean-muted) !important;
}}
[data-testid="stMetricValue"] {{
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
    font-weight: 800 !important;
    color: var(--ocean-slate) !important;
}}

/* Chart Plotly cards */
[data-testid="stPlotlyChart"] {{
    background: #FFFFFF !important;
    border: 1px solid var(--ocean-border) !important;
    border-radius: 16px !important;
    padding: 0.75rem 0.85rem 0.45rem 0.85rem !important;
    box-shadow: var(--ocean-shadow) !important;
    transition: box-shadow 0.22s ease, border-color 0.22s ease !important;
}}
[data-testid="stPlotlyChart"]:hover {{
    box-shadow: var(--ocean-shadow-hover) !important;
    border-color: #BAE0F7 !important;
}}

/* DataFrame & Tables */
[data-testid="stDataFrame"] {{
    background: #FFFFFF !important;
    border: 1px solid var(--ocean-border) !important;
    border-radius: 15px !important;
    padding: 0.45rem !important;
    box-shadow: var(--ocean-shadow) !important;
}}

.gis-table-wrap {{
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    border-radius: 15px;
    box-shadow: var(--ocean-shadow);
    overflow-x: auto;
    margin: 0.45rem 0 0.9rem 0;
}}
.gis-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.84rem;
}}
.gis-table thead th {{
    background: linear-gradient(90deg, #153B65 0%, #1D5488 100%);
    color: #FFFFFF;
    font-weight: 600;
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 0.74rem 0.92rem;
    text-align: left;
    border-bottom: 2px solid #55A9DC;
    white-space: nowrap;
}}
.gis-table thead th.num,
.gis-table tbody td.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
}}
.gis-table tbody td {{
    padding: 0.66rem 0.92rem;
    border-bottom: 1px solid #EAF2FA;
    color: var(--ocean-slate);
    vertical-align: middle;
}}
.gis-table tbody tr:last-child td {{
    border-bottom: none;
}}
.gis-table tbody tr:hover {{
    background-color: #F4F9FE;
}}

/* Expander */
[data-testid="stExpander"] {{
    background: #FFFFFF !important;
    border: 1px solid var(--ocean-border) !important;
    border-radius: 15px !important;
    box-shadow: var(--ocean-shadow) !important;
    overflow: hidden;
}}
[data-testid="stExpander"] summary {{
    font-weight: 600 !important;
    color: var(--ocean-slate) !important;
    padding: 0.72rem 1rem !important;
}}
[data-testid="stExpander"] summary:hover {{
    color: #2879B9 !important;
}}

/* Buttons */
.stButton > button,
.stDownloadButton > button {{
    border-radius: 10px !important;
    font-weight: 600 !important;
    font-size: 0.84rem !important;
    border: 1px solid var(--ocean-border) !important;
    background-color: #FFFFFF !important;
    color: var(--ocean-slate) !important;
    padding: 0.5rem 1rem !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
    box-shadow: 0 2px 6px rgba(21, 59, 101, 0.05) !important;
}}
.stButton > button:hover,
.stDownloadButton > button:hover {{
    border-color: #2879B9 !important;
    color: #153B65 !important;
    background-color: #EAF2FA !important;
    transform: translateY(-1px);
    box-shadow: 0 6px 14px rgba(40, 121, 185, 0.16) !important;
}}
.stButton > button[kind="primary"],
.stDownloadButton > button {{
    background: linear-gradient(135deg, #1D5488 0%, #2879B9 100%) !important;
    color: #FFFFFF !important;
    border-color: #2879B9 !important;
}}
.stButton > button[kind="primary"]:hover,
.stDownloadButton > button:hover {{
    background: linear-gradient(135deg, #153B65 0%, #1D5488 100%) !important;
    color: #FFFFFF !important;
    border-color: #153B65 !important;
}}

/* Inputs, Selectbox, Multiselect (main content) */
.main [data-baseweb="input"] > div,
.main [data-baseweb="select"] > div,
[data-testid="stAppViewContainer"] .main [data-baseweb="base-input"] {{
    background-color: #FFFFFF !important;
    border: 1px solid var(--ocean-border) !important;
    border-radius: 11px !important;
    transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
}}
.main [data-baseweb="input"] > div:focus-within,
.main [data-baseweb="select"] > div:focus-within {{
    border-color: #2879B9 !important;
    box-shadow: 0 0 0 3px rgba(85, 169, 220, 0.22) !important;
}}

/* Segmented / horizontal radio pill (main content) */
.main div[role="radiogroup"][aria-orientation="horizontal"],
[data-testid="stMain"] div[role="radiogroup"] {{
    background: #FFFFFF;
    padding: 0.28rem;
    border-radius: 12px;
    border: 1px solid var(--ocean-border);
    display: inline-flex;
    gap: 0.25rem;
    box-shadow: 0 2px 6px rgba(21, 59, 101, 0.04);
}}
[data-testid="stMain"] div[role="radiogroup"] label[data-baseweb="radio"] {{
    padding: 0.38rem 0.95rem !important;
    border-radius: 9px !important;
    margin: 0 !important;
    transition: all 0.18s ease;
}}
[data-testid="stMain"] div[role="radiogroup"] label[data-baseweb="radio"]:has(input:checked) {{
    background: linear-gradient(90deg, #1D5488 0%, #2879B9 100%) !important;
    box-shadow: 0 3px 10px rgba(40, 121, 185, 0.25);
}}
[data-testid="stMain"] div[role="radiogroup"] label[data-baseweb="radio"]:has(input:checked) p {{
    color: #FFFFFF !important;
    font-weight: 600 !important;
}}
[data-testid="stMain"] div[role="radiogroup"] label[data-baseweb="radio"] > div:first-child {{
    display: none !important;
}}

/* Reusable White Card Panel */
.gis-card {{
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    border-radius: 16px;
    padding: 1.1rem 1.25rem;
    box-shadow: var(--ocean-shadow);
    margin-bottom: 0.9rem;
    animation: oceanFadeIn 0.28s ease-out;
}}
.gis-card-title {{
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 0.98rem;
    font-weight: 700;
    color: var(--ocean-slate);
    margin: 0 0 0.35rem 0;
}}
.gis-card-sub {{
    font-size: 0.82rem;
    color: var(--ocean-muted);
    margin: 0;
    line-height: 1.45;
}}

/* Spotlight card profil wilayah */
.region-spotlight {{
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    border-left: 5px solid #2879B9;
    border-radius: 16px;
    padding: 1.15rem 1.35rem;
    box-shadow: var(--ocean-shadow);
    margin-bottom: 0.95rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.8rem;
}}
.region-spotlight h3 {{
    margin: 0 0 0.25rem 0;
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 1.25rem;
    font-weight: 800;
    color: var(--ocean-slate);
}}
.region-meta-sub {{
    font-size: 0.82rem;
    color: var(--ocean-muted);
}}

/* Map frame & toolbar */
.gis-map-header {{
    background: #FFFFFF;
    border: 1px solid var(--ocean-border);
    border-bottom: none;
    border-radius: 16px 16px 0 0;
    padding: 0.8rem 1.15rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem;
    box-shadow: 0 -2px 12px rgba(21, 59, 101, 0.03);
}}
.gis-map-title {{
    display: inline-flex;
    align-items: center;
    gap: 0.52rem;
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 0.94rem;
    font-weight: 700;
    color: var(--ocean-slate);
}}
.gis-map-title svg {{ color: #2879B9; }}
.gis-map-hint {{
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.76rem;
    color: var(--ocean-muted);
}}
.gis-map-pill {{
    background: #EAF2FA;
    color: #1D5488;
    border: 1px solid #D7E4F0;
    font-weight: 600;
    font-size: 0.73rem;
    padding: 0.18rem 0.6rem;
    border-radius: 999px;
}}

/* Chat interface (Agen SIPERAN AI Modern) */
[data-testid="stChatMessage"] {{
    background: #FFFFFF !important;
    border: 1px solid var(--ocean-border) !important;
    border-left: 4px solid #2879B9 !important;
    border-radius: 16px !important;
    padding: 0.95rem 1.15rem !important;
    box-shadow: var(--ocean-shadow) !important;
    margin-bottom: 0.7rem !important;
    animation: oceanFadeIn 0.22s ease-out;
}}
[data-testid="stChatInput"] {{
    border-radius: 16px !important;
    border: 1px solid #C5D9EC !important;
    background-color: #FFFFFF !important;
    box-shadow: 0 8px 24px rgba(21, 59, 101, 0.08) !important;
}}
[data-testid="stChatInput"]:focus-within {{
    border-color: #2879B9 !important;
    box-shadow: 0 8px 26px rgba(40, 121, 185, 0.16) !important;
}}
[data-testid="stChatInput"] button {{
    background: linear-gradient(135deg, #1D5488, #2879B9) !important;
    color: #FFFFFF !important;
    border-radius: 10px !important;
}}

/* Alerts */
[data-testid="stAlert"] {{
    border-radius: 13px !important;
    border-left-width: 4px !important;
    border-color: var(--ocean-border) !important;
    box-shadow: 0 2px 10px rgba(21, 59, 101, 0.04) !important;
}}

/* Dividers */
hr {{
    border-color: var(--ocean-border) !important;
    margin: 1.35rem 0 !important;
}}

/* ======================== RESPONSIVE BREAKPOINTS ======================== */
@media (max-width: 992px) {{
    .hero-right {{
        display: none;
    }}
}}
@media (max-width: 768px) {{
    .block-container {{
        padding-top: 0.95rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
    }}
    .siperan-hero {{
        padding: 1.15rem 1.2rem;
        border-radius: 15px;
    }}
    .kpi-grid {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.7rem;
    }}
    .gis-stat-val {{
        font-size: 1.38rem;
    }}
    .gis-stat-spark {{
        display: none;
    }}
}}
@media (max-width: 480px) {{
    .kpi-grid {{
        grid-template-columns: 1fr;
    }}
}}

@media (prefers-reduced-motion: reduce) {{
    html {{ scroll-behavior: auto; }}
    *, *::before, *::after {{
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
    }}
}}
</style>
"""


def inject_css() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


@dataclass
class AppContext:
    """Kumpulan data & hasil komputasi yang dipakai semua halaman."""

    bundle: BPSDatasetBundle
    audit: AuditLogger
    base_dir: Any = None
    # Data & klasterisasi (diisi di app.py sesuai pengaturan sidebar)
    df_prov: pd.DataFrame = field(default_factory=pd.DataFrame)
    summary_prov: Any = None
    df_kab: pd.DataFrame = field(default_factory=pd.DataFrame)
    summary_kab: Any = None
    kolom_prov_tpt: str = "tpt_agustus_2026"
    label_periode_prov: str = "Agustus 2026"
    metode: str = "kmeans_multi"
    # Peta
    prov_map: dict[str, Any] = field(default_factory=dict)
    kab_map: dict[str, Any] = field(default_factory=dict)
    prov_match_stats: dict[str, Any] = field(default_factory=dict)
    kab_match_stats: dict[str, Any] = field(default_factory=dict)
    # Indikator BPS tambahan (impor manual; kosong = belum tersedia)
    indicator_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    indicator_status: Any = None


def render_sidebar_brand() -> None:
    """Identitas visual SIPERAN di bagian atas sidebar."""
    logo_svg = (
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="#2879B9" stroke="#153B65" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>'
        '<circle cx="12" cy="10" r="3.2" fill="#FFFFFF" stroke="#153B65"/></svg>'
    )
    st.markdown(
        f'<div class="sb-brand">'
        f'<div class="sb-logo">{logo_svg}</div>'
        f'<div><div class="sb-title">SIPERAN</div>'
        f'<div class="sb-sub">Sistem Pemetaan Pengangguran</div></div>'
        f'</div>'
        f'<div class="sb-section-label">Menu Utama</div>',
        unsafe_allow_html=True,
    )


def render_sidebar_clustering_card() -> None:
    """Kartu informasi pengaturan analisis pada sidebar."""
    cluster_icon = (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="8" r="2.5"/>'
        '<circle cx="12" cy="18" r="2.5"/><line x1="8.2" y1="7.2" x2="15.5" y2="7.8"/>'
        '<line x1="7.2" y1="8.2" x2="10.8" y2="15.8"/><line x1="16.8" y1="10.2" x2="13.2" y2="15.8"/></svg>'
    )
    st.markdown(
        f'<div class="sb-section-label">Pengaturan Analisis</div>'
        f'<div class="sb-card">'
        f'<div class="sb-card-hdr">{cluster_icon}<span>Pengaturan Klasterisasi</span></div>'
        f'<div class="sb-card-desc">Metode tetap: K-Means Multi-Fitur (StandardScaler, k=3).</div>'
        f'<div class="sb-chip">K-Means Multi-Fitur &bull; k=3</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_sidebar_footer(bundle: BPSDatasetBundle) -> None:
    """Siluet dekoratif & footer sumber data resmi pada sidebar."""
    meta = bundle.metadata or {}
    sumber = str(meta.get("sumber_data") or "CSV cadangan")
    mode = "WebAPI BPS" if sumber.startswith("API") else "CSV Cadangan BPS"
    skyline_svg = (
        '<svg viewBox="0 0 260 52" width="100%" fill="none" aria-hidden="true">'
        '<path d="M0 52 L0 36 L14 36 L14 26 L26 26 L26 40 L36 40 L36 22 L48 22 L48 34 '
        'L64 34 L64 28 L76 28 L76 42 L92 42 L92 18 L96 18 L99 4 L102 18 L106 18 L106 42 '
        'L122 42 L122 24 L138 24 L138 35 L154 35 L154 20 L168 20 L168 38 L184 38 L184 26 '
        'L202 26 L202 36 L220 36 L220 28 L238 28 L238 39 L260 39 L260 52 Z" '
        'fill="#55A9DC"/>'
        '</svg>'
    )
    st.markdown(
        f'<div class="sb-skyline">{skyline_svg}</div>'
        f'<div class="sb-footer">'
        f'<strong style="color:#FFFFFF">Sumber Data Aktif:</strong> {html_lib.escape(mode)}<br>'
        f'Provinsi 2026 &amp; Kab/Kota 2025 (BPS).<br>'
        f'Batas Wilayah: BIG (Lisensi MIT).'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_banner(page_name: str | None = None, ctx: AppContext | None = None) -> None:
    """Breadcrumb + Hero section Ocean Blue dengan ilustrasi peta Indonesia & metadata aktual."""
    meta_page = PAGE_META.get(
        page_name or "",
        {
            "title": "SIPERAN",
            "subtitle_bold": "Sistem Pemetaan Pengangguran",
            "subtitle": "Pemetaan & Klasterisasi Tingkat Pengangguran Terbuka seluruh Indonesia berbasis Data Resmi BPS.",
            "breadcrumb": page_name or "Beranda",
            "tag": "Spatial GIS Explorer",
        },
    )

    breadcrumb_meta = ""
    action_pills = ""
    if ctx is not None:
        tpt_nas = float(ctx.bundle.nasional_2026.get(ctx.kolom_prov_tpt, 0.0))
        n_prov = int(len(ctx.df_prov))
        n_kab = int(len(ctx.df_kab))
        breadcrumb_meta = (
            f'<div class="bc-meta">'
            f'{source_badge(ctx.bundle)}'
            f'<span class="period-badge">Data BPS &bull; {html_lib.escape(ctx.label_periode_prov)}</span>'
            f'</div>'
        )
        cta_html = ""
        if meta_page.get("cta_label") and meta_page.get("cta_href"):
            cta_html = (
                f'<a class="hero-cta-btn" href="{meta_page["cta_href"]}">'
                f'{_ICONS["map"]}<span>{html_lib.escape(meta_page["cta_label"])}</span>'
                f'<span aria-hidden="true">&#x203A;</span></a>'
            )
        action_pills = (
            f'<div class="hero-actions">'
            f'{cta_html}'
            f'<span class="hero-meta-chip">{n_prov} Provinsi &bull; {n_kab} Kab/Kota</span>'
            f'<span class="hero-meta-chip">TPT Nasional {tpt_nas:.2f}%</span>'
            f'</div>'
        )

    st.markdown(
        f'<div class="siperan-breadcrumb">'
        f'<div class="bc-trail"><span>Dashboard</span><span class="bc-sep">&#x203A;</span>'
        f'<span>SIPERAN</span><span class="bc-sep">&#x203A;</span>'
        f'<strong>{html_lib.escape(meta_page["breadcrumb"])}</strong></div>'
        f'{breadcrumb_meta}'
        f'</div>'
        f'<div class="siperan-hero">'
        f'<div class="hero-inner">'
        f'<div class="hero-left">'
        f'<div class="hero-kicker">{_ICONS["globe"]} {html_lib.escape(meta_page["tag"])}</div>'
        f'<h1>{html_lib.escape(meta_page["title"])}</h1>'
        f'<div class="hero-sub-bold">{html_lib.escape(meta_page["subtitle_bold"])}</div>'
        f'<p>{html_lib.escape(meta_page["subtitle"])}</p>'
        f'{action_pills}'
        f'</div>'
        f'<div class="hero-right">{_hero_archipelago_svg()}</div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_disclaimer() -> None:
    st.markdown(
        f'<div class="disclaimer-box">'
        f'<span class="disclaimer-icon">{_ICONS["info"]}</span>'
        f'<div>{html_lib.escape(DISCLAIMER_AKADEMIK)}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def source_badge(bundle: BPSDatasetBundle) -> str:
    """Badge sumber data: API BPS (diperbarui <waktu>) atau CSV cadangan."""
    meta = bundle.metadata or {}
    sumber = str(meta.get("sumber_data") or "")
    if sumber.startswith("API"):
        waktu = str(meta.get("waktu_snapshot") or "")
        label = f"API BPS ({waktu[:16].replace('T', ' ')})" if waktu else "API BPS"
        return f'<span class="source-badge">{_ICONS["db"]} {html_lib.escape(label)}</span>'
    return f'<span class="source-badge source-badge-csv">{_ICONS["db"]} CSV Cadangan</span>'


def render_source_badge(bundle: BPSDatasetBundle) -> None:
    st.markdown(source_badge(bundle), unsafe_allow_html=True)


def zone_badge_html(zona: str) -> str:
    if zona == RED_ZONE:
        cls = "zone-badge-red"
    elif zona == YELLOW_ZONE:
        cls = "zone-badge-yellow"
    elif zona == GREEN_ZONE:
        cls = "zone-badge-green"
    else:
        cls = "zone-badge-none"
        zona = zona or "Tanpa Data"
    return f'<span class="zone-badge {cls}">{html_lib.escape(ZONE_LABELS_ID.get(zona, zona))}</span>'


def render_section_header(title: str, subtitle: str = "", badge: str = "") -> None:
    """Header bagian yang seragam dan terstruktur di seluruh halaman."""
    sub_html = f'<p>{html_lib.escape(subtitle)}</p>' if subtitle else ""
    badge_html = f'<span class="section-tag">{html_lib.escape(badge)}</span>' if badge else ""
    st.markdown(
        f'<div class="section-hdr">'
        f'<div><h3>{html_lib.escape(title)}</h3>{sub_html}</div>'
        f'{badge_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_stat_grid(cards: list[dict[str, str]]) -> None:
    """Merender grid kartu statistik HTML dengan ikon, aksen atas, dan grafik mini dekoratif."""
    items: list[str] = []
    for c in cards:
        accent = c.get("accent", "#2879B9")
        icon_bg = c.get("icon_bg", "#EAF2FA")
        icon_color = c.get("icon_color", "#2879B9")
        sub_color = c.get("sub_color", "#647B93")
        icon_svg = _ICONS.get(c.get("icon", "chart"), _ICONS["chart"])
        sub_text = c.get("sub", "")
        sub_html = f'<div class="gis-stat-sub" style="--sub-color:{sub_color}">{html_lib.escape(sub_text)}</div>' if sub_text else ""

        spark_kind = c.get("spark", "bars")
        spark_color = c.get("spark_color", accent)
        if spark_kind == "line":
            spark_svg = _mini_line_svg(spark_color)
        elif spark_kind == "none":
            spark_svg = ""
        else:
            spark_svg = _mini_bars_svg(spark_color)
        spark_html = f'<div class="gis-stat-spark">{spark_svg}</div>' if spark_svg else ""

        items.append(
            f'<div class="gis-stat-card" style="--card-accent:{accent}">'
            f'<div class="gis-stat-top">'
            f'<div class="gis-stat-icon" style="--icon-bg:{icon_bg};--icon-color:{icon_color}">{icon_svg}</div>'
            f'<div class="gis-stat-label">{html_lib.escape(c["label"])}</div>'
            f'</div>'
            f'<div class="gis-stat-body">'
            f'<div><div class="gis-stat-val">{html_lib.escape(c["value"])}</div>{sub_html}</div>'
            f'{spark_html}'
            f'</div>'
            f'</div>'
        )
    st.markdown(f'<div class="kpi-grid">{"".join(items)}</div>', unsafe_allow_html=True)


def render_kpi_cards(df_aktif: pd.DataFrame, tpt_nasional: float, label_nasional: str) -> None:
    counts = df_aktif["zona"].value_counts() if not df_aktif.empty else pd.Series(dtype=int)
    total = int(len(df_aktif))
    zone_styles = {
        RED_ZONE: ("#DC2626", "#FEF2F2", "#DC2626", "alert"),
        YELLOW_ZONE: ("#EAB308", "#FEFCE8", "#CA8A04", "shield"),
        GREEN_ZONE: ("#16A34A", "#F0FDF4", "#16A34A", "check"),
    }
    cards: list[dict[str, str]] = [
        {
            "label": "Total Wilayah",
            "value": f"{total}",
            "sub": "Terklasterisasi aktif",
            "sub_color": "#2879B9",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "pin",
            "spark": "bars",
            "spark_color": "#55A9DC",
        }
    ]
    for zona in (RED_ZONE, YELLOW_ZONE, GREEN_ZONE):
        n = int(counts.get(zona, 0))
        pct = f"{n / total * 100:.1f}% dari total" if total else "-"
        accent, ibg, icolor, icon_key = zone_styles[zona]
        cards.append(
            {
                "label": ZONE_LABELS_ID[zona].split(" (")[0],
                "value": f"{n}",
                "sub": pct,
                "sub_color": icolor,
                "accent": accent,
                "icon_bg": ibg,
                "icon_color": icolor,
                "icon": icon_key,
                "spark": "bars",
                "spark_color": accent,
            }
        )
    cards.append(
        {
            "label": label_nasional,
            "value": f"{tpt_nasional:.2f}%",
            "sub": "Acuan Resmi BPS",
            "sub_color": "#1D5488",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "trending",
            "spark": "line",
            "spark_color": "#2879B9",
        }
    )
    render_stat_grid(cards)


def build_kpi_cards_data(df_aktif: pd.DataFrame, tpt_nasional: float, label_nasional: str) -> list[dict[str, Any]]:
    """Data kartu KPI yang sama dengan render_kpi_cards, tetapi dalam bentuk dict untuk komponen interaktif."""
    counts = df_aktif["zona"].value_counts() if not df_aktif.empty else pd.Series(dtype=int)
    total = int(len(df_aktif))
    zone_styles = {
        RED_ZONE: ("#DC2626", "#FEF2F2", "#DC2626", "alert"),
        YELLOW_ZONE: ("#EAB308", "#FEFCE8", "#CA8A04", "shield"),
        GREEN_ZONE: ("#16A34A", "#F0FDF4", "#16A34A", "check"),
    }
    cards: list[dict[str, Any]] = [
        {
            "key": "total",
            "clickable": True,
            "label": "Total Wilayah",
            "value": f"{total}",
            "sub": "Terklasterisasi aktif",
            "sub_color": "#2879B9",
            "accent": "#2879B9",
            "icon_bg": "#EAF2FA",
            "icon_color": "#2879B9",
            "icon": "pin",
            "spark": "bars",
            "spark_color": "#55A9DC",
        }
    ]
    for zona in (RED_ZONE, YELLOW_ZONE, GREEN_ZONE):
        n = int(counts.get(zona, 0))
        pct = f"{n / total * 100:.1f}% dari total" if total else "-"
        accent, ibg, icolor, icon_key = zone_styles[zona]
        cards.append(
            {
                "key": zona,
                "clickable": True,
                "label": ZONE_LABELS_ID[zona].split(" (")[0],
                "value": f"{n}",
                "sub": pct,
                "sub_color": icolor,
                "accent": accent,
                "icon_bg": ibg,
                "icon_color": icolor,
                "icon": icon_key,
                "spark": "bars",
                "spark_color": accent,
            }
        )
    cards.append(
        {
            "key": "nasional",
            "clickable": False,
            "label": label_nasional,
            "value": f"{tpt_nasional:.2f}%",
            "sub": "Acuan Resmi BPS",
            "sub_color": "#1D5488",
            "accent": "#55A9DC",
            "icon_bg": "#EAF2FA",
            "icon_color": "#1D5488",
            "icon": "trending",
            "spark": "line",
            "spark_color": "#2879B9",
        }
    )
    for c in cards:
        c["icon_html"] = _ICONS.get(c.pop("icon"), _ICONS["chart"])
        spark_kind = c.pop("spark")
        spark_color = c.pop("spark_color")
        c["spark_html"] = "" if spark_kind == "none" else (_mini_line_svg(spark_color) if spark_kind == "line" else _mini_bars_svg(spark_color))
    return cards


def _kpi_card_on_click(key: str) -> None:
    """Callback klik kartu KPI: toggle kategori aktif di session_state."""
    cur = st.session_state.get("kpi_card_active")
    st.session_state["kpi_card_active"] = None if cur == key else key


def _kpi_card_static_html(c: dict[str, Any]) -> str:
    """Markup satu kartu KPI statis (dipakai untuk kartu TPT NASIONAL)."""
    sub = c.get("sub") or ""
    sub_html = (
        f'<div class="gis-stat-sub" style="--sub-color:{c.get("sub_color", "#647B93")}">'
        f'{html_lib.escape(sub)}</div>' if sub else ""
    )
    spark = c.get("spark_html") or ""
    spark_html = f'<div class="gis-stat-spark">{spark}</div>' if spark else ""
    return (
        f'<div class="gis-stat-card" style="--card-accent:{c.get("accent", "#2879B9")}">'
        f'<div class="gis-stat-top">'
        f'<div class="gis-stat-icon" style="--icon-bg:{c.get("icon_bg", "#EAF2FA")};'
        f'--icon-color:{c.get("icon_color", "#2879B9")}">{c.get("icon_html", "")}</div>'
        f'<div class="gis-stat-label">{html_lib.escape(c.get("label", ""))}</div>'
        f'</div>'
        f'<div class="gis-stat-body"><div>'
        f'<div class="gis-stat-val">{html_lib.escape(c.get("value", ""))}</div>{sub_html}'
        f'</div>{spark_html}</div></div>'
    )


_KPI_INJECTOR_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"></head><body>
<script>
var CARDS = __CARDS_JSON__;
var doc = window.parent.document;
function esc(s){var d=doc.createElement('div');d.textContent=s==null?'':String(s);return d.innerHTML;}
function ensureCss(){
  if(doc.getElementById('siperan-kpi-css')) return;
  var st=doc.createElement('style');st.id='siperan-kpi-css';
  st.textContent=[
    'button.siperan-kpi-btn{width:100%!important;height:auto!important;min-height:118px;',
    'text-align:left!important;background:#FFFFFF!important;border:1px solid #D7E4F0!important;',
    'border-radius:16px!important;padding:0.95rem 1.05rem 0.9rem!important;',
    'box-shadow:0 6px 20px rgba(21,59,101,0.06)!important;font:inherit!important;color:inherit;',
    'position:relative;overflow:hidden;cursor:pointer;display:block;',
    'transition:transform 0.22s cubic-bezier(0.4,0,0.2,1),box-shadow 0.22s ease,border-color 0.22s ease}',
    'button.siperan-kpi-btn::before{content:"";position:absolute;top:0;left:0;right:0;height:3.5px;',
    'background:var(--card-accent,#2879B9)}',
    'button.siperan-kpi-btn:hover{transform:translateY(-3px)!important;',
    'box-shadow:0 12px 30px rgba(21,59,101,0.12)!important;border-color:#93C5FD!important}',
    'button.siperan-kpi-btn.kpi-active{border-color:var(--card-accent,#2879B9)!important;',
    'box-shadow:0 0 0 2px var(--card-accent,#2879B9),0 12px 30px rgba(21,59,101,0.14)!important}'
  ].join('\\n');
  doc.head.appendChild(st);
}
function inner(c){
  var sub=c.sub?'<div class="gis-stat-sub" style="--sub-color:'+(c.sub_color||'#647B93')+'">'+esc(c.sub)+'</div>':'';
  var spark=c.spark_html?'<div class="gis-stat-spark">'+c.spark_html+'</div>':'';
  return '<div data-kpi-inner="1">'
    +'<div class="gis-stat-top"><div class="gis-stat-icon" style="--icon-bg:'+(c.icon_bg||'#EAF2FA')
    +';--icon-color:'+(c.icon_color||'#2879B9')+'">'+(c.icon_html||'')+'</div>'
    +'<div class="gis-stat-label">'+esc(c.label)+'</div></div>'
    +'<div class="gis-stat-body"><div><div class="gis-stat-val">'+esc(c.value)+'</div>'+sub+'</div>'+spark+'</div></div>';
}
function findBtn(c){
  var btns=doc.querySelectorAll('button');
  for(var i=0;i<btns.length;i++){
    var b=btns[i];
    if(b.dataset && b.dataset.kpiCard===c.key) return b;
    var t=(b.textContent||'').replace(/\\s+/g,' ').trim().toLowerCase();
    if(t===String(c.label).replace(/\\s+/g,' ').trim().toLowerCase()) return b;
  }
  return null;
}
function inject(c){
  var b=findBtn(c); if(!b) return;
  b.dataset.kpiCard=c.key;
  b.classList.add('siperan-kpi-btn');
  b.style.setProperty('--card-accent', c.accent||'#2879B9');
  b.classList.toggle('kpi-active', c.active===true);
  var sig=JSON.stringify(c);
  if(b.dataset.kpiSig!==sig || !b.querySelector('[data-kpi-inner]')){
    b.innerHTML=inner(c);
    b.dataset.kpiSig=sig;
  }
}
function scan(){ ensureCss(); CARDS.forEach(inject); }
scan();
[300,800,1500,3000].forEach(function(t){ setTimeout(scan,t); });
setInterval(scan,1500);
try{
  new MutationObserver(scan).observe(doc.body,{childList:true,subtree:true});
}catch(e){}
</script>
</body></html>"""


def render_kpi_cards_buttons(
    df_aktif: pd.DataFrame,
    tpt_nasional: float,
    label_nasional: str,
) -> None:
    """4 kartu KPI pertama sebagai st.button asli (terjamin klik), kartu ke-5 statis.

    Desain kartu (ikon, angka, sparkline, aksen warna, hover, highlight aktif)
    dipertahankan dengan injeksi CSS/DOM ringan dari iframe komponen — tombol
    tetap widget Streamlit native sehingga klik selalu memicu rerun.
    """
    if "kpi_card_active" not in st.session_state:
        st.session_state["kpi_card_active"] = None
    cards = build_kpi_cards_data(df_aktif, tpt_nasional, label_nasional)
    active = st.session_state["kpi_card_active"]

    cols = st.columns(5)
    for i, c in enumerate(cards[:4]):
        with cols[i]:
            st.button(
                c["label"],
                key=f"kpi_btn_{c['key']}",
                on_click=_kpi_card_on_click,
                args=(c["key"],),
                use_container_width=True,
            )
    with cols[4]:
        st.markdown(_kpi_card_static_html(cards[4]), unsafe_allow_html=True)

    payload = []
    for c in cards[:4]:
        payload.append({
            "key": c["key"],
            "label": c["label"],
            "value": c["value"],
            "sub": c.get("sub", ""),
            "sub_color": c.get("sub_color", "#647B93"),
            "accent": c.get("accent", "#2879B9"),
            "icon_bg": c.get("icon_bg", "#EAF2FA"),
            "icon_color": c.get("icon_color", "#2879B9"),
            "icon_html": c.get("icon_html", ""),
            "spark_html": c.get("spark_html", ""),
            "active": c["key"] == active,
        })
    html = _KPI_INJECTOR_TEMPLATE.replace("__CARDS_JSON__", json.dumps(payload))
    components.html(html, height=1, scrolling=False)


def style_plotly_fig(fig: Any, height: int | None = None, showlegend: bool | None = None) -> Any:
    """Menerapkan tema visual Ocean Blue GIS modern yang bersih pada grafik Plotly."""
    layout_kwargs: dict[str, Any] = {
        "paper_bgcolor": "#FFFFFF",
        "plot_bgcolor": "#FFFFFF",
        "font": dict(family="Inter, Plus Jakarta Sans, Segoe UI, sans-serif", color="#19334F", size=12),
        "title": dict(
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=14, color="#19334F"),
            x=0.01,
            xanchor="left",
        ),
        "hoverlabel": dict(
            bgcolor="#153B65",
            bordercolor="#55A9DC",
            font=dict(color="#FFFFFF", size=12, family="Inter, Segoe UI, sans-serif"),
        ),
    }
    if height is not None:
        layout_kwargs["height"] = height
    if showlegend is not None:
        layout_kwargs["showlegend"] = showlegend
    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        showgrid=True,
        gridcolor="#EAF2FA",
        gridwidth=1,
        zerolinecolor="#D7E4F0",
        linecolor="#D7E4F0",
        tickfont=dict(color="#647B93", size=11),
        title_font=dict(color="#19334F", size=12),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor="#EAF2FA",
        gridwidth=1,
        zerolinecolor="#D7E4F0",
        linecolor="#D7E4F0",
        tickfont=dict(color="#647B93", size=11),
        title_font=dict(color="#19334F", size=12),
    )
    return fig


def render_styled_table(
    df: pd.DataFrame,
    right_align_cols: set[str] | None = None,
    badge_cols: set[str] | None = None,
) -> None:
    """Merender DataFrame sebagai tabel analitik HTML responsif dengan header Deep Ocean dan badge zona."""
    if df is None or df.empty:
        return
    right_cols = right_align_cols or set()
    b_cols = badge_cols or set()

    auto_right = set(right_cols)
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            auto_right.add(str(col))

    headers = []
    for col in df.columns:
        cls = ' class="num"' if str(col) in auto_right else ""
        headers.append(f'<th{cls}>{html_lib.escape(str(col))}</th>')

    body_rows = []
    for _, row in df.iterrows():
        cells = []
        for col in df.columns:
            col_s = str(col)
            val = row[col]
            cls = ' class="num"' if col_s in auto_right else ""
            if col_s in b_cols and str(val) in (RED_ZONE, YELLOW_ZONE, GREEN_ZONE):
                cell_html = zone_badge_html(str(val))
            else:
                cell_html = html_lib.escape("-" if pd.isna(val) else str(val))
            cells.append(f"<td{cls}>{cell_html}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")

    st.markdown(
        f'<div class="gis-table-wrap"><table class="gis-table">'
        f'<thead><tr>{"".join(headers)}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        f'</table></div>',
        unsafe_allow_html=True,
    )


def render_zone_legend() -> None:
    parts = []
    for zona in (GREEN_ZONE, YELLOW_ZONE, RED_ZONE):
        parts.append(f"{ZONE_LABELS_ID[zona]} — {ZONE_COLORS[zona]}")
    parts.append("Tanpa data/peta — #9CA3AF")
    st.caption("Legenda zona: " + " | ".join(parts))


def recommendation_expander(row: pd.Series, level: str) -> None:
    from src.recommendations import get_zone_recommendation

    nama = str(row.get("provinsi") if level == "provinsi" else row.get("kabupaten_kota"))
    kwargs: dict[str, Any] = {"zona": str(row["zona"]), "nama_wilayah": nama}
    if "tpt_laki_laki" in row and "tpt_perempuan" in row:
        kwargs["tpt_laki"] = float(row["tpt_laki_laki"])
        kwargs["tpt_perempuan"] = float(row["tpt_perempuan"])
    elif "tpt_laki_laki_2025" in row:
        kwargs["tpt_laki"] = float(row["tpt_laki_laki_2025"])
        kwargs["tpt_perempuan"] = float(row["tpt_perempuan_2025"])
    if "perubahan_2026" in row and pd.notna(row.get("perubahan_2026")):
        kwargs["perubahan_2026"] = float(row["perubahan_2026"])
    rec = get_zone_recommendation(**kwargs)
    with st.expander("Rekomendasi Penanganan sesuai Zona Kerentanan", expanded=False):
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:0.6rem;margin-bottom:0.55rem">'
            f'<span class="section-tag">Prioritas: {html_lib.escape(str(rec["tingkat_prioritas"]))}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.write(rec["ringkasan"])
        for note in rec["catatan_kontekstual"]:
            st.markdown(f"- {note}")
        r1, r2, r3 = st.columns(3)
        with r1:
            st.markdown("**Pemerintah Daerah**")
            for item in rec["pemerintah_daerah"]:
                st.markdown(f"- {item}")
        with r2:
            st.markdown("**Mitra Ketenagakerjaan**")
            for item in rec.get("mitra_ketenagakerjaan", []):
                st.markdown(f"- {item}")
        with r3:
            st.markdown("**Masyarakat & Mitra**")
            for item in rec["masyarakat_dan_mitra"]:
                st.markdown(f"- {item}")


def tahun_label_kabkota(bundle: BPSDatasetBundle) -> str:
    tahun = bundle.kabkota_2025["tahun_data"].iloc[0] if "tahun_data" in bundle.kabkota_2025.columns else 2025
    return str(int(tahun))
