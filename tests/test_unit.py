import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


kuis_mod = load_module("kuis_app", "layanan/kuis/app.py")
nilai_mod = load_module("nilai_app", "layanan/nilai/app.py")


def test_kuis_health_dan_versi():
    client = kuis_mod.app.test_client()
    resp_health = client.get("/health")
    assert resp_health.status_code == 200
    assert resp_health.get_json()["status"] == "ok"

    resp_versi = client.get("/versi")
    assert resp_versi.status_code == 200
    assert "versi" in resp_versi.get_json()


def test_kuis_daftar_soal():
    client = kuis_mod.app.test_client()
    resp = client.get("/soal")
    assert resp.status_code == 200
    body = resp.get_json()
    assert len(body["soal"]) == 3
    for item in body["soal"]:
        assert "kunci" not in item


def test_nilai_hitung_skor():
    assert nilai_mod.hitung_skor(3, 3)["skor"] == 100.0
    assert nilai_mod.hitung_skor(3, 3)["lulus"] is True
    assert nilai_mod.hitung_skor(1, 3)["lulus"] is False


def test_kuis_kumpul_memanggil_nilai(monkeypatch):
    def fake_panggil(benar: int, total: int):
        return nilai_mod.hitung_skor(benar, total), 200

    monkeypatch.setattr(kuis_mod, "panggil_layanan_nilai", fake_panggil)
    client = kuis_mod.app.test_client()
    resp = client.post("/kumpul", json={"jawaban": {"1": "b", "2": "b", "3": "a"}})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["skor"] == 100.0
    assert body["lulus"] is True
