import time
from conftest import H


def upload_song(c, path, **form):
    with open(path, "rb") as f:
        return c.post("/api/admin/songs", files={"file": (path.name, f)}, data=form)


def wait_job(c, job, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = c.get(f"/api/jobs/{job['id']}").json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.3)
    raise AssertionError("job timeout")


def test_health_and_config(client):
    assert client.get("/api/health").json()["ok"] is True
    cfg = client.get("/api/config").json()
    assert {"none", "natural", "pop", "robot", "tpain", "alien"} <= {p["id"] for p in cfg["presets"]}
    assert len(cfg["presets"]) == 16 and len(cfg["music"]) == 10
    assert cfg["admin"] is False


def test_demo_song_created(client):
    songs = client.get("/api/songs").json()["songs"]
    assert any(s["demo"] for s in songs)


def test_security_headers_and_csrf(client):
    r = client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and "noindex" in r.headers["x-robots-tag"]
    bad = client.post("/api/admin/login", json={"username": "a", "password": "b"}, headers={"X-Studio": ""})
    assert bad.status_code == 403
    bad = client.post("/api/admin/login", json={"username": "a", "password": "b"}, headers={"Origin": "http://evil.example"})
    assert bad.status_code == 403


def test_login_wrong_and_ratelimit(client):
    for _ in range(5):
        assert client.post("/api/admin/login", json={"username": "admin", "password": "forkert"}).status_code == 401
    r = client.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
    assert r.status_code == 429


def test_admin_required(client):
    assert client.post("/api/admin/profiles", json={"name": "Emma"}).status_code == 401
    assert client.get("/api/admin/health").status_code == 401
    assert client.delete("/api/admin/songs/x").status_code == 401


def test_profiles_and_password_change(admin):
    p = admin.post("/api/admin/profiles", json={"name": "Emma"}).json()
    assert p["name"] == "Emma"
    assert [x["name"] for x in admin.get("/api/config").json()["profiles"]] == ["Emma"]
    assert admin.post("/api/admin/password", json={"old": "forkert", "new": "nyt-kodeord-123"}).status_code == 400
    assert admin.post("/api/admin/password", json={"old": "hemmeligt-kodeord", "new": "change-me"}).status_code == 400
    assert admin.post("/api/admin/password", json={"old": "hemmeligt-kodeord", "new": "nyt-kodeord-123"}).status_code == 200
    admin.post("/api/admin/logout")
    assert admin.post("/api/admin/login", json={"username": "admin", "password": "nyt-kodeord-123"}).status_code == 200


def test_song_import_rename_search(admin, media, cfg):
    s = upload_song(admin, media / "Test Artist - Jeg elsker København.wav").json()
    assert s["title"] == "Jeg elsker København" and s["artist"] == "Test Artist"
    assert s["key"]["label"] == "C dur"
    v = upload_song(admin, media / "Video Sang.mp4").json()
    assert v["has_video"] is True
    # søgning: accentforladende og flere ord
    assert [x["id"] for x in admin.get("/api/songs", params={"q": "kobenhavn"}).json()["songs"]] == [s["id"]]
    assert [x["id"] for x in admin.get("/api/songs", params={"q": "ELSKER artist"}).json()["songs"]] == [s["id"]]
    assert admin.get("/api/songs", params={"letter": "V"}).json()["songs"][0]["id"] == v["id"]
    # omdøb: filen på disken følger med
    r = admin.patch(f"/api/admin/songs/{s['id']}", json={"title": "Min nye titel", "artist": "Ny Artist", "tonic": 9, "mode": "minor"})
    assert r.status_code == 200
    d = cfg.samples / s["id"]
    assert (d / "Ny Artist - Min nye titel.wav").exists()
    assert not (d / "Test Artist - Jeg elsker København.wav").exists()
    assert r.json()["key"]["label"] == "A mol"
    # medie med Range
    rr = admin.get(f"/api/songs/{v['id']}/media", headers={"Range": "bytes=0-99"})
    assert rr.status_code == 206 and len(rr.content) == 100
    assert admin.post("/api/admin/songs", files={"file": ("ond.exe", b"MZ")}).status_code == 400
    assert admin.post("/api/admin/songs", files={"file": ("tom.mp3", b"ikke lyd")}).status_code == 400


def test_import_folder_scan(admin, media, cfg):
    import shutil
    shutil.copy(media / "Video Sang.mp4", cfg.import_dir / "Band - Fra mappen.mp4")
    (cfg.import_dir / "tekst.txt").write_text("ignoreres")
    j = wait_job(admin, admin.post("/api/admin/import/scan").json())
    assert j["status"] == "done" and j["result"]["added"] == 1
    assert (cfg.import_dir / "Band - Fra mappen.mp4").exists()  # original røres ikke
    j2 = wait_job(admin, admin.post("/api/admin/import/scan").json())
    assert j2["result"]["added"] == 0


