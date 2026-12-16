# Runbook Operasional — Platform Kuis

Dokumen ini menjadi panduan standar operasional untuk memicu rilis, melakukan pembatalan (*rollback*), memutar rahasia (*secret rotation*), dan mengoreksi *configuration drift* pada VPS Platform Kuis.

---

## 1. Memicu Rilis Baru (Normal — Blue-Green)
1. Buat cabang fitur pendek dari `main`:
   ```bash
   git checkout -b fitur/nama-perubahan
   ```
2. Lakukan perubahan, jalankan `pytest -q` di lokal, lalu commit dan push cabang fitur.
3. Buka **Pull Request** ke `main`. Pastikan job **`uji`** berstatus **hijau**.
4. Lakukan **Merge** ke `main`. Pipeline akan otomatis menjalankan:
   - `uji` → `bangun` (mendorong `ghcr.io/<owner>/nilai:<SHA>` dan `kuis:<SHA>`) → `terapkan` (`environment: produksi`).
5. Verifikasi hasil rilis di VPS:
   ```bash
   curl -s http://127.0.0.1:8080/versi
   curl -s http://127.0.0.1:8080/health
   ```

---

## 2. Membatalkan Rilis (Rollback dalam Hitungan Detik)
Jika versi baru mengalami gangguan fungsional setelah lolos `/health`:
1. Masuk ke VPS sebagai pengguna `deploy`:
   ```bash
   ssh -i ~/.ssh/kuis_deploy deploy@<IP_VPS>
   ```
2. Jalankan perintah pembatalan:
   ```bash
   cd /opt/kuis
   ./rilis.sh --balik
   ```
3. Skrip akan memastikan slot sebelumnya sehat, mengalihkan `nginx/slot.conf`, me-reload Nginx, dan menjalankan uji asap.
4. Verifikasi versi aktif telah kembali ke sidik komit sebelumnya:
   ```bash
   curl -s http://127.0.0.1:8080/versi
   ```

---

## 3. Penanganan Kegagalan Health Check Otomatis (Fail-Safe)
Jika rilis baru gagal lolos `/health` (misalnya mengembalikan HTTP `500`):
- `rilis.sh` otomatis menghentikan kontainer slot target, **tidak mengubah `slot.conf`**, membiarkan lalu lintas tetap pada slot lama, dan keluar dengan kode `1`.
- Job `terapkan` di GitHub Actions berstatus **merah**.
- Tindakan tim: periksa log kontainer gagal (`docker logs kuis-hijau` atau `kuis-biru`), perbaiki kode lewat PR baru, lalu merge kembali.

---

## 4. Memutar Rahasia & Kunci SSH Deploy (Secret Rotation)
Lakukan rotasi berkala atau segera jika kunci SSH `deploy` dicurigai bocor:
1. Buat pasangan kunci SSH Ed25519 baru di mesin admin:
   ```bash
   ssh-keygen -t ed25519 -C "kuis-deploy-baru" -f ~/.ssh/kuis_deploy_baru
   ```
2. Perbarui `deploy_ssh_pubkey_file` di `infra/ansible/inventory.ini` mengarah ke `~/.ssh/kuis_deploy_baru.pub` dan jalankan:
   ```bash
   ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml
   ```
3. Hapus public key lama dari `/home/deploy/.ssh/authorized_keys` di VPS (atau gunakan `exclusive: true` saat rotasi).
4. Perbarui secret **`VPS_SSH_KEY`** di **GitHub → Settings → Environments → `produksi`** dengan isi private key baru (`~/.ssh/kuis_deploy_baru`).
5. Uji ulang pipeline `terapkan` untuk memastikan kunci baru berfungsi dan kunci lama sudah tertolak.

---

## 5. Mendeteksi & Mengoreksi Configuration Drift
Jangan pernah mengubah konfigurasi server secara manual lewat SSH. Jika dicurigai terjadi perubahan manual (*drift*):
1. Jalankan mode periksa (*dry-run*):
   ```bash
   ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml --check --diff
   ```
2. Terapkan koreksi agar server kembali identik dengan repositori Git:
   ```bash
   ansible-playbook -i infra/ansible/inventory.ini infra/ansible/server.yml
   ```
