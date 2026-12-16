# SIPERAN — Sistem Pemetaan Pengangguran

Aplikasi Streamlit untuk memetakan, menganalisis, dan mengelompokkan
**Tingkat Pengangguran Terbuka (TPT)** seluruh Indonesia berdasarkan data resmi
BPS, dengan dukungan indikator tambahan (TPAK, pendidikan, kemiskinan, lapangan
pekerjaan) hasil impor manual.

## Menjalankan Aplikasi

```bash
# Windows: klik dua kali jalankan_siperan.bat
# atau manual:
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```

Buka http://localhost:8501.

## Autentikasi & Hak Akses

Aplikasi dilindungi login (RBAC: `admin` & `user`). Akun tersimpan di database
SQLite `data/users.db` dengan password hashing PBKDF2-HMAC-SHA256.

- **Admin default**: username `admin`, password `admin123` — segera ganti via
  menu *Ganti Password* atau env `SIPERAN_ADMIN_PASSWORD` saat pertama run.
- **Role `admin`**: akses penuh + menu **Admin** (dashboard statistik sistem,
  kelola akun user: tambah/ubah/reset password/nonaktifkan, pantau audit log).
- **Role `user`**: akses halaman analisis SIPERAN; tidak dapat membuka panel Admin
  (dicek di backend, bukan hanya UI).
- **Persistent login**: sesi disimpan sebagai token acak (hash SHA-256 di tabel
  `auth_sessions`, SQLite) + cookie `siperan_auth` (SameSite=Lax, 7 hari,
  sliding renewal). Refresh/browser dibuka ulang tetap login; logout, sesi
  kedaluwarsa, akun nonaktif, atau ganti password mencabut sesi.
- **Registrasi mandiri**: siapa pun dapat mendaftar via "Daftar Sekarang" di
  halaman login. Akun baru otomatis ber-role `user` — role admin hanya dapat
  diberikan administrator. Login menerima username atau email.
- Semua aktivitas login/logout/administrasi tercatat di audit log.

## Halaman

| Halaman | Fungsi |
|---|---|
| Peta Utama | Choropleth Zona Kerentanan Pengangguran (provinsi/kab-kota), filter zona/provinsi/pencarian, popup data TPT, gaya peta OSM/Carto dengan detail jalan saat zoom |
| Analisis | Dashboard statistik pengangguran, analisis gender, tren TPT, impor indikator BPS tambahan, korelasi TPT vs indikator, evaluasi K-Means (elbow & silhouette) |
| Profil Wilayah | Detail TPT & rekomendasi kebijakan ketenagakerjaan per wilayah |
| Agen SIPERAN | Asisten tanya-jawab berbasis data BPS (guardrail anti-halusinasi) |
| Laporan & Metodologi | Dashboard statistik, ekspor PDF/CSV, metadata sumber, audit log |

## Sumber Data

### Pengangguran (TPT) — BPS
- Tabel statistik BPS: Tingkat Pengangguran Terbuka menurut Jenis Kelamin dan
  Kabupaten/Kota (Agustus 2025 untuk kab/kota; Februari/Agustus 2026 untuk
  provinsi).
- API WebAPI BPS (`webapi.bps.go.id`) dipakai bila `BPS_API_KEY` tersedia
  (via `st.secrets` atau environment variable) dan `data/bps_api_config.json`
  terisi; selain itu fallback ke CSV di `data/raw/`.

### Indikator Tambahan — impor manual
TPAK, tingkat kemiskinan, populasi menurut pendidikan, lapangan pekerjaan
utama, penduduk bekerja/menganggur — diimpor manual dari publikasi resmi BPS
(Sakernas, Susenas) karena tidak semua dimensi tersedia stabil via API.

Prosedur: halaman **Analisis** → unduh template CSV → isi → unggah.
Format panjang: `provinsi`, `tahun`, `indikator`, `nilai` wajib; opsional
`kabupaten_kota`, `periode`, `kategori`, `satuan`, `sumber`.

Berkas disimpan di `data/indicators/` beserta `metadata.json` (sumber, periode,
waktu impor, statistik validasi). Nama wilayah dinormalisasi ke kanon BPS;
duplikat digabung; baris tanpa identitas wilayah lengkap dibuang.

### Batas Wilayah
GeoJSON BIG via repositori *GeoJson-Indonesia-38-Provinsi* (lisensi MIT,
lihat `data/geo/LICENSE`).

## Struktur

```
app.py                  Shell Streamlit (navigasi, klasterisasi, konteks)
src/
  bps_api.py            Integrasi WebAPI BPS + fallback CSV
  auth.py               Autentikasi, hashing password, RBAC, UserStore SQLite
  data_loader.py        Parsing & normalisasi CSV BPS
  indicators.py         Impor/validasi/penyimpanan indikator BPS tambahan
  analysis.py           Korelasi, regresi, tren
  clustering.py         K-Means multi-fitur (satu-satunya metode), evaluasi k
  geojson_map.py        Peta GeoJSON provinsi & kab/kota + pencocokan nama
  pages/                map_page, analysis_page, profile_page, agent_page, report_page
  exporter.py           Ekspor PDF/CSV
data/raw/               CSV mentah BPS
data/indicators/        Hasil impor indikator + metadata.json
tests/                  Unit & integration tests (pytest)
```

## Pengujian

```bash
.venv\Scripts\python.exe -m pytest tests -q
```

## Metodologi Singkat

- **Fitur klasterisasi**: TPT total + TPT gender + selisih gender (+ perubahan
  TPT untuk provinsi). `StandardScaler` → **K-Means k=3** → Green/Yellow/Red.
- **Evaluasi**: Elbow Method (inertia) dan Silhouette Score untuk berbagai k.
  K-Means Multi-Fitur adalah satu-satunya metode klasterisasi.
- **Istilah**: "Zona Kerentanan Pengangguran" — indeks kerentanan
  sosial-ekonomi, bukan penilaian negatif wilayah.

## Catatan Kejujuran Data

- Indikator tambahan (TPAK, pendidikan, kemiskinan, lapangan pekerjaan) kosong
  sampai diimpor — tidak ada nilai rekaan.
- `jumlah_penduduk` dan data multi-tahun TPT belum tersedia pada dataset
  bawaan; kolom ditampilkan kosong atau diberi label periode yang benar.
- Analisis korelasi bersifat observasional; tidak membuktikan sebab-akibat.
- Jangan commit API key (`BPS_API_KEY` via secrets/environment) maupun data
  impor pengguna yang bersifat internal.

## Deploy ke Streamlit Community Cloud

1. Push repo ini ke GitHub (folder `SIPERAN` adalah root repo).
2. Di [share.streamlit.io](https://share.streamlit.io), pilih repo & branch `main`;
   entry point otomatis `app.py`, dependensi dari `requirements.txt`.
3. Buka **Settings → Secrets** dan isi minimal:
   ```toml
   BPS_API_KEY = "<token BPS>"        # opsional — tanpa ini app fallback ke CSV data/raw
   GEMINI_API_KEY = "<key Gemini>"    # opsional — Agen SIPERAN mode AI
   ```
4. Password admin default `admin123` — sebaiknya override via environment
   variable `SIPERAN_ADMIN_PASSWORD` atau segera ganti setelah login.
5. Database (`users.db`, audit) bersifat ephemeral di Cloud — dibuat ulang
   otomatis saat deploy/restart; akun user perlu dibuat ulang.