def test_full_flow_record_render_export_permissions(admin, media, cfg):
    emma = admin.post("/api/admin/profiles", json={"name": "Emma"}).json()
    ida = admin.post("/api/admin/profiles", json={"name": "Ida"}).json()
    song = admin.get("/api/songs").json()["songs"][0]
    admin.post("/api/admin/logout")
    # uden profil kan man ikke lave en sang
    assert admin.post("/api/projects", json={"song_id": song["id"]}).status_code == 400
    pr = admin.post("/api/projects", json={"song_id": song["id"]}, headers={**H, "X-Profile": emma["id"]}).json()
    pid = pr["id"]
    with open(media / "take.wav", "rb") as f:
        t = admin.post(f"/api/projects/{pid}/takes", files={"file": ("take.wav", f)}, data={"pre_roll_ms": "100", "latency_ms": "100", "mic": "Test"}, headers={**H, "X-Profile": emma["id"]})
    assert t.status_code == 200, t.text
    # Ida må ikke røre Emmas sang
    ida_h = {**H, "X-Profile": ida["id"]}
    assert admin.post(f"/api/projects/{pid}/render", json={"preset": "tpain"}, headers=ida_h).status_code == 403
    assert admin.delete(f"/api/projects/{pid}", headers=ida_h).status_code == 403
    # ...men må gerne se og lytte
    assert admin.get(f"/api/projects/{pid}").status_code == 401  # uden profil
    assert admin.get(f"/api/projects/{pid}", headers={"X-Profile": ida["id"]}).status_code == 200
    emma_h = {**H, "X-Profile": emma["id"]}
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": "tpain"}, headers=emma_h).json())
    assert j["status"] == "done", j
    import soundfile as sf, io
    w = admin.get(f"/api/projects/{pid}/mix.wav", headers=ida_h)
    data, sr = sf.read(io.BytesIO(w.content))
    assert sr == 44100 and data.shape[1] == 2 and abs(len(data) / sr - song["duration"]) < 1.0
    assert admin.get(f"/api/projects/{pid}/mix.mp3", headers=ida_h).headers["content-type"] == "audio/mpeg"
    # ny stemme genbruger cache for samme indstilling (hurtigt) og ændrer status
    t0 = time.time()
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": "tpain"}, headers=emma_h).json())
    assert j["status"] == "done" and time.time() - t0 < 6
    saved = admin.post(f"/api/projects/{pid}/save", data={"title": "Emmas sang"}, headers=emma_h).json()
    assert saved["saved"] and saved["title"] == "Emmas sang" and saved["status"] == "ready"
    exp = cfg.exports / "Emma" / "Emmas sang"
    assert (exp / "Færdig sang.wav").exists() and (exp / "Færdig sang.mp3").exists() and (exp / "Stemme 1 (rå).wav").exists() and (exp / "Stemme 1 (med effekt).wav").exists()
    z = admin.get(f"/api/projects/{pid}/export.zip", headers=ida_h)
    assert z.status_code == 200 and z.content[:2] == b"PK"
    # sange der bruges kan ikke slettes
    admin.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
    assert admin.delete(f"/api/admin/songs/{song['id']}").status_code == 409
    assert admin.delete(f"/api/admin/profiles/{emma['id']}").status_code == 409
    assert admin.delete(f"/api/projects/{pid}").status_code == 200  # admin må
    assert admin.delete(f"/api/admin/profiles/{emma['id']}").status_code == 200


def test_health_admin_and_log(admin):
    h = admin.get("/api/admin/health").json()
    assert h["disk"]["free"] > 0 and h["ffmpeg"] and h["counts"]["songs"] >= 1
    log = admin.get("/api/admin/log").json()["log"]
    assert log and "ip" in log[0] and "password" not in str(log)


def test_take_offset_alignment(admin, cfg):
    """En stemme optaget med 300 ms forsinkelse skal ligge på samme sted som musikken efter rendering."""
    import numpy as np, soundfile as sf, io
    from studio import audio
    from synth import voice
    p = admin.post("/api/admin/profiles", json={"name": "Test"}).json()
    song = [s for s in admin.get("/api/songs").json()["songs"] if s["demo"]][0]
    H2 = {**H, "X-Profile": p["id"]}
    pid = admin.post("/api/projects", json={"song_id": song["id"]}, headers=H2).json()["id"]
    fs = 48000
    y = voice([60, 62, 64, 65], 1.0, fs, detune_cents=[0, 0, 0, 0], vib_cents=0)
    lag_ms = 300
    take = np.concatenate([np.zeros(int(fs * lag_ms / 1000), np.float32), y])
    buf = io.BytesIO(); sf.write(buf, take, fs, format="WAV", subtype="PCM_16"); buf.seek(0)
    r = admin.post(f"/api/projects/{pid}/takes", files={"file": ("t.wav", buf)}, data={"pre_roll_ms": "200", "latency_ms": "100"}, headers=H2)
    assert r.status_code == 200
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": "none"}, headers=H2).json())
    assert j["status"] == "done", j
    fx = sorted((cfg.recordings / pid / "fx").glob("*.wav"))[0]
    out, sr = sf.read(str(fx))
    out = out if out.ndim == 1 else out.mean(1)
    onset = int(np.argmax(np.abs(out) > 0.02 * np.max(np.abs(out))))
    assert onset / sr * 1000 < 60, f"stemmen starter {onset / sr * 1000:.0f} ms inde, burde starte næsten straks"


def test_import_skips_fragments_and_fresh_files(cfg, media):
    import dataclasses, shutil, os, time as t
    from fastapi.testclient import TestClient
    from studio import main
    c2 = dataclasses.replace(cfg, import_min_age_s=90)
    app = main.create_app(c2)
    with TestClient(app, base_url="http://testserver") as c:
        c.headers.update(H)
        c.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
        old = t.time() - 600
        for name in ("Band - Klar.mp4", "Band - Ny.mp4", "Band - Halv.f137.mp4"):
            p = c2.import_dir / name
            shutil.copy(media / "Video Sang.mp4", p)
        for name in ("Band - Klar.mp4", "Band - Halv.f137.mp4"):
            os.utime(c2.import_dir / name, (old, old))
        j = wait_job(c, c.post("/api/admin/import/scan").json())
        assert j["status"] == "done" and j["result"]["added"] == 1 and j["result"]["found"] == 1


