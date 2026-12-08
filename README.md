# UV Yarn QC — Sistem Quality Control Gulungan Benang Sinar UV

Sistem Computer Vision untuk mendeteksi gulungan benang (*yarn cone*) di bawah sinar UV dalam bentuk **bounding box** dan mengklasifikasikan status QC-nya:
- **PASS QC (`SERAGAM`):** pendaran warna benang di bawah sinar UV merata.
- **FAIL QC (`GRADASI`):** terdapat perbedaan/gradasi warna antar area pada satu gulungan benang.

---

## Fitur Utama

1. **Model Deteksi & Analisis Gradasi ([model.py](model.py)):**
   - **Lokalisasi Bounding Box:** memakai model **YOLO11n** terlatih (`weights/best.onnx`) melalui ONNX Runtime CPU; Ultralytics tidak diperlukan saat aplikasi berjalan. Jika bobot ONNX belum tersedia, sistem memakai fallback detektor UV berbasis OpenCV.
   - **Analisis Gradasi Warna:** mengukur pergeseran kromatisitas CIE L\*a\*b\* (`sector_delta_ab`, `radial_delta_ab`) dan rasio kanal `(G - R) / B` antar sektor pada permukaan benang (mengabaikan lubang inti gelap dan stiker pantulan).
2. **Backend REST API + PostgreSQL ([backend/](backend/)):**
   - Dibangun dengan **FastAPI + SQLAlchemy + PostgreSQL**.
   - **RBAC (Role-Based Access Control):**
     - `superadmin`: akses penuh ke **Monitoring & Riwayat Harian**, **Stasiun 2 Kamera**, **Inspeksi Upload**, dan **Kelola Akun**.
     - `operator`: hanya dapat mengakses fitur scan (**Stasiun 2 Kamera** dan **Inspeksi Upload**).
   - **Alur Scan → Save:** hasil scan (`Ambil Gambar` / `Scan`) hanya tampil sebagai pratinjau dan baru masuk ke database PostgreSQL setelah tombol **`Save ke Riwayat`** ditekan.
   - Penomoran `Kode Rak` otomatis berlanjut (`RAK-01`, `RAK-02`, dst. via `/api/next-rack`).
3. **Frontend Web Industrial UV-Room ([frontend/](frontend/)):**
   - Dibangun dengan **React + Vite + Tailwind CSS** bertema gelap anti-silau khusus ruangan UV.
   - Dilengkapi peta posisi rak 37 slot (`7-8-7-8-7` per sisi: **Hijau** = PASS, **Merah** = FAIL, **X** = Kosong).

---

## Struktur Direktori

```text
d:\benang\
├── backend/
│   ├── auth.py          # Hashing password & token HMAC-SHA256
│   ├── db.py            # Model SQLAlchemy (users, inspections) & init PostgreSQL
│   └── main.py          # FastAPI endpoints
├── frontend/            # Aplikasi React + Vite + Tailwind CSS
├── dataset/             # Dataset anotasi YOLO (sample)
├── sample/              # 10 citra sampel UV (FAIL QC)
├── weights/best.pt      # Bobot sumber untuk training/ekspor
├── weights/best.onnx    # Model YOLO11n untuk inference saat deploy
├── model.py             # Core model deteksi & CLI
├── qc_utils.py          # Helper pemetaan rak & utilitas bersama
├── rack_utils.py        # Helper ringan pemetaan rak untuk backend & UI
├── test_model.py        # Pengujian unit & integrasi API/UI
├── PRD.md               # Product Requirements Document
├── requirements.txt     # Dependensi runtime FastAPI
├── requirements-ui.txt  # Dependensi tambahan Streamlit
├── requirements-dev.txt # Dependensi UI + pengujian
├── requirements-training.txt # Dependensi training/ekspor ONNX
└── .env.example         # Template konfigurasi DATABASE_URL
```

---

## Persiapan & Instalasi

### 1. Environment Python & Database PostgreSQL
```powershell
pip install -r requirements.txt
```
File ini hanya memuat kebutuhan runtime backend. Jika perlu menjalankan dashboard Streamlit lama, instal tambahannya:
```powershell
pip install -r requirements-ui.txt
```
Buat database `benang_qc` di PostgreSQL, lalu salin `.env.example` menjadi `.env` dan sesuaikan koneksi PostgreSQL Anda:
```env
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5433/benang_qc
```
*(Tabel `users` dan `inspections` otomatis dibuat saat backend dijalankan, beserta akun Superadmin awal: username `admin`, password `admin123`.)*

### 2. Dependensi Frontend
```powershell
cd frontend
npm install
```

---

## Cara Menjalankan

### A. Web Dashboard Industrial (FastAPI + React)
Buka 2 terminal di folder proyek:

```powershell
# Terminal 1 — Backend API (port 8000)
python -m uvicorn backend.main:app --reload --port 8000
```
```powershell
# Terminal 2 — Frontend Web (port 5173)
cd frontend
npm run dev
```
Buka `http://localhost:5173` di browser dan login menggunakan akun `admin` / `admin123` (lalu buat akun `operator` dari tab **Kelola Akun**).

### B. CLI Batch / Single Image ([model.py](model.py))
```powershell
# Jalankan deteksi pada folder sample/
python model.py --input sample --output outputs
```

### C. Training / Ekspor Model (opsional)
Ultralytics hanya diperlukan di lingkungan training/ekspor, bukan di server inference:
```powershell
pip install -r requirements-training.txt

# Ekspor bobot terlatih ke ONNX (menghasilkan file di samping .pt)
python model.py --export-onnx --weights weights/best.pt

# Training ulang YOLO setelah menambah dataset berlabel
python model.py --train-data dataset/dataset_full.yaml --epochs 100
```
Perintah training juga otomatis mengekspor `best.pt` hasil training ke ONNX.

---

## Pengujian

```powershell
pip install -r requirements-dev.txt
python -m pytest -v test_model.py
```
