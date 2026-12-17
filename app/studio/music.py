"""Valg for musikken i baggrunden: filtre, rum og toneart. Stemmen berøres ikke
(undtagen toneart, hvor skalaen til Auto-Tune flyttes med)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d

from . import audio

MUSIC: dict[str, dict] = {
    "original": {"label": "Som den er", "hint": "Musikken uden ændringer."},
    "stor_sal": {"label": "Stor sal", "hint": "Rumklang, som i en koncertsal.", "ff": "aecho=0.8:0.85:70|140:0.3|0.2"},
    "bas": {"label": "Ekstra bas", "hint": "Mere bump i bunden.", "ff": "bass=g=9:f=110:w=0.7,volume=0.85"},
    "vand": {"label": "Under vand", "hint": "Dæmpet, som under overfladen.", "ff": "lowpass=f=650,volume=1.4"},
    "radio": {"label": "Lille radio", "hint": "Tynd lyd fra en lille radio.", "ff": "highpass=f=300,lowpass=f=3400,volume=1.3"},
    "lofi": {"label": "Lo-fi", "hint": "Gammel og lidt krasset.", "ff": "highpass=f=150,lowpass=f=4500,acrusher=bits=8:mode=lin:aa=1:mix=0.35"},
    "bred": {"label": "Bred lyd", "hint": "Musikken fylder mere til siderne.", "ff": "stereowiden=delay=25:feedback=0.35:crossfeed=0.25:drymix=0.8"},
    "dukker": {"label": "Stemmen i front", "hint": "Musikken bliver lavere, når du synger.", "duck": True},
    "ned": {"label": "Toneart ned", "hint": "Lavere toneart, hvis sangen er for høj.", "shift": -2},
    "op": {"label": "Toneart op", "hint": "Højere toneart, hvis sangen er for lav.", "shift": 2},
}


def public_list() -> list[dict]:
    return [{"id": k, "label": v["label"], "hint": v["hint"]} for k, v in MUSIC.items()]


def shift_of(music: str) -> int:
    return int(MUSIC.get(music, {}).get("shift", 0))


def prepare_backing(src: Path, dst: Path, music: str) -> Path:
    """Returnér en fil med den valgte musikbehandling (gemmes, så den kun laves én gang)."""
    m = MUSIC.get(music)
    if m is None:
        raise KeyError(music)
    if not (m.get("ff") or m.get("shift")):
        return src
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return dst
    tmp = dst.with_suffix(".tmp.wav")
    if m.get("shift"):
        ratio = 2 ** (m["shift"] / 12)
        audio.ffmpeg_filter(src, tmp, f"rubberband=pitch={ratio:.6f}:pitchq=quality")
    else:
        audio.ffmpeg_filter(src, tmp, m["ff"])
    tmp.replace(dst)
    return dst


def duck(backing: np.ndarray, vocal_sum: np.ndarray, depth: float = 0.45, fs: int = audio.SR) -> np.ndarray:
    """Sænk musikken blødt, mens der synges."""
    n = len(backing)
    v = np.zeros(n, dtype=np.float64)
    m = min(n, len(vocal_sum))
    v[:m] = np.abs(vocal_sum[:m]).mean(axis=1) if vocal_sum.ndim == 2 else np.abs(vocal_sum[:m])
    env = uniform_filter1d(v, size=int(0.25 * fs), mode="nearest")
    env = np.clip(env / 0.04, 0.0, 1.0)
    env = uniform_filter1d(env, size=int(0.15 * fs), mode="nearest")
    gain = 1.0 - depth * env
    return (backing * gain[:, None]).astype(np.float32)
