import json
import os
import urllib.error
import urllib.request
from flask import Flask, jsonify, request

app = Flask(__name__)

APP_VERSION = os.getenv("APP_VERSION", "dev")
SLOT_NAME = os.getenv("SLOT_NAME", "lokal")
NILAI_URL = os.getenv("NILAI_URL", "http://nilai:5001")

DAFTAR_SOAL = [
    {
        "id": "1",
        "pertanyaan": "Apa tag image Docker yang direkomendasikan untuk penerapan produksi?",
        "pilihan": {"a": "latest", "b": "sidik komit (GITHUB_SHA)", "c": "dev"},
        "kunci": "b",
    },
    {
        "id": "2",
        "pertanyaan": "Strategi rilis dengan dua lingkungan penuh dan saklar pengalih lalu lintas disebut?",
        "pilihan": {"a": "Recreate", "b": "Blue-Green", "c": "Manual SSH"},
        "kunci": "b",
    },
    {
        "id": "3",
        "pertanyaan": "Hasil Ansible pada eksekusi kedua berturut-turut untuk playbook idempoten adalah?",
        "pilihan": {"a": "changed=0", "b": "changed=3", "c": "failed=1"},
        "kunci": "a",
    },
]


def panggil_layanan_nilai(benar: int, total: int) -> tuple[dict, int]:
    payload = json.dumps({"benar": benar, "total": total}).encode("utf-8")
    req = urllib.request.Request(
        url=f"{NILAI_URL}/nilai",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8")), resp.status
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            return json.loads(body), exc.code
        except json.JSONDecodeError:
            return {"error": body}, exc.code


@app.get("/")
def index():
    return jsonify({
        "aplikasi": "platform-kuis",
        "layanan": "kuis",
        "slot": SLOT_NAME,
        "versi": APP_VERSION,
    }), 200


@app.get("/health")
def health():
    # Simulasi uji T9: kembalikan HTTP 500 saat berjalan di slot server
    if SLOT_NAME != "lokal":
        return jsonify({"status": "error", "layanan": "kuis", "versi": APP_VERSION}), 500
    if os.getenv("FORCE_UNHEALTHY", "false").lower() == "true":
        return jsonify({"status": "error", "layanan": "kuis", "versi": APP_VERSION}), 500

    return jsonify({
        "status": "ok",
        "layanan": "kuis",
        "slot": SLOT_NAME,
        "versi": APP_VERSION,
    }), 200


@app.get("/versi")
def versi():
    return jsonify({
        "layanan": "kuis",
        "slot": SLOT_NAME,
        "versi": APP_VERSION,
    }), 200


@app.get("/soal")
def soal():
    soal_publik = [
        {"id": s["id"], "pertanyaan": s["pertanyaan"], "pilihan": s["pilihan"]}
        for s in DAFTAR_SOAL
    ]
    return jsonify({"soal": soal_publik, "versi": APP_VERSION}), 200


@app.post("/kumpul")
def kumpul():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("jawaban"), dict):
        return jsonify({"error": "Payload harus memuat objek 'jawaban'."}), 422

    jawaban_user = data["jawaban"]
    benar = sum(
        1 for s in DAFTAR_SOAL if jawaban_user.get(s["id"]) == s["kunci"]
    )
    total = len(DAFTAR_SOAL)

    hasil, status_code = panggil_layanan_nilai(benar, total)
    if status_code != 200:
        return jsonify({"error": "Gagal menghitung nilai", "detail": hasil}), status_code

    hasil["slot"] = SLOT_NAME
    return jsonify(hasil), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

# uji skenario T1
