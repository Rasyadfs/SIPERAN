"""Modul rekomendasi kebijakan ketenagakerjaan berbasis kategori zona kerentanan pengangguran."""

from __future__ import annotations

from src.clustering import GREEN_ZONE, RED_ZONE, YELLOW_ZONE

DISCLAIMER_AKADEMIK = (
    "Zona Kerentanan Pengangguran adalah indeks kerentanan sosial-ekonomi berbasis "
    "statistik resmi BPS, bukan penilaian negatif terhadap suatu wilayah; disajikan "
    "sebagai alat bantu pengambilan keputusan (decision support system)."
)

RECOMMENDATION_CATALOG: dict[str, dict[str, object]] = {
    RED_ZONE: {
        "tingkat_prioritas": "Prioritas Tinggi (Intervensi Terpadu)",
        "ringkasan": (
            "Wilayah memiliki tingkat pengangguran terbuka relatif tinggi sehingga memerlukan "
            "percepatan intervensi ketenagakerjaan, penguatan jaring pengaman sosial, dan "
            "program pemberdayaan angkatan kerja lokal."
        ),
        "pemerintah_daerah": [
            "Memprioritaskan program padat karya daerah dan insentif penyerapan tenaga kerja lokal.",
            "Memperluas pelatihan vokasi siap kerja di Balai Latihan Kerja (BLK) yang sesuai kebutuhan industri daerah.",
            "Menyelenggarakan bursa kerja (job fair) berkala serta mempermudah akses permodalan mikro dan UMKM.",
            "Memperkuat pemantauan jaring pengaman sosial bagi rumah tangga rentan.",
        ],
        "mitra_ketenagakerjaan": [
            "Mendorong kolaborasi kampus, SMK, dan dunia usaha (link-and-match) untuk mempercepat transisi lulusan ke dunia kerja.",
            "Mengaktifkan kegiatan pemberdayaan pemuda, kewirausahaan digital, dan komunitas ekonomi kreatif lokal.",
            "Melibatkan dinas tenaga kerja, perusahaan penempatan kerja, dan serikat pekerja dalam penyaluran lowongan.",
        ],
        "masyarakat_dan_mitra": [
            "Mendorong kolaborasi kampus, SMK, dan dunia usaha (link-and-match) untuk mempercepat transisi lulusan ke dunia kerja.",
            "Mengaktifkan kegiatan pemberdayaan pemuda, kewirausahaan digital, dan komunitas ekonomi kreatif lokal.",
        ],
    },
    YELLOW_ZONE: {
        "tingkat_prioritas": "Prioritas Menengah (Pemantauan & Penguatan)",
        "ringkasan": (
            "Wilayah berada pada kategori waspada dengan kerentanan pengangguran menengah. "
            "Fokus utama adalah menjaga stabilitas penyerapan kerja dan mencegah kenaikan TPT ke kategori Red Zone."
        ),
        "pemerintah_daerah": [
            "Melakukan pemantauan tren TPT secara berkala antar-semester agar kenaikan dini segera tertangani.",
            "Memperkuat pendampingan UMKM, sertifikasi kompetensi tenaga kerja, dan akses pasar lokal.",
            "Menyelaraskan kurikulum pendidikan vokasi dan pelatihan keterampilan dengan sektor unggulan daerah.",
        ],
        "mitra_ketenagakerjaan": [
            "Menjaga komunikasi berkala dengan dunia usaha dan serikat pekerja setempat.",
            "Mendukung kegiatan pembinaan generasi muda dan pencegahan pengangguran struktural berbasis komunitas.",
        ],
        "masyarakat_dan_mitra": [
            "Mengembangkan jejaring informasi lowongan kerja daerah dan pelatihan keterampilan mandiri.",
            "Memperkuat peran koperasi, karang taruna, dan inkubator bisnis lokal.",
        ],
    },
    GREEN_ZONE: {
        "tingkat_prioritas": "Pemeliharaan Stabilitas & Peningkatan Kualitas",
        "ringkasan": (
            "Wilayah menunjukkan tingkat pengangguran terbuka relatif rendah dan kondisi "
            "ketenagakerjaan yang lebih stabil. Fokus diarahkan pada peningkatan kualitas "
            "pekerjaan formal dan replikasi praktik baik."
        ),
        "pemerintah_daerah": [
            "Mempertahankan iklim usaha yang kondusif serta mendorong transformasi pekerjaan informal menjadi formal.",
            "Mendokumentasikan praktik baik (best practices) pengelolaan ketenagakerjaan sebagai rujukan wilayah lain.",
            "Meningkatkan produktivitas dan nilai tambah sektor ekonomi unggulan daerah.",
        ],
        "mitra_ketenagakerjaan": [
            "Mempertahankan pola pembinaan ketenagakerjaan berbasis partisipasi masyarakat yang sudah berjalan efektif.",
            "Menjaga sinergi lintas instansi untuk mengantisipasi perubahan dinamika ekonomi musiman.",
        ],
        "masyarakat_dan_mitra": [
            "Mendorong peningkatan keterampilan lanjutan (upskilling/reskilling) agar tenaga kerja siap menghadapi perubahan teknologi.",
            "Memperkuat ketahanan sosial dan literasi keuangan rumah tangga.",
        ],
    },
}