def test_all_presets_and_music_render(admin, cfg):
    """Alle stemmer og musikvalg skal kunne laves, og toneart-skift må ikke flytte musikken i tid."""
    import numpy as np, soundfile as sf, io
    from synth import voice
    from studio import presets, music
    p = admin.post("/api/admin/profiles", json={"name": "Alle"}).json()
    song = [s for s in admin.get("/api/songs").json()["songs"] if s["demo"]][0]
    H2 = {**H, "X-Profile": p["id"]}
    pid = admin.post("/api/projects", json={"song_id": song["id"]}, headers=H2).json()["id"]
    fs = 48000
    y = voice([60, 62, 64, 67], 0.7, fs)
    buf = io.BytesIO(); sf.write(buf, y, fs, format="WAV", subtype="PCM_16"); buf.seek(0)
    assert admin.post(f"/api/projects/{pid}/takes", files={"file": ("t.wav", buf)}, data={"pre_roll_ms": "0", "latency_ms": "0"}, headers=H2).status_code == 200
    for preset in presets.PRESETS:
        j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": preset}, headers=H2).json())
        assert j["status"] == "done", (preset, j)
        data, sr = sf.read(io.BytesIO(admin.get(f"/api/projects/{pid}/mix.wav").content))
        assert data.shape[1] == 2 and np.isfinite(data).all() and 0.01 < np.max(np.abs(data)) <= 0.98, preset
    for mid in music.MUSIC:
        j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": "pop", "music": mid}, headers=H2).json())
        assert j["status"] == "done", (mid, j)
        data, sr = sf.read(io.BytesIO(admin.get(f"/api/projects/{pid}/mix.wav").content))
        assert abs(len(data) / sr - song["duration"]) < 1.0, (mid, len(data) / sr)
    assert admin.post(f"/api/projects/{pid}/render", json={"preset": "pop", "music": "findes-ikke"}, headers=H2).status_code == 400
    assert admin.get(f"/api/projects/{pid}", headers=H2).json()["music"] == "op"


def test_original_vocal_reduced(admin, cfg, tmp_path):
    """Musikvideo med sangstemme: 'daempet' fjerner midten (stemmen), beholder siderne og kan mixes. Mono afvises."""
    import numpy as np, soundfile as sf, io
    sr = 44100
    tt = np.arange(sr * 6) / sr
    centre = 0.4 * np.sin(2 * np.pi * 440 * tt)
    side = 0.3 * np.sin(2 * np.pi * 1200 * tt)
    st = np.stack([centre + side, centre - side], axis=1).astype("float32")
    f = tmp_path / "Band - Sang.wav"; sf.write(str(f), st, sr)
    song = admin.post("/api/admin/songs", files={"file": ("Band - Sang.wav", f.read_bytes(), "audio/wav")}, headers=H).json()
    mono = tmp_path / "Mono - Sang.wav"; sf.write(str(mono), np.stack([centre, centre], axis=1).astype("float32"), sr)
    msong = admin.post("/api/admin/songs", files={"file": ("Mono - Sang.wav", mono.read_bytes(), "audio/wav")}, headers=H).json()
    r = admin.get(f"/api/songs/{song['id']}/audio?vocal=off")
    assert r.status_code == 200
    y, _ = sf.read(io.BytesIO(r.content))
    def band(x, hz):
        sp = np.abs(np.fft.rfft(x)); fr = np.fft.rfftfreq(len(x), 1 / sr)
        return sp[np.argmin(np.abs(fr - hz))]
    mid = y.mean(axis=1); sd = (y[:, 0] - y[:, 1]) / 2
    assert band(mid, 440) < 0.05 * band(centre, 440), "midten (sangstemmen) burde være dæmpet"
    assert band(sd, 1200) > 0.5 * band(side, 1200), "siderne (musikken) burde være bevaret"
    assert admin.get(f"/api/songs/{msong['id']}/audio?vocal=off").status_code == 400
    p = admin.post("/api/admin/profiles", json={"name": "Orig"}).json()
    H2 = {**H, "X-Profile": p["id"]}
    pr = admin.post("/api/projects", json={"song_id": song["id"], "original": "daempet"}, headers=H2).json()
    assert pr["original"] == "daempet"
    from synth import voice
    buf = io.BytesIO(); sf.write(buf, voice([60, 62, 64], 0.7, 48000), 48000, format="WAV", subtype="PCM_16"); buf.seek(0)
    assert admin.post(f"/api/projects/{pr['id']}/takes", files={"file": ("t.wav", buf)}, data={"pre_roll_ms": "0", "latency_ms": "0"}, headers=H2).status_code == 200
    j = wait_job(admin, admin.post(f"/api/projects/{pr['id']}/render", json={"preset": "none", "music": "stor_sal"}, headers=H2).json())
    assert j["status"] == "done", j


def test_beat_for_vocal(admin, cfg):
    """Optag en stemme uden sang, få beat-forslag i den rigtige toneart, hør dem, vælg et, og lav effekt oven på."""
    import numpy as np, soundfile as sf, io
    from synth import voice
    p = admin.post("/api/admin/profiles", json={"name": "Beat"}).json()
    H2 = {**H, "X-Profile": p["id"]}
    c = admin.get("/api/beat/click.wav?bpm=100")
    assert c.status_code == 200 and len(c.content) > 1_000_000
    pr = admin.post("/api/beats", json={"bpm": 100}, headers=H2).json()
    pid = pr["id"]
    fs = 48000
    bar = 4 * 60 / 100
    notes = [62, 64, 66, 62, 69, 67, 66, 64] * 3        # D-dur
    y = np.concatenate([np.zeros(int(bar * fs), np.float32), voice(notes, 0.5, fs)])
    buf = io.BytesIO(); sf.write(buf, y, fs, format="WAV", subtype="PCM_16"); buf.seek(0)
    assert admin.post(f"/api/projects/{pid}/takes", files={"file": ("t.wav", buf)}, data={"pre_roll_ms": "0", "latency_ms": "0"}, headers=H2).status_code == 200
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/beat/analyze", headers=H2).json())
    assert j["status"] == "done", j
    b = admin.get(f"/api/projects/{pid}").json()["beat"]
    assert b["key_label"].startswith("D") and len(b["options"]) == 9 and b["bpm"] == 100, b
    assert all("prog" not in o for o in b["options"])
    r = admin.get(f"/api/projects/{pid}/beat/dance/preview.wav")
    assert r.status_code == 200
    d, sr = sf.read(io.BytesIO(r.content))
    assert d.ndim == 2 and np.isfinite(d).all() and d.shape[0] / sr > 15
    assert admin.post(f"/api/projects/{pid}/beat/ukendt/choose", headers=H2).status_code == 404
    # instrumentvalg: eget mix, andet end standard, og mindst ét instrument
    cf = admin.get("/api/config").json()
    assert {i["id"] for i in cf["instruments"]} >= {"trommer", "flere_trommer", "elbas", "elguitar", "guitar", "dakkebas", "beatbox"}
    r1 = admin.get(f"/api/projects/{pid}/beat/rock/preview.wav?inst=trommer,flere_trommer,elbas,elguitar,guitar")
    assert r1.status_code == 200 and r1.content != admin.get(f"/api/projects/{pid}/beat/rock/preview.wav").content
    assert admin.get(f"/api/projects/{pid}/beat/rock/preview.wav?inst=ugyldig").status_code == 400
    assert [o["id"] for o in b["options"]][-1] == "dakkedak"
    r2 = admin.get(f"/api/projects/{pid}/beat/dakkedak/preview.wav?inst=trommer,dakkebas,beatbox")
    assert r2.status_code == 200 and len(r2.content) > 10000
    ch = admin.post(f"/api/projects/{pid}/beat/ballade/choose?inst=guitar,elbas", headers=H2).json()
    assert ch["song_id"] and ch["beat"]["chosen"] == "ballade" and ch["beat"]["inst"] == ["elbas", "guitar"]
    assert "almindelig guitar" in ch["title"].lower() and "elektrisk bas" in ch["title"].lower()
    songs = admin.get("/api/songs").json()["songs"]
    s = next(s for s in songs if s["id"] == ch["song_id"])
    assert s["key"]["label"].startswith("D") and "Ballade" in s["title"]
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": "pop", "music": "bas"}, headers=H2).json())
    assert j["status"] == "done", j
    assert admin.get(f"/api/projects/{pid}/mix.mp3").status_code == 200


