# Panduan Eksekusi Mandiri (Checklist Persiapan & T1–T9)

Seluruh kode, konfigurasi Docker Compose, Nginx, skrip Blue-Green (`rilis.sh`), playbook Ansible (`server.yml`), pipeline GitHub Actions (`pipeline.yml`), Runbook, dan draf laporan sudah siap di folder `platform-kuis/`.

Berikut adalah **bagian yang perlu Anda lakukan sendiri** karena membutuhkan akun GitHub dan VPS Ubuntu Anda.

---

## A. Prasyarat yang Perlu Anda Siapkan

1. **Akun GitHub & Repositori Baru**
   - Buat repositori baru di GitHub (misalnya: `platform-kuis`).
   - Pastikan Packages (GHCR) diaktifkan pada akun GitHub Anda.
2. **VPS Ubuntu (22.04 atau 24.04) dengan Docker & Docker Compose terpasang**
   - Pastikan VPS memiliki IP publik yang dapat diakses via SSH port 22 oleh GitHub Actions runner.
   - Jika Docker belum terpasang di VPS, jalankan sekali di VPS:
     ```bash
     curl -fsSL https://get.docker.com | sh
     ```
3. **Ansible di Mesin Lokal (atau WSL2 Ubuntu di Windows)**
   - Karena Ansible tidak berjalan native di Windows CMD/PowerShell, jalankan perintah `ansible-playbook` dari **WSL2 (Ubuntu)** atau langsung dari mesin Linux/macOS:
     ```bash
     sudo apt update && sudo apt install -y ansible
     ansible-galaxy collection install ansible.posix community.general
     ```

---

## B. Langkah Setup Awal (Sekali Saja)

### 1. Buat Kunci SSH Khusus untuk Akun `deploy`
Jalankan di WSL2 / terminal lokal Anda (**JANGAN simpan di dalam folder `platform-kuis`!**):
```bash
ssh-keygen -t ed25519 -C "kuis-deploy" -f ~/.ssh/kuis_deploy -N ""
```
Ini menghasilkan:
- Private key: `~/.ssh/kuis_deploy` (untuk GitHub Environment Secret `VPS_SSH_KEY`).
- Public key: `~/.ssh/kuis_deploy.pub` (untuk dipasang ke VPS oleh Ansible).

### 2. Sesuaikan `infra/ansible/inventory.ini`
Ubah 3 nilai berikut di `infra/ansible/inventory.ini`:
- `ansible_host=IP_VPS_ANDA` → ganti dengan IP publik VPS Anda.
- `ansible_user=ubuntu` → ganti jika user awal VPS Anda berbeda (mis. `root` atau nama user lain).
- `ghcr_owner=GANTI_USERNAME_GITHUB_ANDA` → ganti dengan username GitHub Anda (huruf kecil).

### 3. Jalankan Ansible Baseline (Sekaligus Bukti T6!)
Dari folder `platform-kuis` di WSL2:
```bash
# Dry-run dulu (opsional, bagus untuk bukti --check)
ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml --check --diff

# Jalan pertama (menerapkan baseline: changed > 0)
ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml

# Jalan kedua (BUKTI T6: wajib changed=0!)
ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml
```
> **Ambil screenshot** output `PLAY RECAP` jalan pertama dan jalan kedua (`changed=0`) untuk bukti **T6**.

### 4. Login GHCR di VPS (Jika Package GHCR Privat)
Jika repositori/package GHCR Anda bersifat **privat**, login sekali sebagai `deploy` di VPS dengan Personal Access Token (`read:packages`):
```bash
ssh -i ~/.ssh/kuis_deploy deploy@<IP_VPS>
echo "<PAT_READ_PACKAGES>" | docker login ghcr.io -u <USERNAME_GITHUB> --password-stdin
```
*(Jika repositori publik dan package GHCR diset publik, langkah ini tidak wajib).*

### 5. Ambil `known_hosts` VPS & Atur GitHub Environment Secrets (`produksi`)
1. Ambil sidik jari SSH host VPS dari terminal lokal:
   ```bash
   ssh-keyscan -H <IP_VPS>
   ```
2. Di GitHub repo Anda, buka **Settings → Environments → New environment**, beri nama **`produksi`**.
3. Tambahkan 3 **Environment secrets** berikut ke environment `produksi`:
   - `VPS_HOST` : IP publik VPS Anda (mis. `203.0.113.10`)
   - `VPS_SSH_KEY` : isi penuh file `~/.ssh/kuis_deploy` (private key)
   - `VPS_KNOWN_HOSTS` : seluruh output dari perintah `ssh-keyscan -H <IP_VPS>`
4. (Disarankan) Aktifkan **Branch protection rule** pada cabang `main` (*Require status checks to pass before merging* → pilih `Uji Unit dan Kontrak`).

