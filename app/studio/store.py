"""Enkel, robust lagring: JSON-filer på disken, cache i hukommelsen.

 state/db.json            profiler og admin-konto
 state/audit.log          ændringslog (ingen persondata)
 samples/<id>/song.json   én mappe pr. sang (original, backing.wav)
 projects/<id>.json       ét projekt pr. fil (så et enkelt projekt kan gendannes)
 recordings/<id>/         optagelser og færdige lydfiler
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Optional

from .config import Config

PROFILE_KINDS = ("studio", "let", "karaoke")
STYLES = ("", "leg", "studio", "pro")  # udseende (saem-design-kids): "" er studiets almindelige SAEM-udseende
DEFAULT_STYLE = {"let": "leg", "karaoke": "studio", "studio": ""}


def auth_hash(pin: str) -> dict:
    from . import auth
    return auth.hash_password(pin)


PROFILE_COLORS = ["navy", "gold", "slate", "muted", "gold-dark"]


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> float:
    return round(time.time(), 3)


def _atomic_write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def fold(s: str) -> str:
    """Små bogstaver uden accenter; æ/ø/å → ae/o/a, så søgning er forladende."""
    s = s.casefold().replace("æ", "ae").replace("ø", "o").replace("å", "a")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def safe_filename(s: str, maxlen: int = 120) -> str:
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or "sang")[:maxlen].strip(" .")


class Store:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.lock = threading.RLock()
        for d in (cfg.state, cfg.samples, cfg.recordings, cfg.projects, cfg.exports, cfg.backups, cfg.import_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.db: dict = {"profiles": [], "admin": None, "imported": []}
        self.songs: dict[str, dict] = {}
        self.projects: dict[str, dict] = {}
        self._load()

    # ---------- indlæsning ----------
    def _load(self) -> None:
        p = self.cfg.state / "db.json"
        if p.exists():
            self.db.update(json.loads(p.read_text(encoding="utf-8")))
        for pf in self.db.get("profiles", []):
            pf.setdefault("kind", "karaoke" if pf.get("karaoke") else "studio")
            pf["karaoke"] = pf["kind"] == "karaoke"
        for sj in sorted(self.cfg.samples.glob("*/song.json")):
            try:
                s = json.loads(sj.read_text(encoding="utf-8"))
                self.songs[s["id"]] = s
            except Exception:
                continue
        for pj in sorted(self.cfg.projects.glob("*.json")):
            try:
                pr = json.loads(pj.read_text(encoding="utf-8"))
                self.projects[pr["id"]] = pr
            except Exception:
                continue

    def save_db(self) -> None:
        with self.lock:
            _atomic_write(self.cfg.state / "db.json", self.db)

    # ---------- log ----------
    def audit(self, actor: str, action: str, target: str = "", ip: str = "") -> None:
        line = json.dumps({"t": now(), "actor": actor, "action": action, "target": target, "ip": ip}, ensure_ascii=False)
        with self.lock:
            with open(self.cfg.state / "audit.log", "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def read_audit(self, n: int = 200) -> list[dict]:
        p = self.cfg.state / "audit.log"
        if not p.exists():
            return []
        lines = p.read_text(encoding="utf-8").splitlines()[-n:]
        out = []
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except Exception:
                pass
        return out

    # ---------- profiler ----------
    def profiles(self) -> list[dict]:
        return list(self.db["profiles"])

    def get_profile(self, pid: Optional[str]) -> Optional[dict]:
        for p in self.db["profiles"]:
            if p["id"] == pid:
                return p
        return None

    def add_profile(self, name: str, color: str, kind: str = "studio") -> dict:
        kind = kind if kind in PROFILE_KINDS else "studio"
        with self.lock:
            p = {"id": new_id(), "name": name.strip()[:24], "color": color if color in PROFILE_COLORS else PROFILE_COLORS[len(self.db["profiles"]) % len(PROFILE_COLORS)], "kind": kind, "karaoke": kind == "karaoke", "created": now()}
            self.db["profiles"].append(p)
            self.save_db()
            return p

    def update_profile(self, pid: str, **kw) -> Optional[dict]:
        with self.lock:
            p = self.get_profile(pid)
            if not p:
                return None
            if kw.get("name"):
                p["name"] = kw["name"].strip()[:24]
            if kw.get("color") in PROFILE_COLORS:
                p["color"] = kw["color"]
            if kw.get("kind") in PROFILE_KINDS:
                p["kind"] = kw["kind"]
            elif kw.get("karaoke") is not None:
                p["kind"] = "karaoke" if kw["karaoke"] else ("let" if p.get("kind") == "let" else "studio")
            p["karaoke"] = p.get("kind") == "karaoke"
            if kw.get("style") in STYLES:
                p["style"] = kw["style"]
            if kw.get("pin") is not None:
                if kw["pin"] == "":
                    p.pop("pin", None)
                else:
                    p["pin"] = auth_hash(kw["pin"])
            self.save_db()
            return p

    def delete_profile(self, pid: str) -> None:
        with self.lock:
            self.db["profiles"] = [p for p in self.db["profiles"] if p["id"] != pid]
            self.save_db()

    # ---------- sange ----------
    def song_dir(self, sid: str) -> Path:
        return self.cfg.samples / sid

    def save_song(self, song: dict) -> None:
        with self.lock:
            self.songs[song["id"]] = song
            _atomic_write(self.song_dir(song["id"]) / "song.json", song)

    def delete_song(self, sid: str) -> None:
        import shutil

        with self.lock:
            self.songs.pop(sid, None)
            shutil.rmtree(self.song_dir(sid), ignore_errors=True)

    def search_songs(self, q: str = "", letter: str = "", sort: str = "title", genre: str = "", folder: str = "", type_: str = "") -> list[dict]:
        toks = [t for t in fold(q).split(" ") if t]
        res = []
        for s in self.songs.values():
            hay = s.get("_hay")
            if hay is None:
                hay = fold(f"{s.get('title','')} {s.get('artist','')} {s.get('genre','')} {s.get('type','')}")
                s["_hay"] = hay
            if toks and not all(t in hay for t in toks):
                continue
            if genre:
                if genre == "-":
                    if s.get("genre"):
                        continue
                elif s.get("genre") != genre:
                    continue
            if type_:
                if type_ == "-":
                    if s.get("type"):
                        continue
                elif s.get("type") != type_:
                    continue
            if folder and folder not in (s.get("folders") or []):
                continue
            if letter:
                first = fold(s.get("artist", "") if sort == "artist" else s.get("title", ""))[:1]
                if letter == "#":
                    if first.isalpha():
                        continue
                elif first != fold(letter)[:1]:
                    continue
            res.append(s)
        if sort == "new":
            res.sort(key=lambda s: -s.get("added", 0))
        elif sort == "artist":
            res.sort(key=lambda s: (not s.get("artist"), fold(s.get("artist", "")), fold(s.get("title", ""))))
        elif sort == "type":
            order = {"Karaoke": 0, "Original": 1, "Cover": 2, "Lyrics": 3}
            res.sort(key=lambda s: (order.get(s.get("type", ""), 9), fold(s.get("title", "")), fold(s.get("artist", ""))))
        elif sort == "genre":
            res.sort(key=lambda s: (not s.get("genre"), fold(s.get("genre", "")), fold(s.get("artist", "")), fold(s.get("title", ""))))
        else:
            res.sort(key=lambda s: (fold(s.get("title", "")), fold(s.get("artist", ""))))
        return res

    def letters(self, sort: str = "title", pool: list[dict] | None = None) -> list[str]:
        out = set()
        for s in (self.songs.values() if pool is None else pool):
            f = fold(s.get("artist", "") if sort == "artist" else s.get("title", ""))[:1]
            out.add(f.upper() if f.isalpha() else "#")
        return sorted(out)

    # ---------- mapper ----------
    def folders(self) -> list[dict]:
        return self.db.setdefault("folders", [])

    def delete_folder(self, fid: str) -> None:
        with self.lock:
            self.db["folders"] = [f for f in self.folders() if f["id"] != fid]
            self.save_db()
            for s in list(self.songs.values()):
                if fid in (s.get("folders") or []):
                    s["folders"] = [x for x in s["folders"] if x != fid]
                    self.save_song(s)

    # ---------- projekter ----------
    def project_file(self, pid: str) -> Path:
        return self.cfg.projects / f"{pid}.json"

    def rec_dir(self, pid: str) -> Path:
        return self.cfg.recordings / pid

    def save_project(self, pr: dict) -> None:
        with self.lock:
            pr["updated"] = now()
            self.projects[pr["id"]] = pr
            _atomic_write(self.project_file(pr["id"]), pr)

    def delete_project(self, pid: str) -> None:
        import shutil

        with self.lock:
            self.projects.pop(pid, None)
            try:
                self.project_file(pid).unlink()
            except FileNotFoundError:
                pass
            shutil.rmtree(self.rec_dir(pid), ignore_errors=True)
            shutil.rmtree(self.cfg.exports / pid, ignore_errors=True)