def test_folders_genres_sort_search(admin, tmp_path):
    import numpy as np, soundfile as sf
    names = [("Metallica - One.wav", "Metal"), ("Abba - Dancing Queen.wav", "Disco"), ("Zorro - Tango.wav", "Pop")]
    ids = {}
    for n, g in names:
        f = tmp_path / n
        sf.write(str(f), (0.2 * np.sin(2 * np.pi * 330 * np.arange(44100 * 4) / 44100)).astype("float32"), 44100)
        s = admin.post("/api/admin/songs", files={"file": (n, f.read_bytes(), "audio/wav")}, headers=H).json()
        assert admin.patch(f"/api/admin/songs/{s['id']}", json={"genre": g}, headers=H).status_code == 200
        ids[n.split(" - ")[0]] = s["id"]
    assert admin.patch(f"/api/admin/songs/{ids['Abba']}", json={"genre": "Findes ikke"}, headers=H).status_code == 400
    r = admin.get("/api/songs?sort=artist").json()
    arts = [s["artist"] for s in r["songs"] if s["artist"]]
    assert arts[0] == "Abba" and arts.index("Metallica") < arts.index("Zorro")
    assert {"A", "M", "Z"} <= set(r["letters"]) and set(r["letters"]) != set(admin.get("/api/songs?sort=title").json()["letters"])
    assert [s["artist"] for s in admin.get("/api/songs?sort=artist&letter=M").json()["songs"]] == ["Metallica"]
    g = admin.get("/api/songs?sort=genre").json()
    assert {x["name"] for x in g["genres"]} >= {"Metal", "Disco", "Pop"}
    assert [s["artist"] for s in admin.get("/api/songs?genre=Metal").json()["songs"]] == ["Metallica"]
    assert [s["artist"] for s in admin.get("/api/songs?q=disco").json()["songs"]] == ["Abba"]   # søg på genre
    p = admin.post("/api/admin/profiles", json={"name": "Mappe"}).json()
    HP = {**H, "X-Profile": p["id"]}
    f = admin.post("/api/folders", json={"name": "Fest"}).json()                       # admin kan lave mapper
    assert admin.post("/api/folders", json={"name": "fest"}).status_code == 409
    assert admin.put(f"/api/songs/{ids['Abba']}/folders", json={"folders": [f["id"], "ukendt"]}).json()["folders"] == [f["id"]]
    assert [s["artist"] for s in admin.get(f"/api/songs?folder={f['id']}").json()["songs"]] == ["Abba"]
    assert [x["count"] for x in admin.get("/api/songs").json()["folders"] if x["id"] == f["id"]] == [1]
    admin.post("/api/admin/logout")
    # profiler kan se og filtrere på mapper, men ikke lave eller ændre dem
    assert [s["artist"] for s in admin.get(f"/api/songs?folder={f['id']}", headers=HP).json()["songs"]] == ["Abba"]
    assert admin.post("/api/folders", json={"name": "Min"}, headers=HP).status_code == 401
    assert admin.patch(f"/api/folders/{f['id']}", json={"name": "X"}, headers=HP).status_code == 401
    assert admin.delete(f"/api/folders/{f['id']}", headers=HP).status_code == 401
    assert admin.put(f"/api/songs/{ids['Abba']}/folders", json={"folders": []}, headers=HP).status_code == 401
    admin.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
    assert admin.patch(f"/api/folders/{f['id']}", json={"name": "Fødselsdag"}).status_code == 200
    assert admin.delete(f"/api/folders/{f['id']}").status_code == 200
    assert admin.get(f"/api/songs/{ids['Abba']}").json()["folders"] == []