### 6. Inisialisasi Git dan Push Awal ke `main`
Dari folder `platform-kuis`:
```bash
git init -b main
git add .
git commit -m "init: aplikasi platform kuis, pipeline CI/CD, blue-green, dan Ansible IaC"
git remote add origin https://github.com/<USERNAME_GITHUB>/platform-kuis.git
git push -u origin main
```
Tunggu pipeline selesai—ini akan membangun image pertama dan menaikkan slot `kuis-biru` di VPS.

---

## C. Langkah Eksekusi Skenario Uji T1–T9

- **T1 (PR hijau, hanya `uji` berjalan):**
  ```bash
  git checkout -b fitur/uji-t1
  # Tambah komentar kecil di layanan/kuis/app.py
  git commit -am "feat: perubahan kecil untuk uji T1"
  git push -u origin fitur/uji-t1
  ```
  Buka PR ke `main` di GitHub → **screenshot** hanya job `uji` yang berjalan (hijau).

- **T2 (Patahkan kontrak `422 → 400`):**
  Di cabang `fitur/uji-t1`, ubah `return jsonify(...), 422` di `layanan/nilai/app.py` menjadi `400`:
  ```bash
  git commit -am "test: patahkan kontrak 422 menjadi 400 (T2)"
  git push
  ```
  Cek PR di GitHub → **screenshot** job `uji` merah dan tidak ada image baru di GHCR.

- **T3 (Perbaiki & merge ke `main`):**
  Kembalikan `400` → `422` di `layanan/nilai/app.py`, commit & push sampai PR hijau, lalu **Merge PR** ke `main`.
  **Screenshot** ketiga job hijau, tag SHA di GHCR, dan jalankan di VPS:
  ```bash
  curl -s http://127.0.0.1:8080/versi
  ```

- **T4 (Rilis versi baru tanpa jeda — semua HTTP 200):**
  1. Buka terminal SSH ke VPS dan jalankan pemantau:
     ```bash
     while true; do
       printf "%s " "$(date +%H:%M:%S)"
       curl -s -w " HTTP:%{http_code}\n" http://127.0.0.1:8080/versi
       sleep 0.5
     done
     ```
  2. Di lokal, buat perubahan kecil di `layanan/kuis/app.py`, push ke `main` (atau merge PR).
  3. Amati terminal pemantau: slot berpindah dari `biru` ke `hijau`, versi berubah ke SHA baru, dan **semua respons HTTP:200**. **Screenshot!**

- **T5 (Rollback `./rilis.sh --balik`):**
  Di VPS sebagai user `deploy`:
  ```bash
  time /opt/kuis/rilis.sh --balik
  curl -s http://127.0.0.1:8080/versi
  ```
  **Screenshot** output rollback dan waktu eksekusinya (hitungan detik).

- **T6 (Ansible dua kali):** Sudah dilakukan pada langkah B.3 (`changed=0`).

- **T7 (Simulasi drift pada `nginx.conf`):**
  1. Di VPS, ubah manual `/opt/kuis/nginx/nginx.conf` (misal tambah komentar `# edit manual jumat malam` di baris pertama).
  2. Dari mesin lokal/WSL2, jalankan:
     ```bash
     ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml --diff
     ```
  3. **Screenshot** hasil `changed=1` dan bukti komentar manual sudah hilang (kembali sesuai repo).

- **T8 (Periksa log pipeline & riwayat Git):**
  1. Buka log job `terapkan` di GitHub Actions → **screenshot** bahwa rahasia disamarkan sebagai `***`.
  2. Jalankan di lokal:
     ```bash
     git log -p | grep -iE "BEGIN OPENSSH PRIVATE KEY|VPS_SSH_KEY" || echo "BERSIH: Tidak ada rahasia di riwayat Git"
     ```
  3. **Screenshot** hasilnya.

- **T9 (`/health` dibuat mengembalikan 500):**
  1. Pada `layanan/kuis/app.py`, ubah status code pada fungsi `health()` dari `200` menjadi `500` (dan sementara sesuaikan `test_kuis_health_dan_versi` di `tests/test_unit.py` atau aktifkan kondisi `500` saat `SLOT_NAME != "lokal"` agar lolos `uji` dan masuk ke job `terapkan`!).
     > **Tips T9:** Cara paling rapi agar lolos `uji` dan langsung mengetes `terapkan`: di `layanan/kuis/app.py` dalam fungsi `health()`, tambahkan sementara:
     > `if SLOT_NAME != "lokal": return jsonify({"status": "error"}), 500`
  2. Commit dan push/merge ke `main`.
  3. Amati GitHub Actions: job `uji` & `bangun` hijau, job `terapkan` **merah** (gagal health check).
  4. Cek di VPS: `curl -s -i http://127.0.0.1:8080/versi` → tetap **HTTP 200** dan tetap melayani **versi lama**! **Screenshot!**
  5. Setelah selesai, kembalikan `layanan/kuis/app.py` ke normal dan push lagi ke `main`.
