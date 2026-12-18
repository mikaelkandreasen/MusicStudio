"""Sange: import, omdøbning af filer, demo-sang."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import numpy as np

from . import audio, keydetect
from .store import Store, new_id, now, safe_filename

EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}


TYPES = ["Karaoke", "Original", "Cover", "Lyrics"]


def type_from_name(name: str) -> str:
    n = (name or "").lower()
    for t, words in (("Karaoke", ("karaoke", "instrumental")), ("Lyrics", ("lyrics", "lyric video", "tekst")), ("Cover", ("cover",))):
        if any(w in n for w in words):
            return t
    return ""


GENRES = ["Pop", "Rock", "Metal", "Klassisk", "Hiphop", "Country", "Jazz", "Dance", "Disco", "Børnesange", "Julesange", "Musical", "Dansk", "Andet"]
_GENRE_WORDS = [
    ("Metal", ("metal",)), ("Rock", ("rock", "punk", "grunge", "indie")), ("Klassisk", ("klassisk", "classical", "opera", "barok")),
    ("Hiphop", ("hip hop", "hip-hop", "hiphop", "rap", "r&b", "rnb")), ("Country", ("country", "folk")), ("Jazz", ("jazz", "blues", "swing")),
    ("Disco", ("disco", "funk")), ("Dance", ("dance", "electro", "house", "techno", "edm")), ("Børnesange", ("børn", "child", "kids")),
    ("Julesange", ("jul", "christmas", "xmas")), ("Musical", ("musical", "soundtrack", "film")), ("Pop", ("pop",)),
]


def genre_from_tag(tag: str) -> str:
    t = (tag or "").lower()
    for name, words in _GENRE_WORDS:
        if any(w in t for w in words):
            return name
    return ""


def guess_title_artist(stem: str) -> tuple[str, str]:
    s = re.sub(r"[_]+", " ", stem).strip()
    s = re.sub(r"\s+", " ", s)
    parts = [p.strip() for p in s.split(" - ")]
    if len(parts) == 2 and all(parts):
        return parts[1], parts[0]
    return s, ""


def _media_name(title: str, artist: str, ext: str) -> str:
    base = f"{artist} - {title}" if artist else title
    return safe_filename(base) + ext


def _unique(dirp: Path, name: str, own: Path | None = None) -> str:
    cand = dirp / name
    if not cand.exists() or (own and cand.resolve() == own.resolve()):
        return name
    stem, ext = Path(name).stem, Path(name).suffix
    i = 2
    while (dirp / f"{stem} ({i}){ext}").exists():
        i += 1
    return f"{stem} ({i}){ext}"


MAX_SONG_SECONDS = 30 * 60


def import_file(store: Store, src: Path, title: str | None = None, artist: str | None = None, move: bool = False, original_name: str | None = None) -> dict:
    ext = src.suffix.lower() if not original_name else Path(original_name).suffix.lower()
    if ext not in EXTS:
        raise ValueError(f"Filtypen {ext or '(ingen)'} understøttes ikke")
    sid = new_id()
    d = store.song_dir(sid)
    d.mkdir(parents=True, exist_ok=True)
    try:
        tmp_media = d / f"media{ext}"
        if move:
            shutil.move(str(src), tmp_media)
        else:
            shutil.copy2(src, tmp_media)
        info = audio.probe(tmp_media)
        if not info["has_audio"] or info["duration"] < 3:
            raise ValueError("Filen har ingen lyd eller er for kort")
        if info["duration"] > MAX_SONG_SECONDS:
            raise ValueError(f"Filen er længere end {MAX_SONG_SECONDS // 60} minutter")
        audio.extract_backing(tmp_media, d / "backing.wav")
        key = keydetect.detect_key(d / "backing.wav")
        stem = Path(original_name or src.name).stem
        g_title, g_artist = guess_title_artist(stem)
        title = (title or g_title).strip()[:120] or "Ukendt sang"
        artist = (artist if artist is not None else g_artist).strip()[:120]
        if not artist and info.get("tags", {}).get("artist"):
            artist = info["tags"]["artist"].strip()[:120]
        fname = _unique(d, _media_name(title, artist, ext))
        tmp_media.rename(d / fname)
        song = {
            "id": sid,
            "title": title,
            "artist": artist,
            "file": fname,
            "ext": ext,
            "has_video": bool(info["has_video"]),
            "genre": genre_from_tag(info.get("tags", {}).get("genre", "")),
            "type": type_from_name(stem),
            "folders": [],
            "duration": round(info["duration"], 2),
            "key": {**key, "source": "auto"},
            "added": now(),
            "size": (d / fname).stat().st_size,
        }
        store.save_song(song)
        return song
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise


def update_song(store: Store, sid: str, title: str | None, artist: str | None, tonic, mode, genre: str | None = None, type_: str | None = None) -> dict:
    with store.lock:
        s = store.songs[sid]
        d = store.song_dir(sid)
        if title is not None and title.strip():
            s["title"] = title.strip()[:120]
        if artist is not None:
            s["artist"] = artist.strip()[:120]
        if genre is not None:
            s["genre"] = genre if genre in GENRES else ""
        if type_ is not None:
            s["type"] = type_ if type_ in TYPES else ""
        new_name = _unique(d, _media_name(s["title"], s["artist"], s["ext"]), own=d / s["file"])
        if new_name != s["file"]:
            (d / s["file"]).rename(d / new_name)  # filen følger navnet fremover
            s["file"] = new_name
        if mode in ("major", "minor", "chromatic"):
            s["key"] = {"tonic": int(tonic or 0) % 12, "mode": mode, "confidence": 1.0, "source": "manual"}
        s.pop("_hay", None)
        store.save_song(s)
        return s


def redetect_key(store: Store, sid: str) -> dict:
    d = store.song_dir(sid)
    key = keydetect.detect_key(d / "backing.wav")
    s = store.songs[sid]
    s["key"] = {**key, "source": "auto"}
    store.save_song(s)
    return s


def make_demo(store: Store) -> dict | None:
    """Kort øvelsessang (C-dur akkorder og rytme), så man kan teste uden import."""
    if store.db.get("demo_created"):
        return None
    store.db["demo_created"] = True
    store.save_db()
    if any(s.get("demo") for s in store.songs.values()):
        return None
    sr = audio.SR
    bpm = 96
    beat = 60 / bpm
    bars = [
        [261.63, 329.63, 392.0],   # C
        [196.0, 246.94, 392.0],    # G
        [220.0, 261.63, 329.63],   # Am
        [174.61, 220.0, 261.63],   # F
    ] * 4
    bass = [65.41, 98.0, 110.0, 87.31] * 4
    n_bar = int(4 * beat * sr)
    out = np.zeros(n_bar * len(bars) + sr)
    t_bar = np.arange(n_bar) / sr
    for i, (ch, b) in enumerate(zip(bars, bass)):
        seg = np.zeros(n_bar)
        for f in ch:
            seg += np.sin(2 * np.pi * f * t_bar) + 0.3 * np.sin(2 * np.pi * 2 * f * t_bar)
        seg *= 0.06 * (0.6 + 0.4 * np.exp(-t_bar * 1.5))
        seg += 0.16 * np.sin(2 * np.pi * b * t_bar) * np.exp(-((t_bar % beat)) * 3.0)
        # blød hi-hat på hvert halve slag
        rng = np.random.default_rng(i)
        for k in range(8):
            s = int(k * beat / 2 * sr)
            L = int(0.05 * sr)
            click = rng.standard_normal(L) * np.exp(-np.arange(L) / (0.008 * sr)) * 0.05
            seg[s : s + L] += click[: len(seg[s : s + L])]
        out[i * n_bar : i * n_bar + n_bar] += seg
    out = np.clip(out, -0.95, 0.95)
    sid = new_id()
    d = store.song_dir(sid)
    d.mkdir(parents=True, exist_ok=True)
    fname = "Øvelse - Prøvesang.wav"
    audio.write_wav(d / fname, np.stack([out, out], 1))
    shutil.copy2(d / fname, d / "backing.wav")
    song = {
        "id": sid, "title": "Prøvesang", "artist": "Øvelse", "file": fname, "ext": ".wav", "has_video": False,
        "duration": round(len(out) / sr, 2), "key": {"tonic": 0, "mode": "major", "confidence": 1.0, "source": "manual"},
        "added": now(), "size": (d / fname).stat().st_size, "demo": True,
    }
    store.save_song(song)
    return song
