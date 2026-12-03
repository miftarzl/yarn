# Product Requirements Document (PRD)
## Sistem Computer Vision Quality Control Gulungan Benang Sinar UV

**Versi:** 1.0  
**Tanggal:** 2026-12-02  
**Workspace:** `d:\benang`

---

## 1. Ringkasan Eksekutif

Proyek ini membangun sistem **Computer Vision Quality Control (QC)** otomatis untuk mendeteksi setiap **gulungan benang (yarn cone)** yang disinari lampu **UV (ultraviolet)** menggunakan **bounding box**, serta mengklasifikasikan status QC-nya:
- **PASS QC (`SERAGAM`)**: pendaran warna benang di bawah sinar UV merata pada seluruh permukaan gulungan.
- **FAIL QC (`GRADASI`)**: terdapat **warna gradasi** (perbedaan warna/rona atau ketidakseragaman pendaran UV antar area pada satu gulungan benang), yang menandakan pencampuran lot benang, ketidaksamaan *optical brightener* (OBA), atau cacat pewarnaan.

---

## 2. Latar Belakang & Masalah

Di lantai produksi, inspeksi benang di bawah sinar UV dilakukan secara visual oleh operator di ruang/rak UV. Inspeksi manual rentan kelelahan mata, inkonsistensi ambang toleransi antar-operator, serta sulit diaudit.

Sistem CV dibutuhkan untuk:
1. Melokalisasi setiap gulungan benang dalam frame kamera dalam bentuk **bounding box** `[x1, y1, x2, y2]`.
2. Mengukur ada/tidaknya **gradasi warna** pada masing-masing gulungan secara objektif dan konsisten.

---

## 3. Audit Data Awal (`sample/`)

Hasil pemeriksaan 10 citra awal pada folder `sample/`:
- **Jumlah citra:** 10 file JPEG (`1200 × 1600` piksel).
- **Distribusi label:** **100% FAIL QC** (tidak lulus QC). **Belum tersedia citra PASS QC** dan **belum tersedia anotasi bounding box**.
- **Kondisi nyata di lapangan yang teramati pada sampel:**
  1. **Variasi sudut & skenario pengambilan gambar:** gulungan tersusun rapat di rak bertingkat (5–10 gulungan per frame) maupun dipegang langsung oleh operator (1 gulungan *close-up*).
  2. **Pencahayaan latar UV:** tabung lampu UV berwarna ungu/magenta terang (`R` dan `B` tinggi, `G` rendah) terlihat di belakang rak.
  3. **Oklusi fisik:** batang besi rak melintang di depan gulungan; beberapa gulungan saling bersentuhan atau terpotong tepi frame.
  4. **Objek pengganggu berfluoresensi:** baju putih/tangan operator, lantai beton, dan stiker/label kecil pada permukaan gulungan ikut memantulkan sinar UV.
  5. **Motion blur & variasi pencahayaan:** beberapa frame mengalami blur gerak (`09.18.09.jpeg`, `09.18.10 (3).jpeg`) dan perbedaan intensitas antar jarak kamera.
  6. **Pola gradasi FAIL QC yang muncul:**
     - Gradasi bercak/pita dua rona (mis. magenta/merah muda vs biru-sian terang pada `09.18.09 (1).jpeg`, `09.18.08.jpeg`, `09.18.09.jpeg`).
     - Gradasi hangat/kekuningan vs putih-kebiruan (`09.18.10 (2).jpeg`, `09.18.11 (1).jpeg`, `09.18.10 (3).jpeg`, `09.18.11.jpeg`).

> **Implikasi Penting:** Karena saat ini belum ada citra **PASS QC**, kalibrasi akhir ambang batas (*threshold*) PASS vs FAIL wajib divalidasi ulang setelah citra PASS dikumpulkan.

---

## 4. Ruang Lingkup & Target Pengguna

### Pengguna Utama
- **Operator QC / Inspector:** melihat hasil deteksi bounding box hijau (`PASS_QC`) / merah (`FAIL_QC`) beserta skor gradasi.
- **Supervisor / QA Engineer:** meninjau log JSON hasil inspeksi dan mengkurasi dataset untuk pelatihan model lanjutan.

