#!/usr/bin/env bash
set -euo pipefail

# Skrip rilis Blue-Green & Rollback untuk Platform Kuis
# Penggunaan:
#   ./rilis.sh <GITHUB_SHA>   -> rilis versi baru ke slot kosong
#   ./rilis.sh --balik        -> kembalikan lalu lintas ke slot/versi sebelumnya

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$BASE_DIR"

STATE_FILE="${BASE_DIR}/.rilis_state"
ENV_FILE="${BASE_DIR}/.env.deploy"
SLOT_CONF="${BASE_DIR}/nginx/slot.conf"
GATEWAY_URL="http://127.0.0.1:8080"

# Muat konfigurasi pemilik GHCR (disiapkan Ansible, bukan rahasia)
if [[ -f "${BASE_DIR}/.env.owner" ]]; then
    # shellcheck disable=SC1091
    source "${BASE_DIR}/.env.owner"
fi

if [[ -z "${GHCR_OWNER:-}" ]]; then
    echo "GALAT: GHCR_OWNER belum diatur (set di .env.owner atau variabel lingkungan)." >&2
    exit 1
fi

# Muat state rilis sebelumnya bila ada
AKTIF_SLOT=""
AKTIF_SHA=""
LAMA_SLOT=""
LAMA_SHA=""
if [[ -f "$STATE_FILE" ]]; then
    # shellcheck disable=SC1091
    source "$STATE_FILE"
fi

tulis_env_deploy() {
    local nilai_tag="$1"
    local biru_tag="$2"
    local hijau_tag="$3"
    cat > "$ENV_FILE" <<EOF
GHCR_OWNER=${GHCR_OWNER}
NILAI_TAG=${nilai_tag}
BIRU_TAG=${biru_tag}
HIJAU_TAG=${hijau_tag}
EOF
}

simpan_state() {
    cat > "$STATE_FILE" <<EOF
AKTIF_SLOT=${1}
AKTIF_SHA=${2}
LAMA_SLOT=${3}
LAMA_SHA=${4}
EOF
}

cek_sehat_kontainer() {
    local layanan="$1"
    local port="$2"
    local percobaan=15
    echo "Memeriksa kesehatan layanan '${layanan}' pada port ${port}..."
    for i in $(seq 1 "$percobaan"); do
        if docker compose --env-file "$ENV_FILE" exec -T "$layanan" \
            python -c "import sys, urllib.request; r = urllib.request.urlopen('http://127.0.0.1:${port}/health', timeout=2); sys.exit(0 if r.status == 200 else 1)" >/dev/null 2>&1; then
            echo "Layanan '${layanan}' SEHAT (percobaan ke-${i})."
            return 0
        fi
        sleep 1
    done
    echo "GALAT: Layanan '${layanan}' gagal pemeriksaan /health setelah ${percobaan} detik." >&2
    return 1
}

alihkan_nginx() {
    local target_slot="$1"
    echo "set \$kuis_upstream \"kuis-${target_slot}:5000\";" > "$SLOT_CONF"
    docker compose --env-file "$ENV_FILE" up -d --no-deps gerbang
    docker compose --env-file "$ENV_FILE" exec -T gerbang nginx -t
    docker compose --env-file "$ENV_FILE" exec -T gerbang nginx -s reload
    echo "Lalu lintas Nginx dialihkan ke slot: kuis-${target_slot}."
}

uji_asap() {
    local expected_sha="$1"
    local body
    body="$(curl -fsS --max-time 5 "${GATEWAY_URL}/versi")"
    echo "Respons uji asap /versi: ${body}"
    if [[ "$body" != *"${expected_sha}"* ]]; then
        echo "GALAT: Versi pada gerbang tidak sesuai target (${expected_sha})." >&2
        return 1
    fi
    curl -fsS --max-time 5 "${GATEWAY_URL}/health" >/dev/null
    echo "Uji asap LULUS (HTTP 200, versi=${expected_sha})."
}

