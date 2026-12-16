import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_nilai_module():
    spec = importlib.util.spec_from_file_location(
        "nilai_app_kontrak", ROOT / "layanan/nilai/app.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


nilai_mod = load_nilai_module()


def test_kontrak_nilai_valid_200():
    client = nilai_mod.app.test_client()
    resp = client.post("/nilai", json={"benar": 2, "total": 3})
    assert resp.status_code == 200
    body = resp.get_json()
    for field in ("skor", "benar", "total", "lulus", "versi"):
        assert field in body


def test_kontrak_nilai_payload_kosong_wajib_422():
    client = nilai_mod.app.test_client()
    resp = client.post("/nilai", json={})
    assert resp.status_code == 422


def test_kontrak_nilai_total_nol_wajib_422():
    client = nilai_mod.app.test_client()
    resp = client.post("/nilai", json={"benar": 0, "total": 0})
    assert resp.status_code == 422


def test_kontrak_nilai_benar_melebihi_total_wajib_422():
    client = nilai_mod.app.test_client()
    resp = client.post("/nilai", json={"benar": 5, "total": 3})
    assert resp.status_code == 422


def test_kontrak_nilai_tipe_salah_wajib_422():
    client = nilai_mod.app.test_client()
    resp = client.post("/nilai", json={"benar": "dua", "total": 3})
    assert resp.status_code == 422
