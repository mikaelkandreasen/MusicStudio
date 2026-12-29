"""Pad-studiet: indbyggede lyde, fælles lydbibliotek, pad-projekter (kits, sekvenser og loops).

Afspilning, effekter, redigering og mix-ned sker i browseren (Web Audio). Serveren gemmer lydene og projekterne,
tjekker filer og rettigheder og leverer de indbyggede lyde."""
from __future__ import annotations

import io
import re
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Optional

import numpy as np
import soundfile as sf
from fastapi import File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator

from . import audio, beats
from .store import new_id, now

KIT_DIR = Path(__file__).parent / "kit"
MAX_FILE_MB = 12
MAX_SECONDS = {"lyd": 20, "sample": 20, "beat": 60}
KINDS = ("lyd", "sample", "beat")
MAX_OWN_SOUNDS = 150
MAX_LIBRARY = 800
MAX_OWN_PROJECTS = 60
BANKS = ("A", "B", "C", "D")
SOUND_RE = re.compile(r"^(b:[a-z0-9_]{1,24}|u:[0-9a-f]{6,16})?$")

# (nøgle, navn, gruppe, bygger). Bygger giver mono float32 ved 44,1 kHz.
def _file(key):
    def f():
        x, sr = sf.read(KIT_DIR / f"{key}.wav", dtype="float32")
        return x if sr == audio.SR else audio.resample(x, sr, audio.SR)
    return f


def _note(m):
    return lambda: beats.acoustic(m, 1.3)


NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_SCALE = [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19, 21, 23, 24, 26]  # C-dur over to oktaver


def _catalog() -> list:
    c = []
    for key, name in [("kick1", "Stortromme tæt"), ("kick2", "Stortromme ren"), ("snare1", "Lilletromme lys"), ("snare2", "Lilletromme dyb"),
                      ("snare3", "Lilletromme tør"), ("hatc", "Hi-hat lukket"), ("hato", "Hi-hat åben"), ("hatt", "Hi-hat stram"),
                      ("tom1", "Tom høj"), ("tom2", "Tom mellem"), ("tom3", "Tom dyb"), ("crash", "Crash"), ("ride", "Ride"),
                      ("frame", "Rammetromme"), ("medieval", "Gammel tromme"), ("jingle", "Tromme med bjælder")]:
        c.append(("ak_" + key, name, "Akustisk", _file(key)))
    c += [
        ("el_kick", "Bas-bum", "Elektronisk", lambda: beats.kick(1.0)),
        ("el_kick2", "Dyb bas-bum", "Elektronisk", lambda: beats.kick(1.7)),
        ("el_snare", "Snare", "Elektronisk", lambda: beats.snare(0.5, 18.0)),
        ("el_snare2", "Kort snare", "Elektronisk", lambda: beats.snare(0.2, 32.0)),
        ("el_clap", "Klap", "Elektronisk", beats.clap),
        ("el_hat", "Hi-hat", "Elektronisk", lambda: beats.hat(False)),
        ("el_ohat", "Hi-hat åben", "Elektronisk", lambda: beats.hat(True)),
        ("el_tomh", "Tom høj", "Elektronisk", lambda: beats.tom(200)),
        ("el_toml", "Tom dyb", "Elektronisk", lambda: beats.tom(110)),
        ("el_crash", "Crash", "Elektronisk", beats.crash),
        ("el_shaker", "Shaker", "Elektronisk", beats.shaker),
        ("el_tamb", "Tamburin", "Elektronisk", beats.tambourine),
        ("el_sub", "Bas 808", "Elektronisk", lambda: beats.tone(36, 1.2, "sub")),
        ("el_bass", "Bas", "Elektronisk", lambda: beats.tone(40, 0.7, "bass")),
        ("el_pluck", "Pluk", "Elektronisk", lambda: beats.tone(72, 0.6, "pluck")),
        ("el_keys", "Keys", "Elektronisk", lambda: beats.tone(60, 1.0, "keys")),
        ("mu_bum", "Mund: bum", "Mund", beats.bb_kick),
        ("mu_pf", "Mund: pf", "Mund", beats.bb_snare),
        ("mu_ts", "Mund: ts", "Mund", lambda: beats.bb_hat(False)),
        ("mu_tsss", "Mund: tsss", "Mund", lambda: beats.bb_hat(True)),
        ("mu_klik", "Mund: klik", "Mund", beats.bb_click),
        ("mu_brr", "Mund: brrr", "Mund", lambda: beats.bb_roll(0.4)),
        ("mu_wub", "Mund: wub", "Mund", lambda: beats.bb_wub(0.5)),
    ]
    for i, s in enumerate(_SCALE):
        m = 48 + s
        c.append((f"to_{i:02d}", f"{NOTE_NAMES[m % 12]}{m // 12 - 1} guitar", "Toner", _note(m)))
    return c


