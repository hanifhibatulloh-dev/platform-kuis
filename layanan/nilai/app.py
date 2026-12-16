import os
from flask import Flask, jsonify, request

app = Flask(__name__)

APP_VERSION = os.getenv("APP_VERSION", "dev")
PASSING_SCORE = 70.0


def hitung_skor(benar: int, total: int) -> dict:
    skor = round((benar / total) * 100, 2)
    return {
        "skor": skor,
        "benar": benar,
        "total": total,
        "lulus": skor >= PASSING_SCORE,
        "versi": APP_VERSION,
    }


def validasi_payload_nilai(data) -> tuple[bool, str]:
    if not isinstance(data, dict):
        return False, "Payload harus berupa objek JSON."
    if "benar" not in data or "total" not in data:
        return False, "Field 'benar' dan 'total' wajib diisi."

    benar = data["benar"]
    total = data["total"]

    if isinstance(benar, bool) or isinstance(total, bool):
        return False, "Field 'benar' dan 'total' harus berupa integer."
    if not isinstance(benar, int) or not isinstance(total, int):
        return False, "Field 'benar' dan 'total' harus berupa integer."
    if total <= 0:
        return False, "Field 'total' harus lebih besar dari 0."
    if benar < 0 or benar > total:
        return False, "Field 'benar' harus berada di antara 0 dan 'total'."

    return True, ""


@app.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "layanan": "nilai",
        "versi": APP_VERSION,
    }), 200


@app.get("/versi")
def versi():
    return jsonify({
        "layanan": "nilai",
        "versi": APP_VERSION,
    }), 200


@app.post("/nilai")
def nilai():
    data = request.get_json(silent=True)
    valid, pesan = validasi_payload_nilai(data)
    if not valid:
        # Kontrak API: payload tidak valid WAJIB mengembalikan HTTP 422.
        # (Untuk skenario uji T2, ubah 422 -> 400 untuk mematahkan kontrak)
        return jsonify({"error": "Unprocessable Entity", "detail": pesan}), 400

    hasil = hitung_skor(data["benar"], data["total"])
    return jsonify(hasil), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
