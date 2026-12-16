"""Agen Cerdas SIPERAN generatif — integrasi Gemini API dengan konteks data SIPERAN.

Prinsip:
- API key dibaca dari environment variable ``GEMINI_API_KEY`` atau
  ``st.secrets["GEMINI_API_KEY"]`` — tidak pernah hardcode / masuk log.
- Seluruh data yang dikirim ke model adalah data hasil clustering K-Means
  Multi-Fitur yang sama dengan halaman Peta Utama (``ctx.df_prov``/``ctx.df_kab``).
- Model diinstruksikan untuk tidak mengarang angka; data mentah disertakan
  langsung dalam system instruction sehingga jawaban selalu ter-grounding.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Iterator

import pandas as pd
import requests
import streamlit as st

from src.clustering import ZONE_LABELS_ID
from src.ui_common import AppContext

GEMINI_MODEL_DEFAULT = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_HISTORY_MESSAGES = 20
MAX_ANSWER_TOKENS = 16384  # model Gemini 3.x: token "thinking" ikut memakan budget output
REQUEST_TIMEOUT = (15, 180)  # (connect, read)


class AIError(Exception):
    """Kesalahan yang dapat ditampilkan langsung ke pengguna (pesan ramah)."""


def get_gemini_api_key() -> str | None:
    """Ambil API key Gemini dari env atau st.secrets. Tidak pernah di-log."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    try:
        secrets = st.secrets
        value = secrets.get("GEMINI_API_KEY") if hasattr(secrets, "get") else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    except Exception:
        pass
    return None


def _fnum(value: Any, digits: int = 2) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "-"
    if pd.isna(v):
        return "-"
    return f"{v:.{digits}f}"


def _zone_id(zona: Any) -> str:
    z = str(zona or "")
    return z if z in ZONE_LABELS_ID else z


def _df_prov_tpt_col(ctx: AppContext) -> str:
    return ctx.kolom_prov_tpt


