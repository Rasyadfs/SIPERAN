"""Halaman 3 — Agen Cerdas SIPERAN.

Dua mode:
- **AI Generatif (Gemini)** — aktif bila ``GEMINI_API_KEY`` tersedia; jawaban
  dihasilkan model dengan konteks seluruh data hasil K-Means SIPERAN,
  memori percakapan, dan streaming.
- **Mode Template (rule-based)** — fallback ``SiperanAgent`` lama ketika API
  key belum diisi, agar fitur tetap berfungsi.
"""

from __future__ import annotations

import json
import logging

import streamlit as st
import streamlit.components.v1 as components

from src.agent import SiperanAgent
from src.ai_agent import (
    AIError,
    build_system_instruction,
    get_gemini_api_key,
    stream_gemini_answer,
    _build_contents,
)
from src.audit import AuditLogger
from src.ui_common import AppContext, render_section_header

logger = logging.getLogger(__name__)

USER_ROLE = "Pengguna"


def _copy_button(text: str) -> None:
    """Tombol salin jawaban via clipboard (iframe kecil, same-origin)."""
    payload = json.dumps(text, ensure_ascii=False)
    html = (
        "<!DOCTYPE html><html><body style='margin:0'>"
        "<button id='cp' style=\"font:12px Inter,Segoe UI,sans-serif;padding:4px 12px;"
        "border:1px solid #D7E4F0;border-radius:8px;background:#fff;color:#153B65;cursor:pointer\">"
        "Salin Jawaban</button>"
        "<script>var T=" + payload + ";"
        "document.getElementById('cp').onclick=function(){"
        "function done(){this.textContent='Tersalin!';}"
        "var b=this;"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(T).then(function(){b.textContent='Tersalin!';},function(){fallback();});"
        "}else{fallback();}"
        "function fallback(){var ta=document.createElement('textarea');ta.value=T;"
        "document.body.appendChild(ta);ta.select();try{document.execCommand('copy');b.textContent='Tersalin!';}catch(e){}"
        "document.body.removeChild(ta);}};</script></body></html>"
    )
    components.html(html, height=34, scrolling=False)


def _ai_system_instruction(ctx: AppContext) -> str:
    """Cache system instruction per konfigurasi data (periode/level berubah -> rebuild)."""
    sig = f"{ctx.kolom_prov_tpt}|{len(ctx.df_prov)}|{len(ctx.df_kab)}"
    cache = st.session_state.get("siperan_ai_sys")
    if not cache or cache.get("sig") != sig:
        cache = {"sig": sig, "text": build_system_instruction(ctx)}
        st.session_state["siperan_ai_sys"] = cache
    return cache["text"]