if [[ "${1:-}" == "--balik" ]]; then
    if [[ -z "$LAMA_SLOT" || -z "$LAMA_SHA" ]]; then
        echo "GALAT: Tidak ada riwayat versi sebelumnya untuk pembatalan (--balik)." >&2
        exit 1
    fi
    echo "=== MEMULAI PEMBATALAN (ROLLBACK) ke slot '${LAMA_SLOT}' (versi ${LAMA_SHA}) ==="

    if [[ "$LAMA_SLOT" == "biru" ]]; then
        tulis_env_deploy "$LAMA_SHA" "$LAMA_SHA" "${AKTIF_SHA:-$LAMA_SHA}"
    else
        tulis_env_deploy "$LAMA_SHA" "${AKTIF_SHA:-$LAMA_SHA}" "$LAMA_SHA"
    fi

    # Pastikan slot lama hidup dan sehat
    docker compose --env-file "$ENV_FILE" up -d --no-deps "kuis-${LAMA_SLOT}"
    cek_sehat_kontainer "kuis-${LAMA_SLOT}" 5000

    # Alihkan kembali Nginx dalam hitungan detik
    alihkan_nginx "$LAMA_SLOT"
    uji_asap "$LAMA_SHA"

    # Tukar catatan state
    simpan_state "$LAMA_SLOT" "$LAMA_SHA" "$AKTIF_SLOT" "$AKTIF_SHA"
    echo "=== PEMBATALAN BERHASIL: slot aktif sekarang '${LAMA_SLOT}' (${LAMA_SHA}) ==="
    exit 0
fi

TARGET_SHA="${1:-}"
if [[ -z "$TARGET_SHA" || "$TARGET_SHA" == "latest" ]]; then
    echo "GALAT: Sertakan sidik komit (GITHUB_SHA) yang valid. Tag 'latest' dilarang." >&2
    exit 1
fi

# Tentukan slot target (slot kosong)
if [[ "$AKTIF_SLOT" == "biru" ]]; then
    TARGET_SLOT="hijau"
else
    TARGET_SLOT="biru"
fi

echo "=== MEMULAI RILIS BLUE-GREEN ==="
echo "Slot aktif saat ini : ${AKTIF_SLOT:-belum ada} (${AKTIF_SHA:-none})"
echo "Slot target baru    : ${TARGET_SLOT} (${TARGET_SHA})"

# Siapkan tag image per slot tanpa menimpa slot yang sedang aktif
if [[ "$TARGET_SLOT" == "biru" ]]; then
    tulis_env_deploy "$TARGET_SHA" "$TARGET_SHA" "${AKTIF_SHA:-$TARGET_SHA}"
else
    tulis_env_deploy "$TARGET_SHA" "${AKTIF_SHA:-$TARGET_SHA}" "$TARGET_SHA"
fi

# 1. Tarik image tak berubah dari GHCR
docker compose --env-file "$ENV_FILE" pull nilai "kuis-${TARGET_SLOT}"

# 2. Perbarui layanan 'nilai' lebih dulu (layanan yang dipanggil dirilis dulu)
docker compose --env-file "$ENV_FILE" up -d --no-deps nilai
cek_sehat_kontainer "nilai" 5001

# 3. Naikkan slot kuis target
docker compose --env-file "$ENV_FILE" up -d --no-deps "kuis-${TARGET_SLOT}"

# 4. Periksa kesehatan slot baru; bila gagal -> hentikan slot baru, lalu lintas tetap lama
if ! cek_sehat_kontainer "kuis-${TARGET_SLOT}" 5000; then
    echo "GAGAL AMAN: Menghentikan kuis-${TARGET_SLOT}. Lalu lintas tetap di slot '${AKTIF_SLOT:-none}'." >&2
    docker compose --env-file "$ENV_FILE" stop "kuis-${TARGET_SLOT}" >/dev/null 2>&1 || true
    exit 1
fi

# 5. Alihkan saklar Nginx ke slot baru
alihkan_nginx "$TARGET_SLOT"

# 6. Uji asap melalui gerbang 127.0.0.1:8080
if ! uji_asap "$TARGET_SHA"; then
    echo "GAGAL UJI ASAP: Mengembalikan lalu lintas ke slot lama '${AKTIF_SLOT}'..." >&2
    if [[ -n "$AKTIF_SLOT" ]]; then
        alihkan_nginx "$AKTIF_SLOT"
    fi
    docker compose --env-file "$ENV_FILE" stop "kuis-${TARGET_SLOT}" >/dev/null 2>&1 || true
    exit 1
fi

# 7. Simpan state baru (slot lama dibiarkan siap/terjaga agar --balik berlangsung dalam detik)
simpan_state "$TARGET_SLOT" "$TARGET_SHA" "${AKTIF_SLOT:-$TARGET_SLOT}" "${AKTIF_SHA:-$TARGET_SHA}"
echo "=== RILIS BERHASIL: slot aktif '${TARGET_SLOT}' dengan versi '${TARGET_SHA}' ==="