def _prov_table_lines(ctx: AppContext) -> list[str]:
    df = ctx.df_prov
    if df.empty:
        return []
    tpt_col = _df_prov_tpt_col(ctx)
    lines = [
        "| Provinsi | Zona | TPT Acuan | TPT Feb 2026 | TPT Agu 2026 | TPT Laki-laki | TPT Perempuan | Perubahan | Kepulauan |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for _, r in df.iterrows():
        lines.append(
            "| {prov} | {zona} | {tpt} | {feb} | {agu} | {l} | {p} | {chg} | {pulau} |".format(
                prov=r.get("provinsi", "-"),
                zona=_zone_id(r.get("zona")),
                tpt=_fnum(r.get(tpt_col)),
                feb=_fnum(r.get("tpt_februari_2026")),
                agu=_fnum(r.get("tpt_agustus_2026")),
                l=_fnum(r.get("tpt_laki_laki_2025")),
                p=_fnum(r.get("tpt_perempuan_2025")),
                chg=_fnum(r.get("perubahan_2026"), 2),
                pulau=r.get("pulau", "-"),
            )
        )
    return lines


def _kab_table_lines(ctx: AppContext) -> list[str]:
    df = ctx.df_kab
    if df.empty:
        return []
    lines = [
        "| Kabupaten/Kota | Provinsi | Zona | TPT Total | TPT Laki-laki | TPT Perempuan | Selisih Gender |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, r in df.iterrows():
        lines.append(
            "| {kab} | {prov} | {zona} | {tpt} | {l} | {p} | {sel} |".format(
                kab=r.get("kabupaten_kota", "-"),
                prov=r.get("provinsi", "-"),
                zona=_zone_id(r.get("zona")),
                tpt=_fnum(r.get("tpt_total")),
                l=_fnum(r.get("tpt_laki_laki")),
                p=_fnum(r.get("tpt_perempuan")),
                sel=_fnum(r.get("selisih_gender")),
            )
        )
    return lines


def _centroid_block(summary: Any, judul: str) -> list[str]:
    table = getattr(summary, "centroid_table", None)
    if table is None or getattr(table, "empty", True):
        return []
    lines = [f"### {judul}", "| Zona | Jumlah Wilayah | " + " | ".join(
        str(c) for c in table.columns if c != "zona"
    ) + " |", "|---|---|" + "---|" * (len(table.columns) - 1)]
    for _, r in table.iterrows():
        cells = [str(r.get("zona", "-")), str(int(r.get("jumlah_wilayah", 0)))]
        cells += [_fnum(r.get(c)) for c in table.columns if c not in ("zona", "jumlah_wilayah")]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def build_system_instruction(ctx: AppContext) -> str:
    """System instruction Gemini: peran, aturan, metodologi, dan SELURUH data SIPERAN."""
    tpt_col = _df_prov_tpt_col(ctx)
    parts: list[str] = [
        "Kamu adalah **Agen Cerdas SIPERAN**, asisten analitik untuk Sistem Pemetaan Pengangguran "
        "Indonesia yang dibangun di atas data resmi BPS.",
        "",
        "## Aturan utama",
        "- Jawab SELALU dalam Bahasa Indonesia yang natural, jelas, dan profesional.",
        "- SEMUA angka, nama wilayah, zona, dan statistik HARUS berasal dari data SIPERAN di bawah. "
        "DILARANG mengarang atau memperkirakan angka yang tidak ada di data.",
        "- Jika data tidak tersedia untuk menjawab, katakan dengan jujur dan sebutkan data apa yang tersedia.",
        "- Pahami konteks percakapan: pertanyaan lanjutan (\"bagaimana dengan X?\", \"lalu?\", \"dan provinsi itu?\") "
        "merujuk pada wilayah/topik yang sedang dibahas — lanjutkan analisisnya, jangan mulai dari nol.",
        "- Variasikan struktur jawaban: jangan selalu pakai daftar bernomor atau pembuka yang sama. "
        "Sesuaikan panjang jawaban dengan kompleksitas pertanyaan; gunakan tabel Markdown untuk perbandingan.",
        "- Jawab LENGKAP sampai tuntas: bila pengguna meminta daftar/N cara, penuhi seluruh jumlah "
        "yang diminta dalam satu jawaban — jangan berhenti di tengah atau meminta dilanjutkan.",
        "- Akhiri analisis wilayah dengan rekomendasi kebijakan yang relevan bila tepat.",
        "- Kamu boleh membahas konsep pengangguran/TPT secara umum, tetapi bedakan jelas antara "
        "pengetahuan umum dan data SIPERAN.",
        "",
        "## Metodologi klasterisasi SIPERAN",
        "- Metode: K-Means Multi-Fitur (StandardScaler, k=3), deterministik.",
        f"- Fitur provinsi: TPT acuan periode {ctx.label_periode_prov} ({tpt_col}), TPT laki-laki & perempuan 2025, selisih gender, perubahan TPT.",
        "- Fitur kabupaten/kota: TPT total, TPT laki-laki, TPT perempuan, selisih gender (dataset BPS 2025).",
        "- Zona ditentukan oleh rata-rata centroid ternormalisasi: terendah = Green Zone (kerentanan rendah), "
        "tengah = Yellow Zone (sedang/waspada), tertinggi = Red Zone (tinggi).",
        "- Setiap wilayah juga memiliki 'jarak_pusat_klaster' dan 'alasan_zona' (penjelasan fitur yang menonjol).",
        "",
    ]

    for label, summary in (("Provinsi", ctx.summary_prov), ("Kabupaten/Kota", ctx.summary_kab)):
        s = summary
        parts += [
            f"## Ringkasan klaster {label}",
            f"- Total: {getattr(s, 'jumlah_total', '-')} | Red: {getattr(s, 'jumlah_red', '-')} | "
            f"Yellow: {getattr(s, 'jumlah_yellow', '-')} | Green: {getattr(s, 'jumlah_green', '-')}",
            f"- Silhouette: {_fnum(getattr(s, 'silhouette', None), 3)} | Inertia: {_fnum(getattr(s, 'inertia', None), 0)}",
            f"- Ambang deskriptif kolom acuan: hijau maks {_fnum(getattr(s, 'ambang_hijau_maks', None))}, "
            f"kuning maks {_fnum(getattr(s, 'ambang_kuning_maks', None))}, rata-rata {_fnum(getattr(s, 'rata_rata', None))}, "
            f"median {_fnum(getattr(s, 'median', None))}, min {_fnum(getattr(s, 'minimum', None))}, maks {_fnum(getattr(s, 'maksimum', None))}",
            "",
        ]
        parts += _centroid_block(s, f"Centroid {label}")
        parts.append("")

    nas = ctx.bundle.nasional_2026 if hasattr(ctx.bundle, "nasional_2026") else {}
    nas_kab = ctx.bundle.nasional_2025 if hasattr(ctx.bundle, "nasional_2025") else {}
    parts += [
        "## Statistik nasional",
        f"- TPT nasional provinsi periode {ctx.label_periode_prov}: {_fnum(nas.get(tpt_col))}%",
    ]
    if nas_kab:
        parts.append(f"- TPT nasional kabupaten/kota 2025: {_fnum(nas_kab.get('tpt_total_2025'))}%")
    parts.append("")

    parts += [
        "## Data lengkap — tingkat Provinsi (38 wilayah)",
        *(_prov_table_lines(ctx) or ["(tidak tersedia)"]),
        "",
        "## Data lengkap — tingkat Kabupaten/Kota (514 wilayah)",
        *(_kab_table_lines(ctx) or ["(tidak tersedia)"]),
    ]
    return "\n".join(parts)


def _build_contents(history: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Riwayat chat SIPERAN -> format contents Gemini (role user/model)."""
    contents: list[dict[str, Any]] = []
    for m in history[-MAX_HISTORY_MESSAGES:]:
        role = "model" if m.get("role") == "assistant" else "user"
        text = str(m.get("content", ""))[:6000]
        if not text.strip():
            continue
        contents.append({"role": role, "parts": [{"text": text}]})
    # Gemini mewajibkan giliran pertama role 'user'
    while contents and contents[0]["role"] != "user":
        contents.pop(0)
    return contents


def _api_endpoint(stream: bool) -> str:
    method = "streamGenerateContent" if stream else "generateContent"
    return f"{GEMINI_BASE_URL}/{GEMINI_MODEL_DEFAULT}:{method}?alt=sse" if stream else f"{GEMINI_BASE_URL}/{GEMINI_MODEL_DEFAULT}:{method}"


def _extract_text(payload: dict[str, Any]) -> str:
    try:
        parts = payload["candidates"][0]["content"]["parts"]
        return "".join(
            p.get("text", "")
            for p in parts
            if isinstance(p, dict) and p.get("text") and not p.get("thought")
        )
    except (KeyError, IndexError, TypeError):
        return ""


def _friendly_api_error(exc: requests.HTTPError) -> str:
    status = exc.response.status_code if exc.response is not None else 0
    detail = ""
    try:
        detail = exc.response.json().get("error", {}).get("message", "") if exc.response is not None else ""
    except Exception:
        pass
    if status == 400 and "API key" in detail:
        return "API key Gemini tidak valid. Periksa kembali GEMINI_API_KEY."
    if status == 429:
        return "Batas penggunaan Gemini API terlampaui (quota). Coba lagi beberapa saat lagi."
    if status in (401, 403):
        return "Akses Gemini API ditolak — periksa API key dan status langganan model."
    if status == 404:
        return f"Model '{GEMINI_MODEL_DEFAULT}' tidak ditemukan — periksa nama model."
    if status >= 500:
        return "Layanan Gemini sedang mengalami gangguan. Coba lagi nanti."
    return f"Gemini API mengembalikan error (HTTP {status}). {detail}".strip()


def stream_gemini_answer(
    api_key: str,
    system_instruction: str,
    contents: list[dict[str, Any]],
) -> Iterator[str]:
    """Streaming jawaban Gemini via SSE; yield potongan teks."""
    url = _api_endpoint(stream=True)
    body = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": MAX_ANSWER_TOKENS,
        },
    }
    try:
        resp = requests.post(
            url,
            params={"key": api_key},
            json=body,
            timeout=REQUEST_TIMEOUT,
            stream=True,
        )
        if resp.status_code != 200:
            raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
        full = ""
        for raw in resp.iter_lines(decode_unicode=True):
            if not raw or not raw.startswith("data:"):
                continue
            payload_text = raw[5:].strip()
            if not payload_text:
                continue
            try:
                payload = json.loads(payload_text)
            except json.JSONDecodeError:
                continue
            chunk = _extract_text(payload)
            if chunk:
                # SSE mengirim akumulasi per bagian; hindari duplikasi dengan hanya
                # mengambil selisih terhadap teks yang sudah dikirim.
                if chunk.startswith(full):
                    delta = chunk[len(full):]
                    full = chunk
                else:
                    delta = chunk
                if delta:
                    yield delta
        if not full:
            raise AIError("Model tidak menghasilkan jawaban. Coba ulangi pertanyaan.")
    except requests.HTTPError as exc:
        raise AIError(_friendly_api_error(exc)) from exc
    except requests.RequestException as exc:
        raise AIError(
            "Tidak dapat terhubung ke Gemini API. Periksa koneksi internet Anda."
        ) from exc


def generate_gemini_answer(
    api_key: str,
    system_instruction: str,
    contents: list[dict[str, Any]],
) -> str:
    """Non-streaming fallback (uji coba / kasus streaming tidak tersedia)."""
    url = _api_endpoint(stream=False)
    body = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": MAX_ANSWER_TOKENS},
    }
    try:
        resp = requests.post(url, params={"key": api_key}, json=body, timeout=REQUEST_TIMEOUT)
        if resp.status_code != 200:
            raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
        text = _extract_text(resp.json())
        if not text:
            raise AIError("Model tidak menghasilkan jawaban. Coba ulangi pertanyaan.")
        return text
    except requests.HTTPError as exc:
        raise AIError(_friendly_api_error(exc)) from exc
    except requests.RequestException as exc:
        raise AIError("Tidak dapat terhubung ke Gemini API. Periksa koneksi internet Anda.") from exc
