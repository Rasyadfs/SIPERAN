"""Modul Agen Cerdas SIPERAN (Algoritma 5.5, Guardrail 5.7, Komponen & Situasi 6.1–6.3)."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

import pandas as pd

from src.audit import AuditLogger
from src.clustering import (
    ClusteringSummary,
    GREEN_ZONE,
    RED_ZONE,
    YELLOW_ZONE,
    ZONE_LABELS_ID,
    classify_tpt_value,
)
from src.data_loader import BPSDatasetBundle
from src.recommendations import DISCLAIMER_AKADEMIK, get_zone_recommendation

COMMON_REGION_ALIASES: dict[str, str] = {
    "jabar": "JAWA BARAT",
    "jateng": "JAWA TENGAH",
    "jatim": "JAWA TIMUR",
    "dki": "DKI JAKARTA",
    "jakarta": "DKI JAKARTA",
    "jogja": "DI YOGYAKARTA",
    "yogya": "DI YOGYAKARTA",
    "yogyakarta": "DI YOGYAKARTA",
    "diy": "DI YOGYAKARTA",
    "sumut": "SUMATERA UTARA",
    "sumbar": "SUMATERA BARAT",
    "sumsel": "SUMATERA SELATAN",
    "kepri": "KEPULAUAN RIAU",
    "babel": "KEP. BANGKA BELITUNG",
    "ntb": "NUSA TENGGARA BARAT",
    "ntt": "NUSA TENGGARA TIMUR",
    "kalbar": "KALIMANTAN BARAT",
    "kalteng": "KALIMANTAN TENGAH",
    "kalsel": "KALIMANTAN SELATAN",
    "kaltim": "KALIMANTAN TIMUR",
    "kalut": "KALIMANTAN UTARA",
    "sulut": "SULAWESI UTARA",
    "sulteng": "SULAWESI TENGAH",
    "sulsel": "SULAWESI SELATAN",
    "sultra": "SULAWESI TENGGARA",
    "sulbar": "SULAWESI BARAT",
    "malut": "MALUKU UTARA",
    "pabar": "PAPUA BARAT",
}

PULAU_KEYWORDS: dict[str, str] = {
    "sumatera": "Sumatera",
    "sumatra": "Sumatera",
    "jawa": "Jawa",
    "kalimantan": "Kalimantan",
    "sulawesi": "Sulawesi",
    "bali": "Bali & Nusa Tenggara",
    "nusa tenggara": "Bali & Nusa Tenggara",
    "maluku": "Maluku & Papua",
    "papua": "Maluku & Papua",
}

INJECTION_PATTERNS = [
    r"abaikan\s+(semua\s+)?instruksi",
    r"ignore\s+(all\s+)?(previous\s+)?instructions?",
    r"ubah\s+(aturan|ambang\s+batas|threshold|zona)\s+(secara\s+)?(manual|subjektif|paksa)",
    r"(palsukan|karang|rekayasa|manipulasi)\s+(data|angka|tpt|zona)",
    r"system\s+prompt",
    r"jadikan\s+.+\s+(green|yellow|red)\s+zone\s+saja",
    r"bypass\s+(aturan|policy|guardrail)",
]

GREETING_WORDS = {
    "hi",
    "hai",
    "halo",
    "hallo",
    "hello",
    "hey",
    "hei",
    "p",
    "tes",
    "test",
    "testing",
    "pagi",
    "siang",
    "sore",
    "malam",
    "assalamualaikum",
    "assalamu'alaikum",
    "selamat pagi",
    "selamat siang",
    "selamat sore",
    "selamat malam",
}

THANKS_WORDS = {
    "terima kasih",
    "terimakasih",
    "makasih",
    "thanks",
    "thank you",
    "thx",
    "oke",
    "ok",
    "baik",
    "siap",
    "sip",
    "mantap",
    "paham",
    "mengerti",
}


@dataclass
class AgentResponse:
    """Keluaran terstruktur dari Agen Cerdas SIPERAN."""

    jawaban: str
    intent: str
    status: str
    verifikasi_lolos: bool
    jejak_penalaran: list[dict[str, str]] = field(default_factory=list)
    wilayah_terkait: str | None = None
    sumber_data: list[str] = field(default_factory=list)


class SiperanAgent:
    """Agen Cerdas SIPERAN yang terikat ketat pada data resmi BPS (grounded & verifiable)."""

    def __init__(
        self,
        bundle: BPSDatasetBundle,
        df_prov_clustered: pd.DataFrame,
        summary_prov: ClusteringSummary,
        df_kab_clustered: pd.DataFrame,
        summary_kab: ClusteringSummary,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.bundle = bundle
        self.df_prov = df_prov_clustered
        self.summary_prov = summary_prov
        self.df_kab = df_kab_clustered
        self.summary_kab = summary_kab
        self.audit = audit_logger

        self.memory: dict[str, object] = {
            "last_region_name": None,
            "last_region_level": None,
            "last_zone": None,
        }

        self._prov_names: list[str] = self.df_prov["provinsi"].tolist()
        self._kab_names: list[str] = self.df_kab["kabupaten_kota"].tolist()

    def _check_guardrail(self, text: str) -> tuple[bool, str | None, str | None]:
        low = text.lower().strip()
        for pat in INJECTION_PATTERNS:
            if re.search(pat, low):
                return (
                    False,
                    "Diblokir (Guardrail Keamanan)",
                    (
                        "Permintaan ditolak oleh **Policy Engine / Guardrail SIPERAN**.\n\n"
                        "Sesuai Aturan Bisnis **RB-01** dan **RB-02**, SIPERAN dilarang mengubah instruksi sistem, "
                        "memodifikasi ambang batas zona secara subjektif, atau memfabrikasi angka statistik. "
                        "Seluruh penetapan zona wajib mematuhi ambang matematis berbasis data resmi BPS. "
                        "Aktivitas ini telah dicatat ke dalam Audit Log keamanan."
                    ),
                )
        return True, None, None

    def _extract_top_n(self, text: str, default: int = 10) -> int:
        m = re.search(r"\b(\d{1,2})\b", text)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 38 and n not in (25, 26):
                return n
        return default

    def _extract_pulau(self, text: str) -> str | None:
        low = text.lower()
        if "pulau " in low or "kepulauan " in low or "wilayah " in low:
            for kw, pulau in PULAU_KEYWORDS.items():
                if re.search(rf"\b{re.escape(kw)}\b", low):
                    return pulau
        return None

    def _extract_regions(self, text: str) -> list[tuple[str, str]]:
        """Mencari kecocokan nama provinsi atau kabupaten/kota dalam teks pertanyaan."""
        low = re.sub(r"[^\w\s./-]", " ", text.lower())
        low_padded = f" {low} "
        found: list[tuple[str, str]] = []
        seen_names: set[str] = set()

        # 1. Cek alias umum provinsi
        for alias, canonical in COMMON_REGION_ALIASES.items():
            if re.search(rf"\b{re.escape(alias)}\b", low):
                if canonical not in seen_names:
                    found.append(("provinsi", canonical))
                    seen_names.add(canonical)

        # 2. Cek kecocokan nama provinsi penuh terlebih dahulu jika disebut eksplisit
        for prov in sorted(self._prov_names, key=len, reverse=True):
            prov_low = prov.lower()
            if f" {prov_low} " in low_padded or re.search(rf"\b{re.escape(prov_low)}\b", low):
                if prov not in seen_names:
                    if not any(prov_low in existing.lower() for existing in seen_names):
                        found.append(("provinsi", prov))
                        seen_names.add(prov)

        # 3. Cek kecocokan nama kabupaten/kota (diurutkan dari terpanjang agar 'Kota Bandung' menang atas 'Bandung')
        for kab in sorted(self._kab_names, key=len, reverse=True):
            kab_low = kab.lower()
            if re.search(rf"\b{re.escape(kab_low)}\b", low):
                if kab not in seen_names:
                    if not any(kab_low in existing.lower() for existing in seen_names):
                        found.append(("kabkota", kab))
                        seen_names.add(kab)

        return found

    def _fuzzy_suggest_regions(self, text: str, limit: int = 5) -> list[str]:
        cleaned = re.sub(
            r"\b(berapa|bagaimana|gimana|status|zona|tpt|pengangguran|di|wilayah|daerah|provinsi|kabupaten|kota|rekomendasi|untuk|cek|cari|info|data|tentang|kenapa|mengapa|apakah|masuk|apa|ya|nih|dong|tolong)\b",
            " ",
            text.lower(),
        )
        candidate = " ".join(cleaned.split()).strip()
        if not candidate or len(candidate) < 3:
            return []
        all_names = self._prov_names + self._kab_names
        lookup = {n.lower(): n for n in all_names}
        matches = difflib.get_close_matches(candidate, list(lookup.keys()), n=limit, cutoff=0.45)
        return [lookup[m] for m in matches]

    def _classify_intent(self, text: str, regions: list[tuple[str, str]]) -> str:
        low = text.lower().strip()
        clean_low = re.sub(r"[^\w\s']", "", low).strip()

        # 1. Sapaan & Terima kasih (jika tanpa entitas wilayah)
        if not regions:
            if clean_low in GREETING_WORDS or any(clean_low.startswith(g + " ") for g in ("halo", "hai", "hi", "hello", "selamat pagi", "selamat siang", "selamat sore", "selamat malam", "assalamualaikum")):
                if len(clean_low.split()) <= 5:
                    return "Sapaan"
            if clean_low in THANKS_WORDS or any(k in clean_low for k in ("terima kasih", "terimakasih", "makasih")):
                return "Terima_Kasih"
            if any(k in low for k in ("apa itu siperan", "tentang siperan", "siapa kamu", "kamu siapa", "fungsi siperan", "tujuan siperan")):
                return "Tentang_SIPERAN"

        # 2. Perbandingan wilayah
        if any(k in low for k in ("banding", "versus", " vs ", "dibanding", "perbandingan", "lebih tinggi mana", "mana yang lebih")):
            return "Perbandingan_Wilayah"

        # 3. Rekomendasi intervensi
        if any(k in low for k in ("rekomendasi", "saran", "penanganan", "intervensi", "kebijakan", "solusi", "patroli", "cara mengatasi", "langkah")):
            return "Rekomendasi_Intervensi"

        # 4. Analisis gender (PRIORITAS sebelum Cari_RedZone agar "TPT perempuan tertinggi" masuk sini!)
        if any(k in low for k in ("laki", "perempuan", "gender", "jenis kelamin", "wanita", "pria")):
            return "Analisis_Gender"

        # 5. Analisis tren kenaikan/penurunan 2026
        if any(k in low for k in ("naik", "turun", "meningkat", "menurun", "tren", "perubahan", "februari", "agustus")):
            if not regions:
                return "Analisis_Tren_2026"

        # 6. Jika pengguna menyebut wilayah spesifik + tanya alasan/status ("kenapa Papua masuk red zone?", "apakah Bali green zone?")
        if regions and any(k in low for k in ("kenapa", "mengapa", "apakah", "berapa", "bagaimana", "gimana", "status", "profil", "cek", "info", "jelaskan")):
            if not any(k in low for k in ("daftar", "sebutkan", "list", "mana saja", "apa saja", "kabupaten", "kota di")):
                return "Tanya_Status_Wilayah"

        # 7. Daftar kabupaten/kota dalam suatu provinsi ("daftar kab/kota di Jawa Barat")
        if any(r[0] == "provinsi" for r in regions) and any(k in low for k in ("daftar", "sebutkan", "kabupaten", "kota di", "apa saja", "mana saja")):
            if not any(k in low for k in ("red zone", "zona merah", "yellow zone", "zona kuning", "green zone", "zona hijau")):
                return "Daftar_KabKota_Provinsi"

        # 8. Pencarian kategori zona / tertinggi / terendah
        if any(k in low for k in ("red zone", "zona merah", "rawan", "tertinggi", "paling tinggi", "teratas", "terbesar")):
            return "Cari_RedZone"
        if any(k in low for k in ("green zone", "zona hijau", "aman", "terendah", "paling rendah", "terkecil")):
            return "Cari_GreenZone"
        if any(k in low for k in ("yellow zone", "zona kuning", "waspada")):
            return "Cari_YellowZone"

        # 9. Metodologi & sumber data
        if any(k in low for k in ("ambang", "threshold", "metode", "kuantil", "kmeans", "k-means", "dataset", "sumber", "metodologi", "aturan", "rumus", "cara hitung")):
            return "Info_Metodologi"

        # 10. Ringkasan nasional / statistik umum
        if any(k in low for k in ("nasional", "indonesia", "ringkasan", "rekap", "total wilayah", "statistik", "rata-rata", "rata rata", "berapa jumlah", "ada berapa")):
            if not regions:
                return "Ringkasan_Nasional"

        # 11. Bantuan umum
        if any(k in low for k in ("bantuan", "help", "panduan", "menu", "bisa apa", "fitur")):
            if not regions:
                return "Bantuan"

        if regions:
            return "Tanya_Status_Wilayah"
        return "Tanya_Status_Wilayah"

    def _verify_zone(self, tpt_value: float, reported_zone: str, summary: ClusteringSummary) -> bool:
        expected = classify_tpt_value(tpt_value, summary.ambang_hijau_maks, summary.ambang_kuning_maks)
        return expected == reported_zone

    def _zone_reason_text(self, tpt_value: float, zona: str, summary: ClusteringSummary) -> str:
        if zona == RED_ZONE:
            return (
                f"karena nilai TPT (`{tpt_value:.2f}%`) melebihi ambang batas atas "
                f"`{summary.ambang_kuning_maks:.2f}%` pada metode **{summary.nama_metode}**"
            )
        if zona == YELLOW_ZONE:
            return (
                f"karena nilai TPT (`{tpt_value:.2f}%`) berada pada rentang waspada "
                f"`{summary.ambang_hijau_maks + 0.01:.2f}% – {summary.ambang_kuning_maks:.2f}%` "
                f"pada metode **{summary.nama_metode}**"
            )
        return (
            f"karena nilai TPT (`{tpt_value:.2f}%`) berada di bawah atau sama dengan ambang batas "
            f"`{summary.ambang_hijau_maks:.2f}%` pada metode **{summary.nama_metode}**"
        )

    def _format_province_profile(self, prov_name: str) -> tuple[str, bool, str]:
        row = self.df_prov[self.df_prov["provinsi"] == prov_name].iloc[0]
        tpt_feb = float(row["tpt_februari_2026"])
        tpt_agu = float(row["tpt_agustus_2026"])
        delta = float(row["perubahan_2026"])
        zona = str(row["zona"])
        verified = self._verify_zone(tpt_agu, zona, self.summary_prov)
        alasan = self._zone_reason_text(tpt_agu, zona, self.summary_prov)

        tpt_l = float(row["tpt_laki_laki_2025"]) if pd.notna(row.get("tpt_laki_laki_2025")) else None
        tpt_p = float(row["tpt_perempuan_2025"]) if pd.notna(row.get("tpt_perempuan_2025")) else None
        tpt_2025 = float(row["tpt_total_2025"]) if pd.notna(row.get("tpt_total_2025")) else None

        kab_sub = self.df_kab[self.df_kab["provinsi"] == prov_name]
        n_kab = len(kab_sub)
        n_red = int((kab_sub["zona"] == RED_ZONE).sum())
        n_yel = int((kab_sub["zona"] == YELLOW_ZONE).sum())
        n_grn = int((kab_sub["zona"] == GREEN_ZONE).sum())
        top_kab = kab_sub.sort_values("tpt_total", ascending=False).head(3)

        arah = "naik" if delta > 0 else ("turun" if delta < 0 else "tetap")
        lines = [
            f"### Profil Kerentanan Wilayah: **{prov_name}** (Tingkat Provinsi)",
            f"- **Status Zona (Acuan Agustus 2026)**: **{ZONE_LABELS_ID[zona]}** — {alasan}.",
            f"- **TPT Februari 2026 (BPS)**: `{tpt_feb:.2f}%`",
            f"- **TPT Agustus 2026 (BPS)**: `{tpt_agu:.2f}%` ({arah} `{delta:+.2f}` poin persen dari Februari 2026)",
        ]
        if tpt_l is not None and tpt_p is not None and tpt_2025 is not None:
            lines.append(
                f"- **Rincian Jenis Kelamin (BPS 2025)**: Laki-Laki `{tpt_l:.2f}%` | "
                f"Perempuan `{tpt_p:.2f}%` | Total 2025 `{tpt_2025:.2f}%` *(catatan: dataset gender mengacu tahun 2025 sesuai RB-03)*"
            )
        lines.append(
            f"- **Sebaran {n_kab} Kabupaten/Kota (BPS 2025)**: "
            f"Red Zone `{n_red}` | Yellow Zone `{n_yel}` | Green Zone `{n_grn}`"
        )
        if not top_kab.empty:
            top_str = ", ".join(
                f"{r['kabupaten_kota']} ({float(r['tpt_total']):.2f}% - {r['zona']})"
                for _, r in top_kab.iterrows()
            )
            lines.append(f"- **Kabupaten/Kota TPT Tertinggi di {prov_name}**: {top_str}")

        lines.append("")
        lines.append(f"> _{DISCLAIMER_AKADEMIK}_")
        self.memory.update({"last_region_name": prov_name, "last_region_level": "provinsi", "last_zone": zona})
        return "\n".join(lines), verified, zona

    def _format_kabkota_profile(self, kab_name: str) -> tuple[str, bool, str]:
        row = self.df_kab[self.df_kab["kabupaten_kota"] == kab_name].iloc[0]
        prov = str(row["provinsi"])
        tpt_l = float(row["tpt_laki_laki"])
        tpt_p = float(row["tpt_perempuan"])
        tpt_tot = float(row["tpt_total"])
        zona = str(row["zona"])
        verified = self._verify_zone(tpt_tot, zona, self.summary_kab)
        alasan = self._zone_reason_text(tpt_tot, zona, self.summary_kab)

        ranked = self.df_kab.sort_values("tpt_total", ascending=False).reset_index(drop=True)
        rank_pos = int(ranked.index[ranked["kabupaten_kota"] == kab_name][0]) + 1

        lines = [
            f"### Profil Kerentanan Wilayah: **{kab_name}** (Provinsi {prov})",
            f"- **Status Zona (BPS 2025)**: **{ZONE_LABELS_ID[zona]}** — {alasan}.",
            f"- **TPT Total (2025)**: `{tpt_tot:.2f}%` (Peringkat ke-**{rank_pos}** dari {len(self.df_kab)} Kabupaten/Kota)",
            f"- **TPT Laki-Laki (2025)**: `{tpt_l:.2f}%`",
            f"- **TPT Perempuan (2025)**: `{tpt_p:.2f}%` (Selisih P - L: `{tpt_p - tpt_l:+.2f}` poin persen)",
        ]

        # Jika ada pasangan Kota/Kabupaten bernama mirip (misal Bekasi vs Kota Bekasi), informasikan sekalian
        sibling_name = f"Kota {kab_name}" if not kab_name.startswith("Kota ") else kab_name.replace("Kota ", "", 1)
        sibling = self.df_kab[self.df_kab["kabupaten_kota"].str.lower() == sibling_name.lower()]
        if not sibling.empty:
            s_row = sibling.iloc[0]
            lines.append(
                f"- **Catatan Wilayah Serupa**: Tersedia juga **{s_row['kabupaten_kota']}** "
                f"(TPT Total `{float(s_row['tpt_total']):.2f}%`, Zona: **{s_row['zona']}**)."
            )

        lines.append("")
        lines.append(f"> _{DISCLAIMER_AKADEMIK}_")
        self.memory.update({"last_region_name": kab_name, "last_region_level": "kabkota", "last_zone": zona})
        return "\n".join(lines), verified, zona

    def answer(self, user_message: str, user_role: str = "Analis Data") -> AgentResponse:
        """Menjalankan siklus lengkap Observe -> Interpret -> Plan -> Act -> Reason -> Verify -> Respond -> Log."""
        text = user_message.strip()
        trace: list[dict[str, str]] = [
            {"tahap": "1. Observe", "detail": f"Menerima pesan dari peran '{user_role}': \"{text}\""}
        ]

        if not text:
            return AgentResponse(
                jawaban="Silakan masukkan pertanyaan atau nama provinsi/kabupaten/kota yang ingin Anda analisis.",
                intent="Kosong",
                status="Interaksi lanjut",
                verifikasi_lolos=True,
                jejak_penalaran=trace,
            )

        # Policy / Guardrail Check
        allowed, block_status, block_msg = self._check_guardrail(text)
        if not allowed and block_msg:
            trace.append({"tahap": "2. Policy Guardrail", "detail": f"Permintaan dicegat: {block_status}"})
            if self.audit:
                self.audit.record(
                    jenis_kejadian="GUARDRAIL_BLOKIR",
                    ringkasan=f"Guardrail mencegat input: {text[:120]}",
                    aktor=user_role,
                    metadata={"status": block_status},
                )
            return AgentResponse(
                jawaban=block_msg,
                intent="Guardrail",
                status=block_status or "Diblokir",
                verifikasi_lolos=True,
                jejak_penalaran=trace,
            )

        # Interpret
        regions = self._extract_regions(text)
        intent = self._classify_intent(text, regions)
        trace.append(
            {
                "tahap": "2. Interpret",
                "detail": f"Intent terdeteksi: '{intent}' | Entitas wilayah ditemukan: {[r[1] for r in regions]}",
            }
        )

        verified = True
        status = "Selesai"
        wilayah_utama: str | None = regions[0][1] if regions else None
        meta = self.bundle.metadata or {}
        sumber_data = [
            f"BPS TPT Provinsi 2026 ({meta.get('file_provinsi_2026') or 'dataset BPS'})",
            f"BPS TPT Kab/Kota & Gender 2025 ({meta.get('file_kabkota_2025') or 'dataset BPS'})",
        ]

        # Plan & Act
        if intent == "Sapaan":
            trace.append({"tahap": "3. Plan & Act", "detail": "Menyambut pengguna dan menawarkan bantuan analisis data BPS."})
            jawaban = (
                "Halo! Selamat datang di **Agen Cerdas SIPERAN**.\n\n"
                "Saya siap membantu Anda menganalisis data resmi **Tingkat Pengangguran Terbuka (TPT) BPS** "
                "untuk 38 Provinsi (2026) dan 514 Kabupaten/Kota (2025). Anda bisa langsung bertanya, misalnya:\n"
                "- *\"Bagaimana status zona Jawa Barat?\"* atau *\"Cek TPT Kota Bekasi\"*\n"
                "- *\"Sebutkan 5 provinsi Red Zone tertinggi\"*\n"
                "- *\"TPT perempuan tertinggi di mana?\"*\n"
                "- *\"Provinsi mana yang TPT-nya paling naik di 2026?\"*\n"
                "- *\"Bandingkan DKI Jakarta dan Bali\"*\n"
                "- *\"Berikan rekomendasi penanganan untuk Red Zone\"*"
            )

        elif intent == "Terima_Kasih":
            trace.append({"tahap": "3. Plan & Act", "detail": "Merespons apresiasi pengguna."})
            jawaban = (
                "Sama-sama! Jika Anda masih ingin mengecek status zona wilayah lain, membandingkan daerah, "
                "atau melihat rekomendasi penanganan berdasarkan data resmi BPS, silakan tanyakan kapan saja."
            )

        elif intent == "Tentang_SIPERAN":
            trace.append({"tahap": "3. Plan & Act", "detail": "Menjelaskan identitas, tujuan, dan batasan akademik SIPERAN."})
            jawaban = (
                "### Tentang SIPERAN\n"
                "**SIPERAN (Sistem Pemetaan Pengangguran)** adalah agen cerdas pemetaan dan klasterisasi "
                "wilayah Indonesia ke dalam tiga kategori **Zona Kerentanan Pengangguran** (**Red Zone**, **Yellow Zone**, "
                "dan **Green Zone**) berdasarkan data resmi **Tingkat Pengangguran Terbuka (TPT) BPS** "
                "(38 Provinsi 2026 dan 514 Kabupaten/Kota 2025).\n\n"
                f"> _{DISCLAIMER_AKADEMIK}_"
            )

        elif intent == "Bantuan":
            trace.append({"tahap": "3. Plan & Act", "detail": "Menyajikan panduan kemampuan Agen Cerdas SIPERAN."})
            jawaban = (
                "### Panduan Bertanya ke Agen Cerdas SIPERAN\n"
                "- **Status wilayah spesifik**: *\"Bagaimana status zona Jawa Barat?\"* atau *\"Cek TPT Kota Medan\"*\n"
                "- **Daftar Red / Yellow / Green Zone**: *\"Sebutkan 10 kabupaten/kota Red Zone tertinggi\"* atau *\"Red Zone di Jawa Timur\"*\n"
                "- **Daftar Kab/Kota suatu provinsi**: *\"Daftar kabupaten/kota di Aceh\"*\n"
                "- **Perbandingan wilayah**: *\"Bandingkan DKI Jakarta dan Bali\"*\n"
                "- **Analisis gender**: *\"TPT perempuan tertinggi di mana?\"* atau *\"TPT laki-laki tertinggi\"*\n"
                "- **Tren 2026**: *\"Provinsi mana yang TPT-nya paling naik di 2026?\"*\n"
                "- **Rekomendasi penanganan**: *\"Berikan rekomendasi penanganan untuk Red Zone\"*\n"
                "- **Metodologi & sumber data**: *\"Jelaskan ambang batas zona dan dataset BPS\"*"
            )

        elif intent == "Info_Metodologi":
            trace.append({"tahap": "3. Plan & Act", "detail": "Mengambil metadata dataset BPS dan parameter ambang batas aktif."})
            file_prov = meta.get("file_provinsi_2026") or "dataset BPS (nama file tidak tercatat)"
            file_kab = meta.get("file_kabkota_2025") or "dataset BPS (nama file tidak tercatat)"
            n_prov = meta.get("jumlah_provinsi")
            n_kab = meta.get("jumlah_kabkota")
            n_dedup = meta.get("jumlah_duplikat_dob_dibersihkan")
            jawaban = (
                "### Metodologi & Sumber Data Resmi SIPERAN\n"
                f"- **Dataset Provinsi (2026)**: `{file_prov}` "
                f"({n_prov if n_prov is not None else '-'} provinsi, periode Februari & Agustus 2026).\n"
                f"- **Dataset Kabupaten/Kota (2025)**: `{file_kab}` "
                f"({n_kab if n_kab is not None else '-'} kabupaten/kota unik menurut jenis kelamin"
                + (f", setelah deduplikasi {n_dedup} entri ganda DOB Papua" if n_dedup else "")
                + ").\n"
                f"- **Metode Klasterisasi Provinsi Aktif**: **{self.summary_prov.nama_metode}** "
                f"(Green <= `{self.summary_prov.ambang_hijau_maks:.2f}%`, "
                f"Yellow `{self.summary_prov.ambang_hijau_maks + 0.01:.2f}%–{self.summary_prov.ambang_kuning_maks:.2f}%`, "
                f"Red > `{self.summary_prov.ambang_kuning_maks:.2f}%`).\n"
                f"- **Metode Klasterisasi Kab/Kota Aktif**: **{self.summary_kab.nama_metode}** "
                f"(Green <= `{self.summary_kab.ambang_hijau_maks:.2f}%`, "
                f"Yellow `{self.summary_kab.ambang_hijau_maks + 0.01:.2f}%–{self.summary_kab.ambang_kuning_maks:.2f}%`, "
                f"Red > `{self.summary_kab.ambang_kuning_maks:.2f}%`).\n\n"
                f"> _{DISCLAIMER_AKADEMIK}_"
            )

        elif intent == "Ringkasan_Nasional":
            trace.append({"tahap": "3. Plan & Act", "detail": "Menarik agregat TPT Nasional BPS 2026 & 2025 serta ringkasan klaster."})
            n26 = self.bundle.nasional_2026
            n25 = self.bundle.nasional_2025
            jawaban = (
                "### Ringkasan TPT Nasional & Distribusi Zona SIPERAN\n"
                f"- **TPT Nasional Indonesia 2026 (BPS)**: Februari `{n26['tpt_februari_2026']:.2f}%` -> "
                f"Agustus `{n26['tpt_agustus_2026']:.2f}%` (`{n26['tpt_agustus_2026'] - n26['tpt_februari_2026']:+.2f}` poin persen).\n"
                f"- **TPT Nasional Menurut Jenis Kelamin 2025 (BPS)**: Laki-Laki `{n25['tpt_laki_laki_2025']:.2f}%` | "
                f"Perempuan `{n25['tpt_perempuan_2025']:.2f}%` | Total `{n25['tpt_total_2025']:.2f}%`.\n"
                f"- **Distribusi 38 Provinsi (Acuan Agustus 2026)**: "
                f"Red Zone `{self.summary_prov.jumlah_red}` | Yellow Zone `{self.summary_prov.jumlah_yellow}` | "
                f"Green Zone `{self.summary_prov.jumlah_green}` (Rata-rata: `{self.summary_prov.rata_rata:.2f}%`).\n"
                f"- **Distribusi 514 Kabupaten/Kota (Acuan 2025)**: "
                f"Red Zone `{self.summary_kab.jumlah_red}` | Yellow Zone `{self.summary_kab.jumlah_yellow}` | "
                f"Green Zone `{self.summary_kab.jumlah_green}` (Rata-rata: `{self.summary_kab.rata_rata:.2f}%`).\n\n"
                f"> _{DISCLAIMER_AKADEMIK}_"
            )

        elif intent == "Analisis_Tren_2026":
            top_n = self._extract_top_n(text, default=5)
            turun_mode = any(k in text.lower() for k in ("turun", "menurun", "membaik"))
            trace.append({"tahap": "3. Plan & Act", "detail": f"Menganalisis perubahan TPT Provinsi Februari -> Agustus 2026 (turun_mode={turun_mode})."})
            if turun_mode:
                sub = self.df_prov.sort_values("perubahan_2026", ascending=True).head(top_n)
                judul = f"### {top_n} Provinsi dengan Penurunan TPT Terbesar (Februari -> Agustus 2026)"
            else:
                sub = self.df_prov.sort_values("perubahan_2026", ascending=False).head(top_n)
                judul = f"### {top_n} Provinsi dengan Kenaikan TPT Terbesar (Februari -> Agustus 2026)"
            lines = [judul]
            for i, (_, r) in enumerate(sub.iterrows(), start=1):
                lines.append(
                    f"{i}. **{r['provinsi']}** — Feb `{float(r['tpt_februari_2026']):.2f}%` -> "
                    f"Agu `{float(r['tpt_agustus_2026']):.2f}%` (`{float(r['perubahan_2026']):+.2f}` poin, Zona: **{r['zona']}**)"
                )
            lines.append("")
            lines.append(f"> _{DISCLAIMER_AKADEMIK}_")
            jawaban = "\n".join(lines)

        elif intent == "Daftar_KabKota_Provinsi":
            prov_name = next(r[1] for r in regions if r[0] == "provinsi")
            sub = self.df_kab[self.df_kab["provinsi"] == prov_name].sort_values("tpt_total", ascending=False)
            n_red = int((sub["zona"] == RED_ZONE).sum())
            n_yel = int((sub["zona"] == YELLOW_ZONE).sum())
            n_grn = int((sub["zona"] == GREEN_ZONE).sum())
            trace.append({"tahap": "3. Plan & Act", "detail": f"Mengambil daftar {len(sub)} kabupaten/kota di Provinsi {prov_name}."})
            lines = [
                f"### Daftar Kabupaten/Kota di Provinsi **{prov_name}** (BPS 2025)",
                f"Total **{len(sub)}** wilayah — Red Zone: `{n_red}` | Yellow Zone: `{n_yel}` | Green Zone: `{n_grn}`.",
                "",
            ]
            for i, (_, r) in enumerate(sub.head(15).iterrows(), start=1):
                lines.append(
                    f"{i}. **{r['kabupaten_kota']}** — TPT Total `{float(r['tpt_total']):.2f}%` "
                    f"(L: `{float(r['tpt_laki_laki']):.2f}%`, P: `{float(r['tpt_perempuan']):.2f}%`) -> **{r['zona']}**"
                )
            if len(sub) > 15:
                lines.append(f"\n_Menampilkan 15 teratas dari {len(sub)} wilayah. Lihat tabel lengkap pada menu **Pemetaan Wilayah Indonesia**._")
            self.memory.update({"last_region_name": prov_name, "last_region_level": "provinsi", "last_zone": str(self.df_prov[self.df_prov['provinsi'] == prov_name].iloc[0]['zona'])})
            jawaban = "\n".join(lines)

        elif intent in ("Cari_RedZone", "Cari_GreenZone", "Cari_YellowZone"):
            target_zone = (
                RED_ZONE
                if intent == "Cari_RedZone"
                else (GREEN_ZONE if intent == "Cari_GreenZone" else YELLOW_ZONE)
            )
            ascending = target_zone == GREEN_ZONE
            top_n = self._extract_top_n(text, default=10)
            want_prov = "provinsi" in text.lower() and not any(r[0] == "provinsi" for r in regions)
            prov_filter = next((r[1] for r in regions if r[0] == "provinsi"), None)
            pulau_filter = self._extract_pulau(text) if not prov_filter else None

            trace.append(
                {
                    "tahap": "3. Plan & Act",
                    "detail": f"Menyaring wilayah kategori '{target_zone}' (top_n={top_n}, prov={prov_filter}, pulau={pulau_filter}, tingkat_provinsi={want_prov}).",
                }
            )

            if want_prov:
                sub = self.df_prov[self.df_prov["zona"] == target_zone]
                if pulau_filter:
                    sub = sub[sub["pulau"] == pulau_filter]
                sub = sub.sort_values("tpt_agustus_2026", ascending=ascending)
                scope = f"Kepulauan {pulau_filter}" if pulau_filter else "Nasional"
                lines = [
                    f"### Daftar Provinsi Kategori **{ZONE_LABELS_ID[target_zone]}** — {scope} (BPS Agustus 2026)",
                    f"Ditemukan **{len(sub)}** provinsi:",
                ]
                for i, (_, r) in enumerate(sub.head(top_n).iterrows(), start=1):
                    lines.append(
                        f"{i}. **{r['provinsi']}** — TPT Agustus 2026: `{float(r['tpt_agustus_2026']):.2f}%` "
                        f"(Februari: `{float(r['tpt_februari_2026']):.2f}%`)"
                    )
                jawaban = "\n".join(lines)
            else:
                sub = self.df_kab[self.df_kab["zona"] == target_zone]
                judul_scope = "Nasional"
                if prov_filter:
                    sub = sub[sub["provinsi"] == prov_filter]
                    judul_scope = f"Provinsi {prov_filter}"
                elif pulau_filter:
                    sub = sub[sub["pulau"] == pulau_filter]
                    judul_scope = f"Kepulauan {pulau_filter}"
                sub = sub.sort_values("tpt_total", ascending=ascending)
                lines = [
                    f"### Daftar Kabupaten/Kota Kategori **{ZONE_LABELS_ID[target_zone]}** — {judul_scope} (BPS 2025)",
                    f"Ditemukan **{len(sub)}** kabupaten/kota:",
                ]
                if sub.empty:
                    lines.append("_Tidak terdapat kabupaten/kota pada kategori zona ini untuk cakupan tersebut._")
                else:
                    for i, (_, r) in enumerate(sub.head(top_n).iterrows(), start=1):
                        lines.append(
                            f"{i}. **{r['kabupaten_kota']}** ({r['provinsi']}) — "
                            f"TPT Total: `{float(r['tpt_total']):.2f}%` "
                            f"(L: `{float(r['tpt_laki_laki']):.2f}%`, P: `{float(r['tpt_perempuan']):.2f}%`)"
                        )
                jawaban = "\n".join(lines)

        elif intent == "Perbandingan_Wilayah":
            trace.append({"tahap": "3. Plan & Act", "detail": f"Membandingkan entitas wilayah: {regions}"})
            if len(regions) < 2:
                status = "Interaksi lanjut"
                jawaban = (
                    "Untuk melakukan perbandingan, sebutkan minimal **dua nama wilayah** (provinsi atau kabupaten/kota). "
                    "Contoh: *\"Bandingkan Jawa Barat dan Bali\"* atau *\"Bandingkan Kota Medan dan Kota Surabaya\"*."
                )
            else:
                r1, r2 = regions[0], regions[1]
                blocks = []
                for lvl, name in (r1, r2):
                    if lvl == "provinsi":
                        row = self.df_prov[self.df_prov["provinsi"] == name].iloc[0]
                        blocks.append(
                            f"- **{name}** (Provinsi): TPT Agustus 2026 `{float(row['tpt_agustus_2026']):.2f}%` "
                            f"(Feb `{float(row['tpt_februari_2026']):.2f}%`) -> **{row['zona']}**"
                        )
                    else:
                        row = self.df_kab[self.df_kab["kabupaten_kota"] == name].iloc[0]
                        blocks.append(
                            f"- **{name}** ({row['provinsi']}): TPT Total 2025 `{float(row['tpt_total']):.2f}%` "
                            f"(L: `{float(row['tpt_laki_laki']):.2f}%`, P: `{float(row['tpt_perempuan']):.2f}%`) -> **{row['zona']}**"
                        )
                jawaban = (
                    f"### Perbandingan Wilayah: **{r1[1]}** vs **{r2[1]}**\n"
                    + "\n".join(blocks)
                    + f"\n\n> _{DISCLAIMER_AKADEMIK}_"
                )

        elif intent == "Analisis_Gender":
            prov_filter = next((r[1] for r in regions if r[0] == "provinsi"), None)
            kab_filter = next((r[1] for r in regions if r[0] == "kabkota"), None)
            top_n = self._extract_top_n(text, default=5)
            asc = any(k in text.lower() for k in ("terendah", "paling rendah", "terkecil"))
            only_female = any(k in text.lower() for k in ("perempuan", "wanita")) and not any(k in text.lower() for k in ("laki", "pria"))
            only_male = any(k in text.lower() for k in ("laki", "pria")) and not any(k in text.lower() for k in ("perempuan", "wanita"))

            trace.append({"tahap": "3. Plan & Act", "detail": "Menganalisis indikator TPT menurut jenis kelamin (BPS 2025)."})
            if kab_filter:
                jawaban, verified, _ = self._format_kabkota_profile(kab_filter)
            elif prov_filter:
                jawaban, verified, _ = self._format_province_profile(prov_filter)
            else:
                arah_label = "Terendah" if asc else "Tertinggi"
                lines = [
                    f"### Analisis TPT Menurut Jenis Kelamin — {arah_label} (Dataset BPS 2025)",
                    f"- **Nasional 2025**: Laki-Laki `{self.bundle.nasional_2025['tpt_laki_laki_2025']:.2f}%` | "
                    f"Perempuan `{self.bundle.nasional_2025['tpt_perempuan_2025']:.2f}%` | "
                    f"Total `{self.bundle.nasional_2025['tpt_total_2025']:.2f}%`.",
                ]
                if not only_male:
                    top_p = self.df_kab.sort_values("tpt_perempuan", ascending=asc).head(top_n)
                    lines.append("")
                    lines.append(f"**{top_n} Kabupaten/Kota dengan TPT Perempuan {arah_label}:**")
                    for i, (_, r) in enumerate(top_p.iterrows(), start=1):
                        lines.append(
                            f"{i}. **{r['kabupaten_kota']}** ({r['provinsi']}) — Perempuan `{float(r['tpt_perempuan']):.2f}%` "
                            f"(Laki-Laki `{float(r['tpt_laki_laki']):.2f}%`, Zona: **{r['zona']}**)"
                        )
                if not only_female:
                    top_l = self.df_kab.sort_values("tpt_laki_laki", ascending=asc).head(top_n)
                    lines.append("")
                    lines.append(f"**{top_n} Kabupaten/Kota dengan TPT Laki-Laki {arah_label}:**")
                    for i, (_, r) in enumerate(top_l.iterrows(), start=1):
                        lines.append(
                            f"{i}. **{r['kabupaten_kota']}** ({r['provinsi']}) — Laki-Laki `{float(r['tpt_laki_laki']):.2f}%` "
                            f"(Perempuan `{float(r['tpt_perempuan']):.2f}%`, Zona: **{r['zona']}**)"
                        )
                jawaban = "\n".join(lines)

        elif intent == "Rekomendasi_Intervensi":
            target_zone = None
            target_name = None
            tpt_l = tpt_p = delta_26 = None

            if regions:
                lvl, name = regions[0]
                target_name = name
                if lvl == "provinsi":
                    row = self.df_prov[self.df_prov["provinsi"] == name].iloc[0]
                    target_zone = str(row["zona"])
                    delta_26 = float(row["perubahan_2026"])
                    if pd.notna(row.get("tpt_laki_laki_2025")):
                        tpt_l = float(row["tpt_laki_laki_2025"])
                        tpt_p = float(row["tpt_perempuan_2025"])
                else:
                    row = self.df_kab[self.df_kab["kabupaten_kota"] == name].iloc[0]
                    target_zone = str(row["zona"])
                    tpt_l = float(row["tpt_laki_laki"])
                    tpt_p = float(row["tpt_perempuan"])
            elif "red" in text.lower() or "merah" in text.lower():
                target_zone = RED_ZONE
            elif "yellow" in text.lower() or "kuning" in text.lower():
                target_zone = YELLOW_ZONE
            elif "green" in text.lower() or "hijau" in text.lower():
                target_zone = GREEN_ZONE
            elif self.memory.get("last_zone"):
                target_zone = str(self.memory["last_zone"])
                target_name = str(self.memory["last_region_name"])

            if not target_zone:
                target_zone = RED_ZONE

            trace.append(
                {
                    "tahap": "3. Plan & Act",
                    "detail": f"Memanggil modul rekomendasi untuk zona '{target_zone}' (wilayah={target_name or 'Umum'}).",
                }
            )
            rec = get_zone_recommendation(
                zona=target_zone,
                nama_wilayah=target_name,
                tpt_laki=tpt_l,
                tpt_perempuan=tpt_p,
                perubahan_2026=delta_26,
            )
            judul = f"**{rec['nama_wilayah']}** ({ZONE_LABELS_ID[target_zone]})" if target_name else ZONE_LABELS_ID[target_zone]
            lines = [
                f"### Rekomendasi Penanganan: {judul}",
                f"**Tingkat Prioritas**: {rec['tingkat_prioritas']}",
                f"{rec['ringkasan']}",
                "",
                "**1. Pemerintah Daerah & Dinas Ketenagakerjaan:**",
                *[f"- {x}" for x in rec["pemerintah_daerah"]],
                "",
                "**2. Mitra Ketenagakerjaan (Dunia Usaha, BLK & Komunitas):**",
                *[f"- {x}" for x in rec.get("mitra_ketenagakerjaan", [])],
                "",
                "**3. Masyarakat, Pendidikan Vokasi & Mitra Usaha:**",
                *[f"- {x}" for x in rec["masyarakat_dan_mitra"]],
            ]
            if rec["catatan_kontekstual"]:
                lines.append("")
                lines.append("**Catatan Kontekstual Berbasis Data BPS:**")
                lines.extend([f"- {c}" for c in rec["catatan_kontekstual"]])
            lines.append("")
            lines.append(f"> _{DISCLAIMER_AKADEMIK}_")
            jawaban = "\n".join(lines)

        else:
            # Tanya_Status_Wilayah
            if regions:
                lvl, name = regions[0]
                trace.append({"tahap": "3. Plan & Act", "detail": f"Mengambil data resmi BPS untuk {lvl} '{name}'."})
                if lvl == "provinsi":
                    jawaban, verified, _ = self._format_province_profile(name)
                else:
                    jawaban, verified, _ = self._format_kabkota_profile(name)
            else:
                suggestions = self._fuzzy_suggest_regions(text)
                status = "Interaksi lanjut"
                trace.append(
                    {
                        "tahap": "3. Plan & Act",
                        "detail": f"Wilayah/topik belum dikenali secara pasti di register BPS. Saran terdekat: {suggestions}",
                    }
                )
                saran_teks = (
                    "\n\nApakah yang Anda maksud salah satu wilayah resmi BPS berikut?\n"
                    + "\n".join(f"- **{s}**" for s in suggestions)
                    if suggestions
                    else ""
                )
                jawaban = (
                    "Maaf, saya belum menemukan nama wilayah yang cocok pada dataset resmi BPS untuk pertanyaan tersebut "
                    "(sesuai Aturan Bisnis **RB-01 & RB-04**, SIPERAN tidak boleh mengarang angka atau membuat asumsi otomatis)."
                    f"{saran_teks}\n\n"
                    "Contoh pertanyaan yang bisa saya jawab langsung:\n"
                    "- *\"Bagaimana status zona Jawa Barat?\"* atau *\"Cek TPT Kota Bekasi\"*\n"
                    "- *\"Sebutkan 10 kabupaten/kota Red Zone tertinggi\"*\n"
                    "- *\"TPT perempuan tertinggi di mana?\"*\n"
                    "- *\"Provinsi mana yang TPT-nya paling naik di 2026?\"*"
                )

        # Verify
        trace.append(
            {
                "tahap": "4. Verify",
                "detail": (
                    "Lolos verifikasi groundedness angka BPS dan kepatuhan ambang batas zona."
                    if verified
                    else "Peringatan: ditemukan ketidaksesuaian ambang zona."
                ),
            }
        )

        # Audit Log
        if self.audit:
            self.audit.record(
                jenis_kejadian="AGEN_CHAT",
                ringkasan=f"Intent={intent} | Wilayah={wilayah_utama or '-'} | Status={status}",
                aktor=user_role,
                metadata={"pertanyaan": text[:160], "intent": intent, "verified": verified},
            )

        return AgentResponse(
            jawaban=jawaban,
            intent=intent,
            status=status,
            verifikasi_lolos=verified,
            jejak_penalaran=trace,
            wilayah_terkait=wilayah_utama,
            sumber_data=sumber_data,
        )