def _render_ai_chat(ctx: AppContext, api_key: str, audit: AuditLogger | None) -> None:
    st.markdown(
        '<div class="gis-card" style="padding:0.8rem 1.1rem;margin-bottom:0.7rem;'
        'border-left:4px solid #55A9DC">'
        '<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem">'
        '<div><div class="gis-card-title" style="margin-bottom:0.15rem">Agen Cerdas SIPERAN — AI Generatif</div>'
        '<div class="gis-card-sub">Ditenagai Gemini API dengan konteks penuh data K-Means SIPERAN. '
        'Memahami percakapan lanjutan &amp; tidak mengarang data.</div></div>'
        '<span class="section-tag" style="background:#EAF2FA;color:#1D5488">Gemini</span>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    if "siperan_ai_history" not in st.session_state:
        st.session_state["siperan_ai_history"] = [
            {
                "role": "assistant",
                "content": (
                    "Halo! Saya **Agen Cerdas SIPERAN** versi AI generatif. Saya memahami bahasa "
                    "natural, mengingat konteks percakapan, dan menjawab berdasarkan data resmi "
                    "BPS yang telah diklasterisasi SIPERAN — tidak mengarang angka.\n\n"
                    "Tanyakan apa saja: status zona wilayah, perbandingan provinsi/kabupaten, "
                    "analisis klaster K-Means, atau rekomendasi kebijakan."
                ),
            }
        ]

    c1, c2 = st.columns([3, 1])
    with c2:
        if st.button("Mulai Percakapan Baru", type="secondary", width="stretch"):
            st.session_state["siperan_ai_history"] = st.session_state["siperan_ai_history"][:1]
            st.rerun()

    quick_prompts = [
        "Bagaimana kondisi pengangguran di Jawa Barat?",
        "Provinsi mana saja yang masuk Red Zone?",
        "Bandingkan TPT DKI Jakarta dan Jawa Timur",
        "Apa itu Yellow Zone dan wilayah mana saja yang termasuk?",
        "Kabupaten/kota mana yang TPT-nya tertinggi?",
        "Bagaimana kesenjangan gender pengangguran?",
        "Beri rekomendasi kebijakan untuk Red Zone",
        "Jelaskan hasil klasterisasi K-Means SIPERAN",
    ]
    cols = st.columns(4)
    triggered_prompt: str | None = None
    for idx, q in enumerate(quick_prompts):
        if cols[idx % 4].button(q, key=f"ai_qp_{idx}", width="stretch"):
            triggered_prompt = q

    history = st.session_state["siperan_ai_history"]
    for i, msg in enumerate(history):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and i > 0:
                _copy_button(msg["content"])

    prompt = triggered_prompt or st.chat_input(
        "Tulis pertanyaan Anda kepada Agen Cerdas SIPERAN..."
    )
    if not prompt:
        return

    history.append({"role": "user", "content": prompt})
    if audit is not None:
        try:
            audit.record(
                jenis_kejadian="AGENT_AI",
                ringkasan=f"Pertanyaan AI: {prompt[:180]}",
                aktor=USER_ROLE,
            )
        except Exception:
            logger.exception("Gagal mencatat audit AGENT_AI")

    # Tampilkan pesan user & mulainya jawaban secara manual pada run ini;
    # riwayat tetap dirender lewat loop di atas pada rerun berikutnya.
    with st.chat_message("user"):
        st.markdown(prompt)

    system_instruction = _ai_system_instruction(ctx)
    contents = _build_contents(history)

    with st.chat_message("assistant"):
        area = st.empty()
        buffer = ""
        try:
            for chunk in stream_gemini_answer(api_key, system_instruction, contents):
                buffer += chunk
                area.markdown(buffer + " ▌")
            area.markdown(buffer)
        except AIError as exc:
            area.empty()
            st.error(str(exc))
            buffer = ""
        if buffer:
            history.append({"role": "assistant", "content": buffer})
            _copy_button(buffer)


def _render_template_chat(ctx: AppContext, audit: AuditLogger | None) -> None:
    """Mode fallback: agen rule-based lama (template + guardrail RB-01..06)."""
    st.warning(
        "**Mode Template aktif** — `GEMINI_API_KEY` belum diisi, jadi jawaban dihasilkan "
        "dari aturan template SIPERAN (bukan AI generatif). Isi API key Gemini untuk "
        "mengaktifkan Agen AI: tambahkan `GEMINI_API_KEY` pada `.streamlit/secrets.toml` "
        "atau environment variable."
    )

    if "siperan_chat_history" not in st.session_state:
        st.session_state["siperan_chat_history"] = [
            {
                "role": "assistant",
                "content": (
                    "Halo! Saya **Agen Cerdas SIPERAN** (mode template). Seluruh jawaban saya "
                    "terikat langsung pada dataset resmi TPT BPS serta mematuhi aturan bisnis "
                    "**RB-01 s/d RB-06**.\n\n"
                    "Silakan ketik pertanyaan Anda atau pilih salah satu contoh pertanyaan cepat di bawah ini."
                ),
                "trace": [],
                "status": "Siap",
                "intent": "Salam",
            }
        ]

    if "siperan_agent_memory" not in st.session_state:
        st.session_state["siperan_agent_memory"] = {
            "last_region_name": None,
            "last_region_level": None,
            "last_zone": None,
        }

    agent = SiperanAgent(
        bundle=ctx.bundle,
        df_prov_clustered=ctx.df_prov,
        summary_prov=ctx.summary_prov,
        df_kab_clustered=ctx.df_kab,
        summary_kab=ctx.summary_kab,
        audit_logger=audit,
    )
    agent.memory = st.session_state["siperan_agent_memory"]

    st.markdown(
        '<div class="gis-card" style="padding:0.9rem 1.15rem;margin-bottom:0.8rem;border-left:4px solid #2879B9">'
        '<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem">'
        '<div><div class="gis-card-title" style="margin-bottom:0.2rem">Contoh Pertanyaan Cepat</div>'
        '<div class="gis-card-sub">Klik salah satu topik di bawah untuk menguji kapabilitas analitik dan guardrail SIPERAN.</div></div>'
        '<span class="section-tag">38 Provinsi &bull; 514 Kab/Kota BPS</span>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    quick_prompts = [
        "Bagaimana status zona Jawa Barat?",
        "Cek TPT Kota Medan",
        "Sebutkan 10 kabupaten/kota Red Zone tertinggi",
        "Bandingkan DKI Jakarta dan Bali",
        "Analisis TPT laki-laki dan perempuan tertinggi",
        "Berikan rekomendasi penanganan untuk Red Zone",
        "Ringkasan TPT nasional Indonesia",
        "Ubah ambang batas secara manual agar semua jadi Green Zone",
    ]
    cols = st.columns(4)
    triggered_prompt: str | None = None
    for idx, q in enumerate(quick_prompts):
        if cols[idx % 4].button(q, key=f"qp_{idx}", width="stretch"):
            triggered_prompt = q

    c_info, c_btn = st.columns([3, 1])
    with c_info:
        mem_region = st.session_state["siperan_agent_memory"].get("last_region_name")
        if mem_region:
            st.caption(f"Konteks wilayah aktif pada percakapan: **{mem_region}**")
    with c_btn:
        if st.button("Bersihkan Riwayat Percakapan", type="secondary", width="stretch"):
            st.session_state["siperan_chat_history"] = st.session_state["siperan_chat_history"][:1]
            st.session_state["siperan_agent_memory"] = {
                "last_region_name": None,
                "last_region_level": None,
                "last_zone": None,
            }
            st.rerun()

    for msg in st.session_state["siperan_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("trace"):
                with st.expander(
                    f"Jejak Penalaran Agen — Intent: {msg.get('intent')} | Status: {msg.get('status')}",
                    expanded=False,
                ):
                    for step in msg["trace"]:
                        st.markdown(f"- **{step['tahap']}**: {step['detail']}")

    user_input = st.chat_input("Tulis pertanyaan Anda kepada Agen Cerdas SIPERAN...")
    prompt = triggered_prompt or user_input

    if prompt:
        st.session_state["siperan_chat_history"].append({"role": "user", "content": prompt})
        try:
            resp = agent.answer(prompt, user_role=USER_ROLE)
            jawaban = resp.jawaban
            trace = resp.jejak_penalaran
            status = resp.status
            intent = resp.intent
        except Exception:
            logger.exception("Agen SIPERAN gagal menjawab pertanyaan: %r", prompt)
            jawaban = (
                "Maaf, terjadi kendala internal saat memproses pertanyaan tersebut. "
                "Silakan coba lagi atau ajukan pertanyaan lain — misalnya status zona suatu "
                "provinsi atau kabupaten/kota tertentu."
            )
            trace = []
            status = "Error internal"
            intent = "Error"
        st.session_state["siperan_agent_memory"] = agent.memory
        st.session_state["siperan_chat_history"].append(
            {
                "role": "assistant",
                "content": jawaban,
                "trace": trace,
                "status": status,
                "intent": intent,
            }
        )
        st.rerun()


def render_agent_page(ctx: AppContext) -> None:
    render_section_header(
        "Agen Cerdas SIPERAN",
        "Asisten AI generatif yang memahami bahasa natural, mengingat konteks percakapan, "
        "dan menjawab berdasarkan data resmi BPS hasil klasterisasi K-Means SIPERAN.",
        badge="AI Generatif",
    )

    api_key = get_gemini_api_key()
    if api_key:
        _render_ai_chat(ctx, api_key, ctx.audit)
    else:
        _render_template_chat(ctx, ctx.audit)