CATALOG = _catalog()
BUILTIN = {k: (n, g, f) for k, n, g, f in CATALOG}
DEFAULT_KITS = {
    "A": [f"b:ak_{k}" for k in ("kick1", "kick2", "snare1", "snare2", "snare3", "hatc", "hato", "hatt", "tom1", "tom2", "tom3", "crash", "ride", "frame", "medieval", "jingle")],
    "B": [f"b:{k}" for k in ("el_kick", "el_kick2", "el_snare", "el_snare2", "el_clap", "el_hat", "el_ohat", "el_tomh", "el_toml", "el_crash", "el_shaker", "el_tamb", "el_sub", "el_bass", "el_pluck", "el_keys")],
    "C": [f"b:to_{i:02d}" for i in range(16)],
    "D": [f"b:{k}" for k in ("mu_bum", "mu_pf", "mu_ts", "mu_tsss", "mu_klik", "mu_brr", "mu_wub")] + [""] * 9,
}

_wav_cache: dict[str, bytes] = {}
_wav_lock = threading.Lock()


def builtin_wav(key: str) -> bytes:
    with _wav_lock:
        if key in _wav_cache:
            return _wav_cache[key]
    x = np.asarray(BUILTIN[key][2](), dtype=np.float32)
    pk = float(np.abs(x).max()) or 1.0
    x = x * min(1.0, 0.9 / pk) if pk > 0.9 else x
    buf = io.BytesIO()
    sf.write(buf, x, audio.SR, format="WAV", subtype="PCM_16")
    data = buf.getvalue()
    with _wav_lock:
        _wav_cache[key] = data
    return data


# ---------------------------------------------------------------------- modeller
class PadCfg(BaseModel):
    sound: str = ""
    name: str = Field("", max_length=16)
    vol: float = Field(1.0, ge=0.0, le=1.5)
    pitch: float = Field(0.0, ge=-12.0, le=12.0)
    pan: float = Field(0.0, ge=-1.0, le=1.0)
    mode: str = "one"
    sync: bool = False

    @field_validator("sound")
    @classmethod
    def _sound(cls, v):
        if not SOUND_RE.match(v):
            raise ValueError("Ugyldigt lyd-id")
        return v

    @field_validator("mode")
    @classmethod
    def _mode(cls, v):
        if v not in ("one", "loop", "hold"):
            raise ValueError("Ugyldig afspilning")
        return v


class Pattern(BaseModel):
    name: str = Field("", max_length=16)
    steps: int = 16
    grid: dict[str, list[int]] = {}

    @field_validator("steps")
    @classmethod
    def _steps(cls, v):
        if v not in (16, 32):
            raise ValueError("Et mønster har 16 eller 32 trin")
        return v

    @field_validator("grid")
    @classmethod
    def _grid(cls, v, info):
        if len(v) > 64:
            raise ValueError("For mange spor")
        for k, steps in v.items():
            if not re.match(r"^[A-D](\d|1[0-5])$", k):
                raise ValueError("Ugyldigt spor")
            if len(steps) > 32 or any((not isinstance(s, int)) or s < 0 or s > 31 for s in steps):
                raise ValueError("Ugyldige trin")
        return v


class PadProject(BaseModel):
    name: str = Field("Mit beat", min_length=1, max_length=40)
    bpm: int = Field(100, ge=50, le=200)
    swing: float = Field(0.0, ge=0.0, le=0.5)
    master: float = Field(0.9, ge=0.0, le=1.2)
    banks: dict[str, list[PadCfg]] = {}
    patterns: list[Pattern] = Field(default_factory=list, max_length=8)
    chain: list[int] = Field(default_factory=list, max_length=32)

    @field_validator("banks")
    @classmethod
    def _banks(cls, v):
        for k, pads in v.items():
            if k not in BANKS or len(pads) != 16:
                raise ValueError("Hver bank har 16 pads")
        return v