def test_csv_export_and_bulk_update(admin, tmp_path):
    import numpy as np, soundfile as sf, io, csv as _csv
    ids = {}
    for n in ["Abba - Waterloo.wav", "Queen - Radio Ga Ga.wav"]:
        f = tmp_path / n
        sf.write(str(f), (0.2 * np.sin(2 * np.pi * 330 * np.arange(44100 * 4) / 44100)).astype("float32"), 44100)
        s = admin.post("/api/admin/songs", files={"file": (n, f.read_bytes(), "audio/wav")}, headers=H).json()
        ids[n.split(" - ")[0]] = s["id"]
    r = admin.get("/api/admin/songs.csv")
    assert r.status_code == 200 and r.content.startswith(b"\xef\xbb\xbf") and "attachment" in r.headers["content-disposition"]
    rows = list(_csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][:7] == ["tag", "titel", "kunstner", "genre", "type", "mappe", "toneart"]
    by_tag = {x[0]: x for x in rows[1:]}
    assert ids["Abba"] in by_tag and by_tag[ids["Abba"]][2] == "Abba"
    # ret i filen (som Excel ville gøre det, med ø/æ og cp1252)
    out = io.StringIO(); w = _csv.writer(out, delimiter=";", lineterminator="\r\n"); w.writerow(rows[0])
    for x in rows[1:]:
        if x[0] == ids["Abba"]:
            x[1], x[3], x[4], x[5], x[6], x[7] = "Waterloo (Fødselsdag)", "Pop", "cover", "Fest|Klassikere", "D", "dur"
        if x[0] == ids["Queen"]:
            x[3] = "Findes ikke"
        w.writerow(x)
    w.writerow(["ukendt123", "x", "", "", "", "", "", "", ""])
    raw = out.getvalue().encode("cp1252")
    prev = admin.post("/api/admin/songs/csv?apply=0", files={"file": ("sange.csv", raw)}).json()
    assert not prev["applied"] and prev["changed"] == 1 and len(prev["errors"]) == 2, prev
    assert prev["new_folders"] == ["Fest", "Klassikere"] and prev["matched_by"] == "tag"
    assert admin.get(f"/api/songs/{ids['Abba']}").json()["genre"] == ""     # forhåndsvisning ændrer ingenting
    res = admin.post("/api/admin/songs/csv?apply=1", files={"file": ("sange.csv", raw)}).json()
    assert res["applied"] and res["updated"] == 1
    s = admin.get(f"/api/songs/{ids['Abba']}").json()
    assert s["title"] == "Waterloo (Fødselsdag)" and s["genre"] == "Pop" and s["type"] == "Cover" and s["key"]["label"].startswith("D") and len(s["folders"]) == 2
    assert admin.get(f"/api/songs/{ids['Queen']}").json()["genre"] == ""
    again = admin.post("/api/admin/songs/csv?apply=0", files={"file": ("sange.csv", raw)}).json()
    assert again["changed"] == 0                                              # samme fil igen giver ingen ændringer
    assert admin.post("/api/admin/songs/csv?apply=0", files={"file": ("x.csv", b"navn;x\r\n1;2\r\n")}).status_code == 400
    admin.post("/api/admin/logout")
    assert admin.get("/api/admin/songs.csv").status_code == 401


def test_type_tag_filter_and_title_match(admin, tmp_path):
    """Type (Karaoke, Original, Cover, Lyrics): gættes af filnavnet, filtreres, og CSV uden tag matcher på titel (kolonnen Mappe)."""
    import numpy as np, soundfile as sf, io
    ids = {}
    for n in ["Bono - I Still Haven't Found (Sing 2).wav", "Vi vil ha frikvarter (karaoke).wav", "Lyrics - Noget Nyt (lyrics).wav"]:
        f = tmp_path / n
        sf.write(str(f), (0.2 * np.sin(2 * np.pi * 330 * np.arange(44100 * 4) / 44100)).astype("float32"), 44100)
        ids[n] = admin.post("/api/admin/songs", files={"file": (n, f.read_bytes(), "audio/wav")}, headers=H).json()
    kar = [s for s in admin.get("/api/songs").json()["songs"] if s["type"] == "Karaoke"]
    assert len(kar) == 1 and "frikvarter" in kar[0]["title"]
    assert [s["type"] for s in admin.get("/api/songs?type=Lyrics").json()["songs"]] == ["Lyrics"]
    r = admin.get("/api/songs").json()
    assert {x["name"] for x in r["types"]} >= {"Karaoke", "Lyrics", "-"}
    assert admin.patch(f"/api/admin/songs/{kar[0]['id']}", json={"type": "Findes ikke"}, headers=H).status_code == 400
    title0 = ids["Bono - I Still Haven't Found (Sing 2).wav"]["title"]
    csv_txt = f"Titel;Kunstner;Genre;Foreslået mappe;Type\r\n{title0};Bono (Sing 2);Rock;Film & Disney;Original\r\nVi vil ha frikvarter (karaoke);;Dansk;Dansk;Karaoke\r\nFindes ikke;;;;\r\n"
    prev = admin.post("/api/admin/songs/csv?apply=0", files={"file": ("x.csv", csv_txt.encode("cp1252"))}).json()
    assert prev["matched_by"] == "titel" and prev["changed"] == 2 and len(prev["errors"]) == 1, prev
    res = admin.post("/api/admin/songs/csv?apply=1", files={"file": ("x.csv", csv_txt.encode("cp1252"))}).json()
    assert res["updated"] == 2
    bono_id = ids["Bono - I Still Haven't Found (Sing 2).wav"]["id"]
    s = admin.get(f"/api/songs/{bono_id}").json()
    assert s["type"] == "Original" and s["genre"] == "Rock" and s["artist"] == "Bono (Sing 2)" and len(s["folders"]) == 1
    ty = [s["type"] for s in admin.get("/api/songs?sort=type").json()["songs"]]
    assert ty.index("Karaoke") < ty.index("Original") and ty[-1] in ("", "Lyrics")   # Karaoke, Original, Cover, Lyrics, uden type sidst


def test_karaoke_profile_cannot_record(admin):
    k = admin.post("/api/admin/profiles", json={"name": "Karla", "karaoke": True}).json()
    n = admin.post("/api/admin/profiles", json={"name": "Normal"}).json()
    assert k["karaoke"] is True and n["karaoke"] is False
    prof = {x["name"]: x for x in admin.get("/api/config").json()["profiles"]}
    assert prof["Karla"]["karaoke"] is True and prof["Normal"]["karaoke"] is False
    song = admin.get("/api/songs").json()["songs"][0]
    HK = {**H, "X-Profile": k["id"]}
    assert admin.post("/api/projects", json={"song_id": song["id"]}, headers=HK).status_code == 403
    assert admin.post("/api/beats", json={}, headers=HK).status_code in (403, 422)
    assert admin.get(f"/api/songs/{song['id']}", headers=HK).status_code == 200
    # omdøb bevarer karaoke; admin kan slå det fra
    assert admin.patch(f"/api/admin/profiles/{k['id']}", json={"name": "Karla 2"}).json()["karaoke"] is True
    assert admin.patch(f"/api/admin/profiles/{k['id']}", json={"name": "Karla 2", "karaoke": False}).json()["karaoke"] is False
    assert admin.post("/api/projects", json={"song_id": song["id"]}, headers=HK).status_code == 200


