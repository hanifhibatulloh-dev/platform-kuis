# Laporan Tugas-6: CI/CD, Strategi Rilis Blue-Green, dan Infrastructure as Code

**Mata Kuliah:** Cloud Computing (Pertemuan 10 — Sub-CPMK 3.5)  
**Nama / NIM:** `[ISI NAMA DAN NIM ANDA]`  
**Repositori GitHub:** `[ISI URL REPO GITHUB ANDA]`  
**Tanggal:** `[ISI TANGGAL]`  

---

## 1. Arsitektur Pipeline dan VPS

Platform Kuis terdiri dari dua layanan mikro Python/Flask (`kuis` dan `nilai`) yang berjalan di VPS Ubuntu menggunakan Docker Compose di balik gerbang `Nginx` (`127.0.0.1:8080`).

- **Alur CI/CD (`.github/workflows/pipeline.yml`):**
  1. **`uji`**: Berjalan pada setiap `pull_request` dan `push` ke `main`. Menjalankan `pytest -q` (uji unit & uji kontrak `/nilai`).
  2. **`bangun`**: Hanya berjalan saat `push` ke `main` setelah `uji` hijau (`needs: uji`). Membangun image tak berubah (*immutable*) untuk `nilai` dan `kuis` dengan tag sidik komit `${{ github.sha }}` (tanpa `:latest`) lalu mendorongnya ke GHCR menggunakan `GITHUB_TOKEN` dengan izin terbatas `packages: write`.
  3. **`terapkan`**: Berjalan setelah `bangun` hijau pada `environment: produksi`. Terhubung via SSH sebagai pengguna `deploy` (hak minimal) untuk mengeksekusi `/opt/kuis/rilis.sh ${{ github.sha }}`.
- **Strategi Rilis Blue-Green (`rilis.sh`):**
  - Dipilih karena memberikan **zero-downtime** (lalu lintas dialihkan seketika lewat `nginx/slot.conf` + `nginx -s reload`), **gagal-aman** (jika `/health` gagal, slot baru dihentikan dan lalu lintas tetap di slot lama), serta **pembatalan cepat** dalam hitungan detik (`./rilis.sh --balik`).
  - Layanan `nilai` selalu diperbarui lebih dulu sebelum `kuis` karena `nilai` merupakan layanan yang dipanggil (*downstream dependency*).
- **Infrastructure as Code (`infra/ansible/server.yml`):**
  - Mengelola baseline VPS secara deklaratif dan idempoten: paket dasar, pengguna `deploy` non-root dalam grup `docker`, kunci SSH khusus, hardening SSH (`PermitRootLogin no`, `PasswordAuthentication no`), firewall UFW, direktori `/opt/kuis`, serta berkas `docker-compose.yml`, `nginx.conf`, `slot.conf`, dan `rilis.sh`.

---

## 2. Skenario Uji T1–T9 (Prediksi, Bukti, dan Analisis)

### T1 — Pull Request dari Cabang Fitur
- **Tindakan:** Membuat cabang fitur, melakukan perubahan kecil, dan membuka Pull Request ke `main`.
- **Prediksi:** Hanya job `uji` yang berjalan dan berstatus hijau. Job `bangun` dan `terapkan` tidak dijalankan karena kondisi `if: github.event_name == 'push' && github.ref == 'refs/heads/main'`.
- **Bukti:** `[TEMPEL SCREENSHOT GITHUB ACTIONS PR T1 DI SINI]`
- **Analisis:** Gerbang CI memverifikasi kode sebelum digabung tanpa menyentuh registri image maupun server produksi.

### T2 — Mematahkan Kontrak API (`422 → 400`)
- **Tindakan:** Mengubah kode status validasi payload tidak valid pada `layanan/nilai/app.py` dari `422` menjadi `400`, lalu push ke cabang PR.
- **Prediksi:** Job `uji` akan gagal (**merah**) pada `tests/test_kontrak.py`. Karena `bangun` bergantung pada `needs: uji`, tidak ada image yang dibangun atau didorong ke GHCR.
- **Bukti:** `[TEMPEL SCREENSHOT JOB UJI MERAH & LOG PYTEST T2 DI SINI]`
- **Analisis:** Sesuai prinsip CI (*tahap gagal menghentikan pipeline*), pelanggaran kontrak API antarlayanan tertangkap otomatis sebelum mencapai produksi.

