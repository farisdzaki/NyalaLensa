# Panduan Deploy Murup ke Streamlit Community Cloud (Gratis — 5 Menit)

Karena sudah di-deploy ke **Streamlit Community Cloud**, Anda dan atasan cukup membuka 1 link HTTPS di browser (tanpa perlu menyalakan Terminal atau `./start.sh`, dan bebas dari kendala SSL macOS!).

---

## Langkah 1: Push Folder Proyek ke GitHub
> **Keamanan Data:** File `.gitignore` sudah otomatis mengecualikan data internal perusahaan (`data/uploads/`, `data/workspace_state.json`, `data/RETENTION DATA/`, dan `.streamlit/secrets.toml`) agar tidak ikut ter-upload ke GitHub. Meski begitu, sangat disarankan membuat repository bertipe **Private** (Streamlit Community Cloud mendukung repo Private gratis!).

1. Buat repository baru di [github.com/new](https://github.com/new) (misal nama: `murup-ip-analyzer`, pilih **Private**).
2. Di Terminal Mac Anda, jalankan:
   ```bash
   cd /Users/farisdzaki/Documents/Murup
   git init
   git add .
   git status   # Pastikan TIDAK ada file data/uploads, workspace_state.json, atau RETENTION DATA!
   git commit -m "Initial Murup Streamlit IP Insights Analyzer"
   git branch -M main
   git remote add origin https://github.com/<USERNAME_GITHUB_ANDA>/murup-ip-analyzer.git
   git push -u origin main
   ```

---

## Langkah 2: Deploy di Streamlit Community Cloud
1. Buka [share.streamlit.io](https://share.streamlit.io/) → login dengan akun GitHub Anda.
2. Klik **Create app** → **Yup, I have an app**.
3. Isi konfigurasi berikut:
   * **Repository:** `<USERNAME_GITHUB_ANDA>/murup-ip-analyzer`
   * **Branch:** `main`
   * **Main file path:** `streamlit_app.py`
4. *(Penting)* Klik **Advanced settings...** → pilih **Python version: `3.11`** (atau **`3.12`**) agar instalasi `streamlit`, `pandas`, dan `plotly` berjalan cepat & stabil.
5. *(Opsional tapi sangat disarankan untuk keamanan & kenyamanan atasan)* Di kolom **Secrets**, Anda bisa menaruh password tim dan API key agar atasan tidak perlu mengetik API key manual:
   ```toml
   APP_PASSWORD = "password-tim-anda"
   YOUTUBE_API_KEY = "AIzaSy..."
   GEMINI_API_KEY = "AIzaSy..."
   ```
6. Klik **Deploy!** — tunggu ~1–2 menit, dan link aplikasi Anda (mis. `https://murup-ip-analyzer.streamlit.app`) langsung aktif!

---

## Langkah 3: Cara Pakai di Streamlit Cloud
* **Upload CSV YouTube / Instagram / TikTok:** Klik **➕ Upload CSV** di sidebar kiri → pilih nama IP (`HuDocs` / `Nyala Lensa`) → pilih Platform → unggah file CSV. Bisa upload beberapa IP & platform sekaligus.
* **Upload Folder Retensi (`RETENTION DATA`):** Di Mac, klik kanan folder `RETENTION DATA` → pilih **Compress "RETENTION DATA"** hingga menjadi `RETENTION DATA.zip` → buka tab **📈 Video Retention Lab** → unggah file `.zip` tersebut.
* **Export:** Setiap tab sudah memiliki tombol download CSV & Markdown Executive Brief siap presentasi.
