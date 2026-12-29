"""Pad-studiet: katalog, indbyggede lyde, upload, rettigheder og projekter."""
import io

import numpy as np
import soundfile as sf
from starlette.testclient import TestClient

H = {"X-Studio": "1"}


def wav_bytes(seconds=0.5, sr=44100, amp=0.5, freq=330.0):
    t = np.arange(int(seconds * sr)) / sr
    buf = io.BytesIO()
    sf.write(buf, (amp * np.sin(2 * np.pi * freq * t)).astype("float32"), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def as_profile(client, pid):
    c = TestClient(client.app, base_url="http://testserver")
    assert c.post(f"/api/profiles/{pid}/select", json={}, headers=H).status_code == 200
    return c


def mk(admin, name, kind):
    return admin.post("/api/admin/profiles", json={"name": name, "kind": kind}).json()["id"]


def test_catalog_builtin_and_access(admin, client):
    studio, kid, kar = mk(admin, "Sofie", "studio"), mk(admin, "Lea", "let"), mk(admin, "Karl", "karaoke")
    anon = TestClient(client.app, base_url="http://testserver")
    assert anon.get("/api/pads/catalog").status_code == 401
    assert as_profile(client, kar).get("/api/pads/catalog").status_code == 403
    for pid in (studio, kid):
        c = as_profile(client, pid)
        cat = c.get("/api/pads/catalog").json()
        assert len(cat["builtin"]) >= 50 and set(cat["kits"]) == {"A", "B", "C", "D"}
        assert len(cat["kits"]["A"]) == 16
    c = as_profile(client, studio)
    r = c.get("/api/pads/sound/b:ak_kick1.wav")
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    x, sr = sf.read(io.BytesIO(r.content))
    assert sr == 44100 and np.abs(x).max() > 0.05
    for key in ("el_kick", "el_snare", "mu_bum", "to_00"):
        y, _ = sf.read(io.BytesIO(c.get(f"/api/pads/sound/b:{key}.wav").content))
        assert len(y) > 100 and np.abs(y).max() > 0.01, key
    assert c.get("/api/pads/sound/b:findes_ikke.wav").status_code == 404
    assert c.get("/api/pads/sound/u:../../etc.wav").status_code == 404


def test_upload_validation_permissions_and_trash(admin, client):
    a, b = mk(admin, "Ane", "studio"), mk(admin, "Bo", "let")
    ca, cb = as_profile(client, a), as_profile(client, b)
    r = ca.post("/api/pads/sounds", headers=H, data={"name": "Mit klap", "kind": "lyd"}, files={"file": ("k.wav", wav_bytes(), "audio/wav")})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["id"].startswith("u:") and s["mine"] and 0.4 < s["dur"] < 0.6
    # fælles bibliotek: Bo kan se og hente den
    cat = cb.get("/api/pads/catalog").json()
    assert any(x["id"] == s["id"] and not x["mine"] for x in cat["sounds"])
    assert cb.get(f"/api/pads/sound/{s['id']}.wav").status_code == 200
    # men ikke ændre eller fjerne den
    assert cb.patch(f"/api/pads/sounds/{s['id'][2:]}", json={"name": "x"}, headers=H).status_code == 403
    assert cb.delete(f"/api/pads/sounds/{s['id'][2:]}", headers=H).status_code == 403
    assert ca.patch(f"/api/pads/sounds/{s['id'][2:]}", json={"name": "Nyt navn", "kind": "sample", "bpm": 90}, headers=H).json()["name"] == "Nyt navn"
    # ugyldige filer
    assert ca.post("/api/pads/sounds", headers=H, data={"kind": "lyd"}, files={"file": ("a.txt", b"hej verden " * 50, "text/plain")}).status_code == 400
    assert ca.post("/api/pads/sounds", headers=H, data={"kind": "lyd"}, files={"file": ("tom.wav", b"", "audio/wav")}).status_code == 400
    silent = io.BytesIO(); sf.write(silent, np.zeros(22050, dtype="float32"), 44100, format="WAV")
    assert ca.post("/api/pads/sounds", headers=H, data={"kind": "lyd"}, files={"file": ("s.wav", silent.getvalue(), "audio/wav")}).status_code == 400
    assert ca.post("/api/pads/sounds", headers=H, data={"kind": "kaos"}, files={"file": ("k.wav", wav_bytes(), "audio/wav")}).status_code == 400
    # for lange lyde klippes til grænsen
    long = ca.post("/api/pads/sounds", headers=H, data={"kind": "lyd"}, files={"file": ("l.wav", wav_bytes(25, sr=8000), "audio/wav")}).json()
    assert 19.5 < long["dur"] <= 20.1
    # papirkurv: væk for alle, men filen findes, og admin kan hente den tilbage
    assert ca.delete(f"/api/pads/sounds/{s['id'][2:]}", headers=H).status_code == 200
    assert not any(x["id"] == s["id"] for x in cb.get("/api/pads/catalog").json()["sounds"])
    st = admin.get("/api/admin/pads").json()
    assert st["trash"] == 1 and st["sounds"] == 1
    assert admin.post("/api/admin/pads/restore", headers=H).json()["restored"] == 1
    assert any(x["id"] == s["id"] for x in cb.get("/api/pads/catalog").json()["sounds"])


def test_pad_projects(admin, client):
    a, b = mk(admin, "Ida", "studio"), mk(admin, "Jon", "let")
    ca, cb = as_profile(client, a), as_profile(client, b)
    p = ca.post("/api/pads/projects", json={"name": "Mit første beat"}, headers=H).json()
    assert p["mine"] and len(p["data"]["banks"]["A"]) == 16 and p["data"]["patterns"][0]["grid"]["A0"]
    d = p["data"]
    d["bpm"] = 120
    d["patterns"][1]["grid"]["B3"] = [0, 4, 8]
    d["banks"]["D"][15] = {"sound": "b:el_clap", "name": "Klap", "vol": 1.2, "pitch": -3, "pan": 0.5, "mode": "loop", "sync": True}
    assert ca.put(f"/api/pads/projects/{p['id']}", json=d, headers=H).json()["bpm"] == 120
    assert cb.get(f"/api/pads/projects/{p['id']}").json()["data"]["banks"]["D"][15]["mode"] == "loop"
    assert cb.put(f"/api/pads/projects/{p['id']}", json=d, headers=H).status_code == 403
    assert cb.delete(f"/api/pads/projects/{p['id']}", headers=H).status_code == 403
    cp = cb.post(f"/api/pads/projects/{p['id']}/copy", headers=H).json()
    assert cp["mine"] and cp["name"].endswith("(kopi)") and cp["id"] != p["id"]
    assert len(ca.get("/api/pads/projects").json()["projects"]) == 2
    # ugyldigt indhold afvises
    bad = [{**d, "bpm": 999}, {**d, "banks": {"A": d["banks"]["A"][:5]}}, {**d, "patterns": [{"name": "x", "steps": 17, "grid": {}}]},
           {**d, "patterns": [{"name": "x", "steps": 16, "grid": {"Z9": [1]}}]}, {**d, "patterns": [{"name": "x", "steps": 16, "grid": {"A0": [99]}}]},
           {**d, "name": ""}]
    for body in bad:
        assert ca.put(f"/api/pads/projects/{p['id']}", json=body, headers=H).status_code == 422, body["name"]
    pad = {"sound": "../../x", "name": "", "vol": 1, "pitch": 0, "pan": 0, "mode": "one", "sync": False}
    d2 = {**d, "banks": {**d["banks"], "A": [pad] * 16}}
    assert ca.put(f"/api/pads/projects/{p['id']}", json=d2, headers=H).status_code == 422
    assert ca.delete(f"/api/pads/projects/{p['id']}", headers=H).status_code == 200
    assert ca.get(f"/api/pads/projects/{p['id']}").status_code == 404
    assert as_profile(client, mk(admin, "Kari", "karaoke")).get("/api/pads/projects").status_code == 403