### Ruang Lingkup MVP (Tahap 1 — Saat Ini)
- Deteksi bounding box gulungan benang dari citra statis (single image / batch folder).
- Penilaian status `FAIL_QC` vs `PASS_QC` berbasis analisis keseragaman warna UV pada ROI setiap bounding box.
- Ekspor visualisasi citra beranotasi, hasil terstruktur (`predictions.json`), serta opsional *pre-label* format YOLO (`.txt`) untuk mempercepat anotasi dataset.
- Dukungan model **YOLO (`ultralytics`)** ketika bobot hasil training (`best.pt`) sudah tersedia.

### Di Luar Ruang Lingkup MVP (Tahap Berikutnya)
- Integrasi kamera RTSP *real-time* & aktuator PLC/sorter otomatis.
- Dashboard web manajemen histori lot produksi.

---

## 5. Spesifikasi Fungsional

### 5.1 Input
- Citra RGB/BGR format `.jpg`, `.jpeg`, `.png` (tunggal maupun direktori).

### 5.2 Output per Citra
1. **Bounding Box & Prediksi (JSON):**
   ```json
   {
     "image": "sample/WhatsApp Image 2026-11-30 at 09.18.09 (1).jpeg",
     "width": 1200,
     "height": 1600,
     "detections": [
       {
         "bbox": [336, 654, 945, 1269],
         "class_name": "yarn_cone",
         "qc_status": "FAIL_QC",
         "gradation_score": 0.68,
         "confidence": 0.91,
         "metrics": {
           "sector_delta_ab": 18.4,
           "chroma_iqr": 9.2,
           "hue_spread": 8.7
         }
       }
     ]
   }
   ```
2. **Citra Visualisasi:** gambar dengan bounding box (`Merah = FAIL_QC`, `Hijau = PASS_QC`), label status, dan `gradation_score`.
3. **Opsional YOLO Labels (`.txt`):** koordinat ternormalisasi `class xc yc w h` untuk proses *human-in-the-loop labeling*.

---

## 6. Arsitektur Model (2-Tahap Hybrid)

Pendekatan 2-tahap dipilih agar sistem **langsung dapat digunakan hari ini** tanpa menunggu ribuan anotasi, namun siap ditingkatkan ke *deep learning* penuh saat dataset terkumpul:

### Tahap 1 — Deteksi Bounding Box Gulungan Benang (`Localization`)
- **Mode A (Zero-Label UV-Cone Detector — Default saat belum ada `best.pt`):**
  1. **Pemisahan Fluoresensi UV:** memanfaatkan fakta optik bahwa pendaran benang UV memiliki kanal `B` dan `G` tinggi dengan `B - R` signifikan, sedangkan lampu UV ungu memiliki `R > G` dan latar belakang gelap memiliki `G` rendah.
  2. **Deteksi Lubang Inti (*Paper Core*) & Pemisahan Gulungan (*Watershed*):** memanfaatkan lubang inti gelap di tengah gulungan serta puncak *distance transform* untuk memisahkan gulungan yang saling menempel pada rak.
  3. **Filtering Geometri:** menyaring komponen non-gulungan (tabung lampu panjang, tangan/lengan baju, pantulan kecil) berdasarkan rasio aspek, luas minimum, dan keberadaan inti/soliditas.
- **Mode B (Supervised YOLO Detector — Saat Dataset Siap):**
  - Menggunakan **YOLO (`yolo11n` / `yolov8n`)** melalui library `ultralytics` (sudah tersedia pada environment dengan GPU **NVIDIA RTX 3050 4 GB VRAM**).
  - Dapat dilatih dengan kelas `yarn_cone` (lalu masuk ke Tahap 2) atau multi-kelas langsung (`cone_pass`, `cone_fail`).

### Tahap 2 — Klasifikasi Gradasi Warna (`QC Gradation Analyzer`)
Untuk setiap bounding box gulungan yang terdeteksi:
1. **Masking ROI Bersih:** hanya mengambil area benang yang valid — mengecualikan latar luar, lubang inti gelap di tengah, bayangan/besi rak gelap, serta bercak stiker/pantulan jenuh (*overexposed*).
2. **Ekstraksi Fitur Warna Invarian Pencahayaan (CIE L\*a\*b\* & Rasio Kanal):**
   - Konversi ke ruang warna **CIE Lab** (memisahkan luminansi `L*` dari informasi warna `a*` hijau–merah dan `b*` biru–kuning) serta rasio kromatisitas `R/B` dan `G/B` agar lebih tahan terhadap penurunan kecerahan 3D di tepi silinder.
