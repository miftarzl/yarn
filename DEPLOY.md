# Panduan Deploy UV Yarn QC ke VPS (Docker + Nginx + GitHub)

Aplikasi ini sudah dikonfigurasi untuk berjalan di VPS menggunakan **Docker Compose** dengan arsitektur:
- **PostgreSQL 16** (`yarn_qc_db`) — database & volume persisten `pg_data`
- **FastAPI + ONNX Runtime** (`yarn_qc_backend`) — backend API & deteksi UV + volume gambar `history_data`
- **Nginx + React Build** (`yarn_qc_nginx`) — web server port **3018** yang melayani frontend & mem-proxy `/api/` ke backend

Target akses:
- `http://110.232.92.134:3018`
- `http://dev.nayakacloud.com:3018`

---

## 1. Push Kode ke GitHub (dari Komputer Lokal)

Pastikan semua file Docker dan Nginx sudah ter-commit dan terkirim ke repository GitHub (`https://github.com/miftarzl/yarn.git`):

```powershell
git add .
git commit -m "Add Docker, Nginx, and Compose setup for VPS deployment"
git push origin main
```

---

## 2. Persiapan di VPS (`110.232.92.134`)

Login ke VPS via SSH:

```bash
ssh user@110.232.92.134
```

Pastikan **Git**, **Docker**, dan **Docker Compose** sudah terpasang. Jika belum (Ubuntu/Debian):

```bash
sudo apt update && sudo apt install -y git curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
```
*(Logout dan login SSH kembali agar hak akses group `docker` aktif.)*

Buka port **3018** di firewall (jika menggunakan `ufw`):

```bash
sudo ufw allow 3018/tcp
sudo ufw status
```

---

## 3. Clone & Jalankan Aplikasi di VPS

```bash
# 1. Clone repository dari GitHub
git clone https://github.com/miftarzl/yarn.git
cd yarn

# 2. Buat file .env dari template
cp .env.docker.example .env
nano .env
```

Ubah minimal nilai berikut di `.env`:
- `POSTGRES_PASSWORD`: password database yang kuat
- `AUTH_SECRET`: string acak panjang (bisa generate dengan `openssl rand -hex 32`)
- `SUPERADMIN_PASSWORD`: password awal akun `admin`

Lalu build dan jalankan semua container:

```bash
docker compose up -d --build
```

---

## 4. Verifikasi Layanan

Cek status container:

```bash
docker compose ps
```

Pastikan ketiga container (`yarn_qc_db`, `yarn_qc_backend`, `yarn_qc_nginx`) berstatus `Up` / `healthy`.

Cek koneksi backend melalui Nginx:

```bash
curl http://127.0.0.1:3018/api/health
```

Jika berhasil, responsnya akan seperti:
```json
{"status":"ok","db":"connected","detail":"ok"}
```

Buka di browser:
- `http://110.232.92.134:3018`
- `http://dev.nayakacloud.com:3018` *(pastikan DNS A record `dev.nayakacloud.com` mengarah ke `110.232.92.134`)*

Login awal menggunakan username `admin` dan password sesuai `SUPERADMIN_PASSWORD` di `.env` (default: `admin123`).

---

## 5. Cara Update Aplikasi dari GitHub

Setiap kali ada pembaruan kode yang di-push ke GitHub:

```bash
# Di VPS, masuk ke folder proyek
cd ~/yarn
git pull origin main
docker compose up -d --build
```

Data database (`pg_data`) dan riwayat gambar inspeksi (`history_data`) tetap aman karena tersimpan di Docker volume.

---

## Catatan Tambahan

1. **Akses Kamera Live (`Stasiun 2 Kamera`):** Browser modern membatasi akses webcam (`navigator.mediaDevices.getUserMedia`) pada origin HTTP non-localhost. Jika operator mengakses via `dev.nayakacloud.com:3018` dengan HTTP dan kamera diblokir browser:
   - Untuk akses dengan **HTTPS**, Anda bisa memasang Nginx/Caddy di host VPS (port 80/443 dengan Certbot SSL) yang me-reverse proxy ke `http://127.0.0.1:3018`.
   - Atau gunakan tab **Inspeksi Upload** jika tidak menggunakan HTTPS.
2. **Melihat Log Container:**
   ```bash
   docker compose logs -f backend
   docker compose logs -f frontend
   ```