### T3 — Penggabungan (Merge) ke `main`
- **Tindakan:** Mengembalikan kode status ke `422`, memastikan PR hijau, lalu merge ke `main`.
- **Prediksi:** Ketiga job (`uji`, `bangun`, `terapkan`) berjalan berurutan dan hijau. Image di GHCR bertag `GITHUB_SHA` yang identik dengan keluaran endpoint `/versi` di VPS.
- **Bukti:** `[TEMPEL SCREENSHOT 3 JOB HIJAU, PACKAGE GHCR, DAN OUTPUT curl /versi T3 DI SINI]`
- **Analisis:** Artefak yang diuji dan dibangun sekali di pipeline adalah artefak persis yang berjalan di produksi (*build once, deploy many*), dengan pengenal versi yang tidak ambigu.

### T4 — Rilis Versi Baru (Zero-Downtime Blue-Green)
- **Tindakan:** Menjalankan pemantau `curl` terus-menerus ke `http://127.0.0.1:8080/versi` di VPS sambil melakukan merge perubahan versi baru ke `main`.
- **Prediksi:** `rilis.sh` menaikkan slot kosong (`kuis-hijau`), memeriksa `/health`, lalu mengalihkan `slot.conf`. Seluruh permintaan pemantau mencatat HTTP `200` tanpa error `502/503`, dan respons berpindah mulus dari slot `biru` ke `hijau`.
- **Bukti:** `[TEMPEL LOG PEMANTAU CURL HTTP 200 & PERPINDAHAN SLOT T4 DI SINI]`
- **Analisis:** Strategi Blue-Green dengan `nginx -s reload` menjaga ketersediaan layanan 100% selama proses transisi rilis.

### T5 — Pembatalan Rilis (`./rilis.sh --balik`)
- **Tindakan:** Menjalankan `/opt/kuis/rilis.sh --balik` di VPS.
- **Prediksi:** Lalu lintas dialihkan kembali ke slot dan sidik komit sebelumnya dalam hitungan detik, dikonfirmasi lewat `curl http://127.0.0.1:8080/versi`.
- **Bukti:** `[TEMPEL OUTPUT TERMINAL ./rilis.sh --balik & WAKTU EKSEKUSI T5 DI SINI]`
- **Analisis:** Karena image versi lama tetap tersimpan secara tidak berubah (bertag SHA) dan slot sebelumnya siap, waktu pemulihan (*MTTR*) ditekan hingga hitungan detik.

### T6 — Idempotensi Ansible (Dijalankan Dua Kali)
- **Tindakan:** Menjalankan `ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml` dua kali berturut-turut.
- **Prediksi:** Eksekusi pertama menerapkan perubahan (`changed > 0`); eksekusi kedua wajib menghasilkan `changed=0` dan `failed=0`.
- **Bukti:** `[TEMPEL OUTPUT PLAY RECAP JALAN PERTAMA & KEDUA (changed=0) T6 DI SINI]`
- **Analisis:** Penggunaan modul deklaratif Ansible (`user`, `file`, `copy`, `lineinfile`, `ufw`) menjamin eksekusi berulang aman dan menghasilkan keadaan akhir identik.

### T7 — Deteksi dan Koreksi Drift pada `nginx.conf`
- **Tindakan:** Mengedit `/opt/kuis/nginx/nginx.conf` secara manual di VPS (simulasi *ad-hoc edit*), lalu menjalankan ulang Ansible `server.yml`.
- **Prediksi:** Ansible mendeteksi penyimpangan (*drift*), melaporkan `changed=1`, dan mengembalikan isi `nginx.conf` persis sesuai repositori Git.
- **Bukti:** `[TEMPEL OUTPUT DIFF/PLAY RECAP (changed=1) & VERIFIKASI ISI nginx.conf T7 DI SINI]`
- **Analisis:** Aturan emas IaC (*ubah repositori, bukan server*) ditegakkan secara otomatis sehingga insiden seperti "perbaikan Jumat malam" yang hilang tidak terulang.