3. **Analisis Spasial Antar-Sektor (Radial & Sudut):**
   - Membagi permukaan gulungan menjadi beberapa sektor sudut (*angular sectors*) terhadap pusat gulungan dan mengukur perbedaan warna median antar-sektor (`sector_delta_ab`, `sector_chroma_shift`) serta sebaran kuartil (`chroma_iqr`).
   - Gulungan seragam (*PASS*) memiliki perubahan warna antar-sektor yang kecil meskipun tingkat terangnya berbeda; gulungan bergradasi (*FAIL*) memiliki pergeseran kromatisitas `a*/b*` yang nyata antar area/sektor.

---

## 7. Kebutuhan Non-Fungsional & Infrastruktur

- **Perangkat Keras Terdeteksi:** Python 3.10.6, PyTorch 2.5.1+cu121, Ultralytics 8.4.93, OpenCV 4.12.0, GPU NVIDIA GeForce RTX 3050 (4 GB VRAM).
- **Target Latensi:**
  - Mode CV Baseline: `< 250 ms` per citra (1200×1600 di CPU).
  - Mode YOLO (`yolo11n` 640px di RTX 3050): `< 30 ms` per citra (*real-time ready*).
- **Keandalan QC (Safety Margin):** Dalam QC pabrik, *False Negative* (gulungan FAIL lolos sebagai PASS) jauh lebih merugikan daripada *False Positive*. Ambang batas diset konservatif (*high recall* untuk `FAIL_QC`).

---

## 8. Rencana Pengumpulan Data & Kalibrasi Produksi

1. **Kumpulkan Citra PASS QC:** minimal **100 gulungan PASS** dan **100 gulungan FAIL** dengan variasi posisi rak dan jarak kamera.
2. **Standarisasi Lingkungan & Kamera:**
   - Kunci **White Balance (WB)**, **ISO**, dan **Shutter Speed** kamera (matikan *Auto White Balance* agar kamera tidak mengompensasi warna biru UV secara otomatis).
   - Pastikan ruang inspeksi tertutup dari cahaya matahari/lampu ruangan.
3. **Anotasi & Fine-Tuning YOLO:**
   - Jalankan mode `--export-yolo` untuk membuat draf label bounding box awal, koreksi di Roboflow/CVAT/LabelImg, lalu latih `yolo11n` selama 50–100 epoch.
4. **Kalibrasi Threshold Gradasi:**
   - Evaluasi distribusi `gradation_score` pada data PASS vs FAIL untuk menentukan titik potong optimal (target Recall `FAIL_QC >= 98%`).

---

## 9. Metrik Keberhasilan (KPI)

| Komponen | Metrik | Target Produksi |
|---|---|---|
| Deteksi Bounding Box | mAP@0.5 | `>= 0.95` |
| Deteksi Bounding Box | IoU rata-rata | `>= 0.80` |
| Klasifikasi QC (`FAIL_QC`) | Recall (Sensitivitas Cacat) | `>= 98%` |
| Klasifikasi QC (`PASS_QC`) | Specificity / False Reject Rate | `FRR <= 5%` |
| Kecepatan Inferensi | Waktu per frame | `<= 250 ms` (CV) / `<= 30 ms` (GPU YOLO) |

---

## 10. Risiko & Mitigasi

| Risiko | Dampak | Mitigasi |
|---|---|---|
| Belum ada citra PASS di dataset awal | Ambang batas PASS/FAIL belum teruji pada data negatif | Gunakan skor gradasi terukur + wajibkan kalibrasi ulang sebelum rilis produksi |
| Auto White Balance kamera berubah antar frame | Pergeseran rona biru-kuning palsu | Kunci WB manual + evaluasi gradasi relatif **di dalam satu gulungan** (antar-sektor) bukan nilai warna absolut |
| Baju putih / tangan operator ikut terdeteksi | False positive bounding box | Filter area/posisi/inti gulungan pada baseline, dan selesaikan tuntas dengan fine-tuning YOLO |
| Batang rak memotong gulungan | Satu gulungan terpecah jadi dua bbox | Operasi morfologi penutup celah (*closing*) + pengelompokan berbasis pusat inti (*core*) / YOLO |
