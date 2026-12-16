# Platform Kuis — Tugas-6 (CI/CD, Blue-Green Deployment, & IaC)

Repositori implementasi **Tugas-6 Cloud Computing (Pertemuan 10)** untuk otomasi pengiriman **Platform Kuis** (layanan mikro `kuis` dan `nilai` di balik gerbang `Nginx 127.0.0.1:8080`).

## Komponen Utama
- **Layanan Aplikasi:**
  - `layanan/kuis/` — Layanan Flask utama (`/`, `/health`, `/versi`, `/soal`, `/kumpul`).
  - `layanan/nilai/` — Layanan Flask backend penilaian (`/health`, `/versi`, `/nilai` dengan kontrak validasi HTTP `422`).
- **Pengujian Otomatis (`tests/`):**
  - `test_unit.py` — Uji unit kedua layanan dan integrasi mock `/kumpul`.
  - `test_kontrak.py` — Uji kontrak endpoint `/nilai` (wajib HTTP `422` untuk input tidak valid).
- **Pipeline CI/CD (`.github/workflows/pipeline.yml`):**
  - `uji` (PR & push) → `bangun` (khusus `main`, push ke GHCR bertag `GITHUB_SHA`) → `terapkan` (`environment: produksi`, SSH pengguna `deploy`).
- **Rilis Blue-Green (`infra/compose/docker-compose.yml`, `infra/nginx/`, `infra/scripts/rilis.sh`):**
  - Dua slot (`kuis-biru` dan `kuis-hijau`), health check `/health`, gagal-aman (*fail-safe*), dan rollback cepat (`./rilis.sh --balik`).
- **Infrastructure as Code (`infra/ansible/server.yml`):**
  - Baseline VPS Ubuntu deklaratif dan idempoten (pengguna `deploy`, grup `docker`, SSH hardening, firewall UFW, direktori `/opt/kuis`, Compose, Nginx, dan `rilis.sh`).
- **Dokumentasi (`docs/`):**
  - `docs/RUNBOOK.md` — Prosedur operasional rilis, rollback, dan rotasi rahasia.
  - `docs/LAPORAN_TUGAS6.md` — Draf laporan Tugas-6 (prediksi, bukti T1–T9, analisis, refleksi).
  - `docs/PANDUAN_EKSEKUSI.md` — Panduan langkah demi langkah setup VPS, GitHub Secrets, dan eksekusi T1–T9.

## Menjalankan Uji Lokal
```bash
pip install flask pytest
pytest -q
```