### T8 — Pemeriksaan Keamanan Log Pipeline dan Riwayat Git
- **Tindakan:** Memeriksa log GitHub Actions (`uji`, `bangun`, `terapkan`) serta memindai riwayat Git (`git log -p`) untuk memastikan tidak ada rahasia tercecer.
- **Prediksi:** Seluruh nilai rahasia (`VPS_HOST`, `VPS_SSH_KEY`, `VPS_KNOWN_HOSTS`) tersamarkan (`***`) di log pipeline dan sama sekali tidak ditemukan di repositori maupun riwayat komit.
- **Bukti:** `[TEMPEL SCREENSHOT LOG MASKING *** DAN HASIL PEMERIKSAAN git log T8 DI SINI]`
- **Analisis:** Penyimpanan rahasia di level Environment (`produksi`) dan larangan menyimpan kredensial di kode meminimalkan risiko kebocoran kredensial.

### T9 — Kegagalan Health Check (`/health` Mengembalikan HTTP 500)
- **Tindakan:** Mengubah endpoint `/health` pada `layanan/kuis/app.py` agar mengembalikan HTTP `500`, lalu merge ke `main`.
- **Prediksi:** Job `uji` (bila health tidak dipatahkan di unit test) atau build selesai, lalu pada job `terapkan`, `rilis.sh` gagal saat memeriksa `/health` pada slot target, menghentikan kontainer baru, keluar dengan kode galat (`exit 1`) sehingga job `terapkan` berstatus **merah**, sementara lalu lintas di `127.0.0.1:8080` tetap dilayani versi lama (HTTP `200`).
- **Bukti:** `[TEMPEL SCREENSHOT JOB TERAPKAN MERAH, LOG GAGAL AMAN, DAN CURL TETAP VERSI LAMA T9 DI SINI]`
- **Analisis:** Mekanisme *fail-safe* mencegah versi rusak menerima lalu lintas produksi dan membuktikan bahwa "pipeline merah saat deploy" melindungi pengguna akhir.

---

## 3. Analisis Penerapan Prinsip Keamanan (Bobot 35%)

1. **Secrets per Lingkungan:** Seluruh rahasia penerapan (`VPS_HOST`, `VPS_SSH_KEY`, `VPS_KNOWN_HOSTS`) ditempatkan pada GitHub Environment `produksi`, bukan di kode sumber dan bukan di level repositori umum.
2. **Hak Minimal (*Least Privilege*):**
   - Pipeline tidak menggunakan akun `root`, melainkan akun khusus `deploy` dengan pasangan SSH key khusus CI/CD yang mudah dicabut dan dirotasi.
   - SSH server diperkeras dengan `PermitRootLogin no` dan `PasswordAuthentication no`.
   - Pada `pipeline.yml`, `permissions: {}` di level global dan izin `packages: write` hanya diberikan pada job `bangun` menggunakan `GITHUB_TOKEN` berumur pendek.
3. **Catatan Reflektif Jujur (Grup `docker`):**
   - Sesuai materi Pertemuan 10 (Slide 27), karena pengguna `deploy` tergabung dalam grup `docker` untuk menjalankan `docker compose`, secara teknis akses ke daemon Docker setara dengan hak `root` pada mesin VPS tersebut (misalnya melalui bind-mount direktori host ke dalam kontainer). Oleh karena itu, hak minimal pada arsitektur ini bersifat **relatif**; untuk penguatan lanjutan di produksi nyata, dapat digunakan Docker Rootless, pembatasan perintah SSH (`ForceCommand`), atau model pull-based GitOps (Argo CD/Flux) agar pipeline tidak memegang kunci SSH server sama sekali.

---

## 4. Refleksi & Kaitan dengan Metrik DORA

- **Frekuensi Penerapan & Waktu Tunggu Perubahan (*Lead Time*):** Dengan otomasi `git push` → `uji` → `bangun` → `terapkan`, langkah manual 7 tahap (±20 menit) berkurang menjadi 0 langkah tangan dalam hitungan menit.
- **Tingkat Kegagalan Perubahan (*Change Failure Rate*):** Uji kontrak API (`422` pada T2) dan *health check* sebelum pengalihan Nginx (T9) menyaring bug sebelum menyentuh pengguna.
- **Waktu Pemulihan (*MTTR*):** Strategi Blue-Green dengan `./rilis.sh --balik` (T5) dan image tak berubah bertag `GITHUB_SHA` membuat pemulihan dapat dilakukan dalam hitungan detik tanpa perlu *rebuild*.
- **Pembelajaran Kunci:** Pipeline hijau hanya menjamin hal yang diuji lolos; kualitas tes kontrak, disiplin tidak mengedit server secara manual, dan manajemen rahasia yang ketat sama pentingnya dengan otomasi itu sendiri.