def get_zone_recommendation(
    zona: str,
    nama_wilayah: str | None = None,
    tpt_laki: float | None = None,
    tpt_perempuan: float | None = None,
    perubahan_2026: float | None = None,
) -> dict[str, object]:
    """Menyusun rekomendasi kebijakan ketenagakerjaan kontekstual sesuai zona dan indikator BPS."""
    base = RECOMMENDATION_CATALOG.get(zona, RECOMMENDATION_CATALOG[YELLOW_ZONE])
    catatan_kontekstual: list[str] = []

    if tpt_laki is not None and tpt_perempuan is not None:
        selisih = round(tpt_perempuan - tpt_laki, 2)
        if selisih >= 1.5:
            catatan_kontekstual.append(
                f"TPT Perempuan ({tpt_perempuan:.2f}%) tercatat lebih tinggi {selisih:.2f} poin persen "
                f"dibanding TPT Laki-Laki ({tpt_laki:.2f}%) pada data 2025. Disarankan menambah program "
                "pelatihan kerja ramah perempuan, akses kerja fleksibel, dan penguatan wirausaha perempuan."
            )
        elif selisih <= -1.5:
            catatan_kontekstual.append(
                f"TPT Laki-Laki ({tpt_laki:.2f}%) tercatat lebih tinggi {abs(selisih):.2f} poin persen "
                f"dibanding TPT Perempuan ({tpt_perempuan:.2f}%) pada data 2025. Disarankan memperluas "
                "pelatihan keterampilan teknis/vokasi dan penyerapan sektor konstruksi, manufaktur, atau jasa."
            )

    if perubahan_2026 is not None:
        if perubahan_2026 > 0.2:
            catatan_kontekstual.append(
                f"Pada tahun 2026 terjadi kenaikan TPT sebesar +{perubahan_2026:.2f} poin persen dari Februari ke Agustus. "
                "Diperlukan evaluasi cepat sektor yang mengalami penurunan penyerapan tenaga kerja."
            )
        elif perubahan_2026 < -0.2:
            catatan_kontekstual.append(
                f"Pada tahun 2026 terjadi penurunan TPT sebesar {perubahan_2026:.2f} poin persen dari Februari ke Agustus. "
                "Momentum pemulihan ketenagakerjaan ini perlu dijaga keberlanjutannya."
            )

    return {
        "nama_wilayah": nama_wilayah or "Umum",
        "zona": zona,
        "tingkat_prioritas": base["tingkat_prioritas"],
        "ringkasan": base["ringkasan"],
        "pemerintah_daerah": list(base["pemerintah_daerah"]),
        "mitra_ketenagakerjaan": list(base.get("mitra_ketenagakerjaan", base.get("aparat_keamanan", []))),
        "masyarakat_dan_mitra": list(base["masyarakat_dan_mitra"]),
        "catatan_kontekstual": catatan_kontekstual,
        "catatan_akademik": DISCLAIMER_AKADEMIK,
    }