def default_project(name: str = "Mit beat") -> dict:
    banks = {b: [PadCfg(sound=s).model_dump() for s in DEFAULT_KITS[b]] for b in BANKS}
    for b in BANKS:
        for i, p in enumerate(banks[b]):
            if p["sound"].startswith("b:"):
                p["name"] = BUILTIN[p["sound"][2:]][0][:16]
    pats = [{"name": f"Mønster {i + 1}", "steps": 16, "grid": {}} for i in range(4)]
    # et lille startbeat, så der kommer lyd med det samme
    pats[0]["grid"] = {"A0": [0, 8, 10], "A2": [4, 12], "A5": [0, 2, 4, 6, 8, 10, 12, 14]}
    return {"name": name, "bpm": 100, "swing": 0.0, "master": 0.9, "banks": banks, "patterns": pats, "chain": [0]}


class SoundPatch(BaseModel):
    name: Optional[str] = Field(None, max_length=30)
    kind: Optional[str] = None
    bpm: Optional[int] = Field(None, ge=0, le=300)


class NewProject(BaseModel):
    name: str = Field("Mit beat", min_length=1, max_length=40)


# ---------------------------------------------------------------------- ruter
def register(app, c) -> None:
    store, cfg = c.store, c.cfg
    pads_dir = cfg.samples / "pads"
    pads_dir.mkdir(parents=True, exist_ok=True)

    def who(request: Request) -> tuple[str, Optional[dict]]:
        """(id, profil). Karaoke-profiler kan kun synge. Admin kan alt."""
        p = c.need_profile(request)
        if p is None:
            return "admin", None
        kind = p.get("kind") or ("karaoke" if p.get("karaoke") else "studio")
        if kind == "karaoke":
            raise HTTPException(403, "Karaoke-profilen kan kun synge")
        return p["id"], p

    def name_of(pid: str) -> str:
        pr = store.get_profile(pid)
        return pr["name"] if pr else ("Admin" if pid == "admin" else "Ukendt")

    def sounds() -> list:
        return store.db.setdefault("pad_sounds", [])

    def projects() -> dict:
        return store.db.setdefault("pad_projects", {})

    def sound_view(s: dict, me: str) -> dict:
        return {"id": "u:" + s["id"], "name": s["name"], "kind": s["kind"], "dur": s["dur"], "bpm": s.get("bpm", 0), "owner": s["owner"],
                "owner_name": name_of(s["owner"]), "mine": s["owner"] == me, "created": s["created"], "group": "Fælles"}

    def can_change(request: Request, owner: str, me: str) -> bool:
        return me == "admin" or owner == me

    @app.get("/api/pads/catalog")
    def catalog(request: Request):
        me, _ = who(request)
        with store.lock:
            lib = [sound_view(s, me) for s in sounds() if not s.get("deleted")]
        lib.sort(key=lambda s: -s["created"])
        return {
            "builtin": [{"id": "b:" + k, "name": n, "group": g} for k, n, g, _f in CATALOG],
            "sounds": lib,
            "kits": DEFAULT_KITS,
            "limits": {"seconds": MAX_SECONDS, "mb": MAX_FILE_MB},
        }

    def find_sound(sid: str) -> dict:
        for s in sounds():
            if s["id"] == sid and not s.get("deleted"):
                return s
        raise HTTPException(404, "Lyden findes ikke")

    @app.get("/api/pads/sound/{sid}.wav")
    def sound_wav(sid: str, request: Request):
        who(request)
        if sid.startswith("b:"):
            key = sid[2:]
            if key not in BUILTIN:
                raise HTTPException(404, "Lyden findes ikke")
            return Response(builtin_wav(key), media_type="audio/wav", headers={"Cache-Control": "private, max-age=86400"})
        if not sid.startswith("u:") or not re.match(r"^u:[0-9a-f]{6,16}$", sid):
            raise HTTPException(404, "Lyden findes ikke")
        with store.lock:
            s = find_sound(sid[2:])
        f = pads_dir / f"{s['id']}.wav"
        if not f.exists():
            raise HTTPException(404, "Lydfilen mangler")
        return Response(f.read_bytes(), media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/pads/sounds")
    def add_sound(request: Request, file: UploadFile = File(...), name: str = Form(""), kind: str = Form("lyd"), bpm: int = Form(0)):
        me, _ = who(request)
        if kind not in KINDS:
            raise HTTPException(400, "Ukendt slags lyd")
        if not (0 <= bpm <= 300):
            raise HTTPException(400, "Ugyldigt tempo")
        with store.lock:
            mine = sum(1 for s in sounds() if s["owner"] == me and not s.get("deleted"))
            total = sum(1 for s in sounds() if not s.get("deleted"))
        if mine >= MAX_OWN_SOUNDS or total >= MAX_LIBRARY:
            raise HTTPException(409, "Biblioteket er fuldt. Slet nogle lyde først.")
        limit = MAX_FILE_MB * 1024 * 1024
        sid = new_id()[:12]
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "in.bin"
            n = 0
            with open(src, "wb") as out:
                while True:
                    chunk = file.file.read(1024 * 256)
                    if not chunk:
                        break
                    n += len(chunk)
                    if n > limit:
                        raise HTTPException(413, f"Filen er større end {MAX_FILE_MB} MB")
                    out.write(chunk)
            if n < 200:
                raise HTTPException(400, "Filen er tom")
            try:
                info = audio.probe(src)
            except audio.AudioError:
                raise HTTPException(400, "Det er ikke en lydfil, jeg kan åbne")
            if not info["has_audio"] or info["has_video"]:
                raise HTTPException(400, "Filen skal være ren lyd")
            if info["duration"] <= 0.02:
                raise HTTPException(400, "Lyden er for kort")
            cap = MAX_SECONDS[kind]
            dst = pads_dir / f"{sid}.wav"
            try:
                audio.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-t", str(cap), "-ac", "2" if kind == "beat" else "1",
                           "-ar", str(audio.SR), "-c:a", "pcm_s16le", str(dst)], 120)
            except audio.AudioError:
                raise HTTPException(400, "Lyden kunne ikke læses")
        try:
            x, sr = sf.read(dst, dtype="float32")
        except Exception:
            dst.unlink(missing_ok=True)
            raise HTTPException(400, "Lyden kunne ikke læses")
        if float(np.abs(x).max() if len(x) else 0) < 1e-4:
            dst.unlink(missing_ok=True)
            raise HTTPException(400, "Lyden er helt stille")
        dur = round(len(x) / sr, 2)
        nm = re.sub(r"\s+", " ", (name or Path(file.filename or "").stem or "Lyd")).strip()[:30] or "Lyd"
        rec = {"id": sid, "name": nm, "kind": kind, "dur": dur, "bpm": bpm, "owner": me, "created": now()}
        with store.lock:
            sounds().append(rec)
            store.save_db()
        return sound_view(rec, me)


    @app.patch("/api/pads/sounds/{sid}")
    def patch_sound(sid: str, body: SoundPatch, request: Request):
        me, _ = who(request)
        with store.lock:
            s = find_sound(sid)
            if not can_change(request, s["owner"], me):
                raise HTTPException(403, "Kun ejeren kan ændre lyden")
            if body.name is not None and body.name.strip():
                s["name"] = body.name.strip()
            if body.kind is not None:
                if body.kind not in KINDS:
                    raise HTTPException(400, "Ukendt slags lyd")
                s["kind"] = body.kind
            if body.bpm is not None:
                s["bpm"] = body.bpm
            store.save_db()
            return sound_view(s, me)

    @app.delete("/api/pads/sounds/{sid}")
    def delete_sound(sid: str, request: Request):
        """Lyden lægges i papirkurven (filen bliver liggende), så admin kan hente den tilbage."""
        me, _ = who(request)
        with store.lock:
            s = find_sound(sid)
            if not can_change(request, s["owner"], me):
                raise HTTPException(403, "Kun ejeren kan fjerne lyden")
            s["deleted"] = now()
            store.save_db()
        return {"ok": True}

    # ------------------------------------------------------------------ projekter
    def proj_view(p: dict, me: str, full: bool = False) -> dict:
        v = {"id": p["id"], "name": p["name"], "owner": p["owner"], "owner_name": name_of(p["owner"]), "mine": p["owner"] == me,
             "bpm": p["data"]["bpm"], "updated": p["updated"]}
        if full:
            v["data"] = p["data"]
        return v

    @app.get("/api/pads/projects")
    def list_projects(request: Request):
        me, _ = who(request)
        with store.lock:
            out = [proj_view(p, me) for p in projects().values()]
        out.sort(key=lambda p: -p["updated"])
        return {"projects": out}


    @app.post("/api/pads/projects")
    def create_project(body: NewProject, request: Request):
        me, _ = who(request)
        with store.lock:
            if sum(1 for p in projects().values() if p["owner"] == me) >= MAX_OWN_PROJECTS:
                raise HTTPException(409, "Du har mange beats. Slet nogle først.")
            pid = new_id()[:12]
            p = {"id": pid, "name": body.name.strip(), "owner": me, "created": now(), "updated": now(), "data": default_project(body.name.strip())}
            projects()[pid] = p
            store.save_db()
            return proj_view(p, me, True)

    def find_project(pid: str) -> dict:
        p = projects().get(pid)
        if not p:
            raise HTTPException(404, "Beatet findes ikke")
        return p

    @app.get("/api/pads/projects/{pid}")
    def get_project(pid: str, request: Request):
        me, _ = who(request)
        with store.lock:
            return proj_view(find_project(pid), me, True)

    @app.put("/api/pads/projects/{pid}")
    def save_project(pid: str, body: PadProject, request: Request):
        me, _ = who(request)
        with store.lock:
            p = find_project(pid)
            if not can_change(request, p["owner"], me):
                raise HTTPException(403, "Kun ejeren kan gemme ændringer. Brug Lav en kopi.")
            data = body.model_dump()
            for b in BANKS:
                if b not in data["banks"]:
                    data["banks"][b] = default_project()["banks"][b]
            n = len(data["patterns"])
            data["chain"] = [i for i in data["chain"] if 0 <= i < n]
            p["data"], p["name"], p["updated"] = data, data["name"], now()
            store.save_db()
            return proj_view(p, me, True)

    @app.post("/api/pads/projects/{pid}/copy")
    def copy_project(pid: str, request: Request):
        me, _ = who(request)
        with store.lock:
            src = find_project(pid)
            if sum(1 for p in projects().values() if p["owner"] == me) >= MAX_OWN_PROJECTS:
                raise HTTPException(409, "Du har mange beats. Slet nogle først.")
            import copy as _copy
            nid = new_id()[:12]
            data = _copy.deepcopy(src["data"])
            data["name"] = (src["name"] + " (kopi)")[:40]
            p = {"id": nid, "name": data["name"], "owner": me, "created": now(), "updated": now(), "data": data}
            projects()[nid] = p
            store.save_db()
            return proj_view(p, me, True)

    @app.delete("/api/pads/projects/{pid}")
    def delete_project(pid: str, request: Request):
        me, _ = who(request)
        with store.lock:
            p = find_project(pid)
            if not can_change(request, p["owner"], me):
                raise HTTPException(403, "Kun ejeren kan fjerne beatet")
            del projects()[pid]
            store.save_db()
        return {"ok": True}

    # ------------------------------------------------------------------ admin
    @app.get("/api/admin/pads")
    def admin_pads(request: Request):
        c.need_admin(request)
        with store.lock:
            live = [s for s in sounds() if not s.get("deleted")]
            gone = [s for s in sounds() if s.get("deleted")]
            size = sum(f.stat().st_size for f in pads_dir.glob("*.wav"))
            return {"sounds": len(live), "trash": len(gone), "projects": len(projects()), "mb": round(size / 1048576, 1)}

    @app.post("/api/admin/pads/restore")
    def admin_restore(request: Request):
        c.need_admin(request)
        with store.lock:
            n = 0
            for s in sounds():
                if s.get("deleted"):
                    s.pop("deleted", None)
                    n += 1
            store.save_db()
        return {"restored": n}