def test_metube_cleanup_only_deletes_imported_old_files(media, cfg, monkeypatch):
    import dataclasses, os, shutil
    from fastapi.testclient import TestClient
    from studio import main
    c2 = dataclasses.replace(cfg, import_cleanup_hours=24, session_hours=100)
    with TestClient(main.create_app(c2), base_url="http://testserver") as c:
        c.headers.update(H)
        c.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
        mdir = c2.import_dir / "metube"
        mdir.mkdir(parents=True, exist_ok=True)
        old, young, other = mdir / "Gammel - Sang.mp4", mdir / "Ung - Sang.mp4", c2.import_dir / "Uden for - Sang.mp4"
        for f in (old, young, other):
            shutil.copy(media / "Video Sang.mp4", f)
        past = time.time() - 3 * 86400
        os.utime(old, (past, past))
        os.utime(other, (past, past))
        (mdir / "ny.mp4.part").write_text("x")
        assert c.post("/api/admin/import/cleanup").json()["deleted"] == 0  # intet er hentet ind endnu
        assert old.exists()
        j = wait_job(c, c.post("/api/admin/import/scan").json())
        assert j["result"]["added"] >= 2
        assert c.post("/api/admin/import/cleanup").json()["deleted"] == 0  # for nye (ctime), selv om mtime er gammel
        assert old.exists() and young.exists()
        real = time.time
        monkeypatch.setattr(time, "time", lambda: real() + 25 * 3600)
        r = c.post("/api/admin/import/cleanup").json()
        monkeypatch.setattr(time, "time", real)
        assert r["deleted"] == 2 and not old.exists() and not young.exists()
        assert other.exists() and (mdir / "ny.mp4.part").exists()
        h = c.get("/api/admin/health").json()
        assert h["cleanup"]["hours"] == 24 and h["cleanup"]["deleted"] == 2
        # slået fra: intet slettes
    with TestClient(main.create_app(cfg), base_url="http://testserver") as c:
        c.headers.update(H)
        c.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
        assert c.post("/api/admin/import/cleanup").json()["enabled"] is False


def test_backup_now_changelog_and_version_sync(admin, cfg):
    from pathlib import Path
    assert admin.post("/api/admin/backup/now").status_code == 200
    assert (cfg.state / "backup.now").exists()
    assert admin.get("/api/admin/health").json()["backup_pending"] is True
    r = admin.get("/api/admin/changelog").json()
    ver = r["version"]
    assert f"## {ver}" in r["text"]
    root = Path(__file__).resolve().parents[2]
    if (root / "CHANGELOG.md").exists():
        assert (root / "CHANGELOG.md").read_text() == r["text"]
        assert (root / "VERSION").read_text().strip() == ver
    admin.post("/api/admin/logout")
    assert admin.post("/api/admin/backup/now").status_code == 401
    assert admin.get("/api/admin/changelog").status_code == 401


def test_facet_counts_follow_other_filters(admin, tmp_path):
    ids = {}
    for name, g, t in [("A - Et.wav", "Pop", "Original"), ("B - To.wav", "Pop", "Karaoke"), ("C - Tre.wav", "Rock", "Original"), ("D - Fire.wav", "Musical", "Original")]:
        import numpy as np, soundfile as sf
        p = tmp_path / name
        sf.write(p, (np.sin(2 * np.pi * 330 * np.arange(44100 * 4) / 44100) * 0.1).astype("float32"), 44100)
        sid = upload_song(admin, p).json()["id"]
        admin.patch(f"/api/admin/songs/{sid}", json={"genre": g, "type": t})
        ids[g + t] = sid
    f = admin.post("/api/folders", json={"name": "Mix"}).json()
    admin.put(f"/api/songs/{ids['PopKaraoke']}/folders", json={"folders": [f["id"]]})
    r = admin.get("/api/songs?genre=Pop").json()
    assert {x["name"]: x["count"] for x in r["types"]}["Original"] == 1 and {x["name"]: x["count"] for x in r["types"]}["Karaoke"] == 1
    g = {x["name"]: x["count"] for x in r["genres"]}
    assert g["Pop"] == 2 and g["Rock"] == 1 and g["Musical"] == 1  # genretal følger typen, ikke genren
    r = admin.get("/api/songs?type=Original").json()
    g = {x["name"]: x["count"] for x in r["genres"]}
    assert g["Pop"] == 1 and g["Rock"] == 1 and g["Musical"] == 1
    r = admin.get("/api/songs?genre=Rock&type=Original").json()
    assert {x["name"]: x["count"] for x in r["genres"]}["Musical"] == 1 and {x["name"]: x["count"] for x in r["types"]}["Karaoke"] == 0
    assert r["letters"] == ["T"] and [x["count"] for x in r["folders"] if x["id"] == f["id"]] == [0]
    r = admin.get("/api/songs?genre=Pop&type=Karaoke").json()
    assert [x["count"] for x in r["folders"] if x["id"] == f["id"]] == [1]


def test_pin_and_profile_cookie(admin, client):
    a = admin.post("/api/admin/profiles", json={"name": "Anna", "pin": "1234"}).json()
    assert a["locked"] is True and "pin" not in a
    assert admin.post("/api/admin/profiles", json={"name": "Bo", "pin": "12"}).status_code == 400
    # forkert og rigtig PIN (ny klient uden admin-cookie)
    from starlette.testclient import TestClient
    c = TestClient(client.app, base_url="http://testserver")
    assert c.post(f"/api/profiles/{a['id']}/select", json={"pin": "0000"}, headers=H).status_code == 403
    # header alene må ikke bruge en låst profil
    assert c.get("/api/projects", headers={"X-Profile": a["id"]}).status_code == 401
    assert c.post(f"/api/profiles/{a['id']}/select", json={"pin": "1234"}, headers=H).status_code == 200
    assert c.get("/api/projects", headers={"X-Profile": a["id"]}).status_code == 200
    assert c.get("/api/me").json()["profile"]["id"] == a["id"]
    for _ in range(6):
        c2 = TestClient(client.app, base_url="http://testserver")
        r = c2.post(f"/api/profiles/{a['id']}/select", json={"pin": "9999"}, headers=H)
    assert r.status_code == 429
    # admin kan fjerne PIN
    assert admin.patch(f"/api/admin/profiles/{a['id']}", json={"name": "Anna", "pin": ""}).json()["locked"] is False


