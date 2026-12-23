# Murup — IP Content Intelligence & Social Insights Analyzer

Aplikasi web dashboard lokal (tanpa perlu instalasi library eksternal — cukup Python 3 bawaan) untuk menganalisis performa **2 akun IP perusahaan** dan menjawab pertanyaan strategis: **What Works & What Doesn't**.

## Fitur Utama (Fase 1 — YouTube Ready)
1. **Impor CSV YouTube Studio Analytics (Tanpa OAuth)**
   - Mendukung ekspor `Table data.csv` dalam bahasa Inggris maupun bahasa Indonesia.
   - Otomatis melewati baris `Total`, membaca durasi `HH:MM:SS`, serta mengekstrak **Views, Impressions, CTR, Video Retention (Avg % Viewed), Shares, Saves/Playlist Adds, Likes, Comments, dan Subscribers**.
2. **Executive Overview & Head-to-Head 2 IP**
   - Perbandingan langsung performa kedua IP perusahaan.
   - **Outlier Score** (`Views / Median IP`) untuk menemukan konten pemenang secara adil.
   - **Matriks 4 Kuadran (CTR vs Retensi)**:
     - **Scale Winner** (CTR tinggi + Retensi tinggi) → Replikasi & buat sekuel.
     - **Repackage Gem** (CTR rendah + Retensi tinggi) → Quick-win ganti thumbnail & judul!
     - **Fix Retention** (CTR tinggi + Retensi rendah) → Audit 30 detik pertama & payoff.
     - **Rethink / Stop** (CTR rendah + Retensi rendah) → Hentikan atau ubah sudut pandang.
   - Analisis otomatis **Pola Hook Judul** & **Sweet Spot Durasi/Format**.
3. **Analisis Sentimen & Suara Audiens (ID & EN)**
   - Bisa tarik komentar otomatis memakai **YouTube Data API Key** (tanpa OAuth) atau tempel komentar manual.
   - Mendeteksi sentimen Positif/Netral/Negatif, **permintaan sekuel/ide konten dari fans**, serta **keluhan teknis/pacing**.
4. **Radar Kanal Serupa (Kompetitor Benchmark)**
   - Memindai video terbaru kanal serupa via YouTube Data API Key untuk menemukan **video outlier kompetitor (2x–6x median)** beserta pola hook mereka.
5. **Export CSV Analisis & Executive Brief (.md / PDF)**
   - 1-klik ekspor file CSV yang sudah diperkaya kolom `outlier_score`, `diagnostic_quadrant`, `share_per_1k`, dan `recommended_action`.
   - 1-klik buat **Executive Brief** (lokal gratis atau dengan Gemini/OpenAI API) yang siap dipresentasikan ke atasan.
6. **Siap Integrasi Instagram Graph API (Fase 2)**
   - Begitu akses Meta for Developers disetujui, metrik Reels & Feed Instagram (`Views`, `Reach`, `Saves`, `Shares`, `Avg Watch Time`, `Business Discovery`) langsung tersambung ke dashboard yang sama.

---

## Cara Menjalankan
```bash
cd /Users/farisdzaki/Documents/Murup
python3 app.py
```
Lalu buka browser ke: **http://127.0.0.1:8765**

## Cara Ekspor CSV dari YouTube Studio
1. Buka **YouTube Studio** → **Analytics** → klik **Advanced Mode (Mode Lanjutan)** di kanan atas.
2. Pilih rentang waktu (mis. 90 hari / 365 hari).
3. Di tab **Content**, klik **`+`** untuk menambahkan kolom **Shares**, **Average percentage viewed (%)**, **Impressions**, **Impressions CTR (%)**, dan **Videos added to playlists** (opsional).
4. Klik ikon **Export current view (↓)** → pilih **Comma-separated values (.csv)**.
5. Ekstrak file `.zip` dan unggah **`Table data.csv`** ke aplikasi Murup (lakukan satu per satu untuk IP 1 dan IP 2).