def test_permission_matrix(admin, media):
    """Automatisk tjek: hvem må kalde hvad (ingen, barn A, barn B, karaoke, admin)."""
    from starlette.testclient import TestClient
    song = upload_song(admin, media / "Test Artist - Jeg elsker København.wav").json()
    a = admin.post("/api/admin/profiles", json={"name": "A"}).json()
    b = admin.post("/api/admin/profiles", json={"name": "B"}).json()
    k = admin.post("/api/admin/profiles", json={"name": "K", "kind": "karaoke"}).json()
    pid = admin.post("/api/projects", json={"song_id": song["id"]}, headers={"X-Profile": a["id"]}).json()["id"]
    app = admin.app

    def who(name):
        c = TestClient(app, base_url="http://testserver")
        c.headers.update(H)
        if name == "admin":
            c.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
        elif name != "none":
            c.headers["X-Profile"] = {"a": a, "b": b, "k": k}[name]["id"]
        return c

    # (metode, sti, {rolle: forventet statuskode})
    reads = [f"/api/projects/{pid}", "/api/projects", f"/api/projects/{pid}/mix.wav", f"/api/projects/{pid}/mix.mp3", f"/api/projects/{pid}/export.zip"]
    for path in reads:
        assert who("none").get(path).status_code == 401, path
        for r in ("a", "b", "k", "admin"):
            assert who(r).get(path).status_code in (200, 404, 409), (r, path)  # 404/409: intet mix endnu
    # skrivning: kun ejer og admin
    for r, ok in (("none", False), ("b", False), ("a", True), ("admin", True)):
        code = who(r).patch(f"/api/projects/{pid}", json={"title": "x"}).status_code
        assert (code == 200) == ok, (r, code)
    # admin-endpoints afvises for alle uden admin
    for path in ("/api/admin/health", "/api/admin/songs", "/api/admin/changelog"):
        for r in ("none", "a", "k"):
            assert who(r).get(path).status_code == 401, (r, path)
    # karaokeprofil kan ikke oprette optagelser
    assert who("k").post("/api/projects", json={"song_id": song["id"]}).status_code == 403


def _mk(admin, media):
    song = upload_song(admin, media / "Test Artist - Jeg elsker København.wav").json()
    a = admin.post("/api/admin/profiles", json={"name": "Emma", "kind": "let"}).json()
    b = admin.post("/api/admin/profiles", json={"name": "Ida"}).json()
    return song, a, b


def test_favs_recent_cover_gift_fork_versions_stems(admin, media):
    import io, zipfile
    song, a, b = _mk(admin, media)
    ha, hb = {"X-Profile": a["id"]}, {"X-Profile": b["id"]}
    assert a["kind"] == "let"
    # favoritter og seneste
    assert admin.post(f"/api/my/fav/{song['id']}", headers=ha).json()["favs"] == [song["id"]]
    assert admin.get("/api/my/songs", headers=hb).json()["favs"] == []
    cv = admin.get(f"/api/songs/{song['id']}/cover.svg")
    assert cv.status_code == 200 and cv.headers["content-type"].startswith("image/svg") and "<svg" in cv.text and "gradient" not in cv.text
    pid = admin.post("/api/projects", json={"song_id": song["id"]}, headers=ha).json()["id"]
    assert admin.get("/api/my/songs", headers=ha).json()["recent"][0] == song["id"]
    with open(media / "take.wav", "rb") as f:
        assert admin.post(f"/api/projects/{pid}/takes", files={"file": ("take.wav", f)}, data={"pre_roll_ms": "100", "latency_ms": "100"}, headers=ha).status_code == 200
    # effekt med ét tryk
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/preview", json={"preset": "robot"}, headers=ha).json())
    assert j["status"] == "done", j
    assert admin.get(f"/api/projects/{pid}/preview.wav?preset=robot", headers=hb).status_code == 200
    assert admin.get(f"/api/projects/{pid}/preview.wav?preset=pop", headers=hb).status_code == 404
    j = wait_job(admin, admin.post(f"/api/projects/{pid}/render", json={"preset": "tpain"}, headers=ha).json())
    assert j["status"] == "done", j
    # sanggave
    g = admin.post(f"/api/projects/{pid}/gift", json={"to": b["id"], "note": "Tillykke"}, headers=ha).json()
    assert g["gift"]["to"] == b["id"]
    from starlette.testclient import TestClient
    kid = TestClient(admin.app, base_url="http://testserver")
    assert kid.post(f"/api/projects/{pid}/gift", json={"to": b["id"]}, headers={**H, **hb}).status_code == 403
    # versioner
    v = admin.post(f"/api/projects/{pid}/versions", json={"label": "første"}, headers=ha).json()["versions"]
    assert v[0]["n"] == 1 and v[0]["app_version"]
    assert admin.get(f"/api/projects/{pid}/versions/1.mp3", headers=hb).status_code == 200
    admin.post(f"/api/projects/{pid}/render", json={"preset": "robot"}, headers=ha)
    r = admin.post(f"/api/projects/{pid}/versions/1/restore", headers=ha).json()
    assert r["preset"] == "tpain"
    # kopi: original uændret
    f = admin.post(f"/api/projects/{pid}/fork", headers=hb).json()
    assert f["owner"] == b["id"] and f["forked_from"]["id"] == pid and f["status"] == "recorded" and len(f["takes"]) == 1
    orig = admin.get(f"/api/projects/{pid}", headers=ha).json()
    assert orig["owner"] == a["id"] and orig["gift"]["to"] == b["id"]
    # stems i eksport
    z = admin.get(f"/api/projects/{pid}/export.zip", headers=ha)
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert "Stems/Stemme (med effekt).wav" in names and "Stems/Musik.wav" in names
    # slet profil med alle optagelser
    assert admin.delete(f"/api/admin/profiles/{a['id']}").status_code == 409
    d = admin.delete(f"/api/admin/profiles/{a['id']}?purge=1").json()
    assert d["deleted_projects"] == 1
    assert admin.get(f"/api/projects/{pid}", headers=hb).status_code == 404


def test_kpi_backlog_about_lydtest_backupcheck(admin, cfg):
    h = admin.get("/api/admin/health").json()
    assert h["kpi"]["failed_renders"] == 0 and h["metube_url"] == cfg.metube_url
    bl = admin.get("/api/admin/backlog").json()["items"]
    assert any("multitrack" in x["title"].lower() for x in bl)
    it = admin.post("/api/admin/backlog", json={"title": "Ny idé", "note": "til senere"}).json()
    admin.patch(f"/api/admin/backlog/{it['id']}", json={"done": True})
    md = admin.get("/api/admin/backlog.md")
    assert "Åbne punkter" in md.text and "[x] Ny idé" in md.text and "attachment" in md.headers["content-disposition"]
    admin.delete(f"/api/admin/backlog/{it['id']}")
    assert admin.post("/api/admin/backlog", json={"title": " "}).status_code == 400
    ab = admin.get("/api/about").json()
    assert "Mikael" in ab["developer"] and ab["company"] == "SAEM"
    lt = admin.get("/api/admin/lydtest").json()
    assert len(lt["styles"]) == 9 and lt["checks"]
    assert admin.put("/api/admin/lydtest/pop", json={"ok": True, "note": "fint"}).status_code == 200
    assert admin.get("/api/admin/lydtest").json()["styles"][0]["ok"] is True
    w = admin.get("/api/admin/lydtest/dakkedak.wav?inst=dakkebas,beatbox,trommer")
    assert w.status_code == 200 and w.content[:4] == b"RIFF"
    # backupkontrol
    assert admin.post("/api/admin/backup/check").json()["ok"] is False  # ingen backup endnu
    import tarfile
    cfg.backups.mkdir(parents=True, exist_ok=True)
    for d in ("state", "samples", "projects", "recordings"):
        (cfg.data_dir / d).mkdir(parents=True, exist_ok=True)
    with tarfile.open(cfg.backups / "music-studio-20260101-0300.tar.gz", "w:gz") as tf:
        for d in ("state", "samples", "projects", "recordings"):
            tf.add(cfg.data_dir / d, arcname=d)
    assert admin.post("/api/admin/backup/check").json()["ok"] is True


def test_draft_cleanup(cfg, media):
    import dataclasses
    from studio import extras, main
    c2 = dataclasses.replace(cfg, draft_cleanup_days=7)
    app = main.create_app(c2)
    st = app.state.store
    st.db["profiles"].append({"id": "p1", "name": "X", "color": "navy", "kind": "studio", "karaoke": False, "created": 0})
    sid = next(iter(st.songs))
    old = {"id": "old1", "owner": "p1", "song_id": sid, "title": "g", "created": 1, "updated": time.time() - 9 * 86400, "saved": False, "takes": [{"id": "t"}], "render": None}
    keep = dict(old, id="keep1", saved=True)
    new = dict(old, id="new1", updated=time.time())
    for p in (old, keep, new):
        st.projects[p["id"]] = p
    assert extras.cleanup_drafts(st, c2) == 1
    assert set(st.projects) >= {"keep1", "new1"} and "old1" not in st.projects


def test_profile_style_defaults_and_access_independent(admin, client):
    """Stil (Leg, Studio, Pro) er udseende. Den følger typen som standard og ændrer ikke adgang."""
    from starlette.testclient import TestClient
    kid = admin.post("/api/admin/profiles", json={"name": "Lea", "kind": "let"}).json()
    kar = admin.post("/api/admin/profiles", json={"name": "Karl", "kind": "karaoke"}).json()
    stu = admin.post("/api/admin/profiles", json={"name": "Sofie", "kind": "studio"}).json()
    assert (kid["style"], kar["style"], stu["style"]) == ("leg", "studio", "")
    assert admin.post("/api/admin/profiles", json={"name": "X", "style": "baby"}).status_code == 400
    # admin vælger udseende uden at ændre typen
    r = admin.patch(f"/api/admin/profiles/{kid['id']}", json={"name": "Lea", "style": "pro"}).json()
    assert r["style"] == "pro" and r["kind"] == "let"
    # barnet skifter selv; kun egen profil, kun gyldige værdier
    c = TestClient(client.app, base_url="http://testserver")
    assert c.post("/api/my/style", json={"style": "leg"}, headers=H).status_code == 401
    assert c.post(f"/api/profiles/{kid['id']}/select", json={}, headers=H).status_code == 200
    assert c.post("/api/my/style", json={"style": "studio"}, headers=H).json()["style"] == "studio"
    assert c.post("/api/my/style", json={"style": "teen"}, headers=H).status_code == 400
    assert c.get("/api/config").json()["profiles"][0]["style"] in ("", "leg", "studio", "pro")
    # adgang er uændret: Let-profilen må stadig ikke i admin og er stadig Let
    assert c.post("/api/admin/profiles", json={"name": "Hack"}).status_code in (401, 403)
    assert next(p for p in c.get("/api/config").json()["profiles"] if p["id"] == kid["id"])["kind"] == "let"
    # ældre profiler uden stil får standard efter typen
    from studio import store as st
    assert st.DEFAULT_STYLE["let"] == "leg"


def test_backlog_seed_adds_new_items_on_update(admin):
    items = admin.get("/api/admin/backlog").json()["items"]
    titles = {i["title"] for i in items}
    assert "Tidsgrænse pr. dag pr. profil" in titles and "Tofaktor til admin" in titles
