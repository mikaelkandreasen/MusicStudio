"""Toneart-gæt ud fra backing track (Krumhansl-Schmuckler på kromagram)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.signal import resample_poly, stft

from . import audio

NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def chroma(y: np.ndarray, sr: int) -> np.ndarray:
    f, _, Z = stft(y, fs=sr, nperseg=4096, noverlap=2048, window="hann")
    mag = np.abs(Z)
    sel = (f >= 65) & (f <= 2100)
    f = f[sel]
    mag = mag[sel]
    midi = 69 + 12 * np.log2(f / 440.0)
    pc = np.mod(np.round(midi).astype(int), 12)
    out = np.zeros(12)
    # Dæmp meget kraftige frames, så en enkelt trommeslag ikke dominerer
    frame_w = 1.0 / (mag.sum(axis=0) + 1e-9)
    for k in range(12):
        out[k] = (mag[pc == k] * frame_w).sum()
    return out


def detect_key(wav_path: Path, max_seconds: float = 150.0) -> dict:
    """Returnerer {'tonic': 0-11, 'mode': 'major'|'minor', 'confidence': 0-1} eller mode 'chromatic'."""
    data, sr = audio.read_wav(wav_path)
    y = audio.to_mono(data)[: int(max_seconds * sr)]
    if len(y) < sr * 3 or float(np.max(np.abs(y))) < 1e-4:
        return {"tonic": 0, "mode": "chromatic", "confidence": 0.0}
    y = resample_poly(y, 1, 2)  # 22,05 kHz er rigeligt
    c = chroma(y, sr // 2)
    if c.sum() <= 0:
        return {"tonic": 0, "mode": "chromatic", "confidence": 0.0}
    best = (-2.0, 0, "major")
    scores = []
    for mode, prof in (("major", _MAJOR), ("minor", _MINOR)):
        for t in range(12):
            r = float(np.corrcoef(c, np.roll(prof, t))[0, 1])
            scores.append(r)
            if r > best[0]:
                best = (r, t, mode)
    scores = np.sort(np.array(scores))[::-1]
    gap = float(scores[0] - scores[1])
    conf = float(np.clip(0.5 * best[0] + 4.0 * gap, 0.0, 1.0))
    return {"tonic": int(best[1]), "mode": best[2], "confidence": round(conf, 2)}


def scale_mask(tonic: int | None, mode: str | None) -> np.ndarray:
    """Boolean-maske over 12 tonehøjdeklasser. Ukendt/kromatisk = alle toner."""
    if tonic is None or mode not in ("major", "minor"):
        return np.ones(12, dtype=bool)
    steps = [0, 2, 4, 5, 7, 9, 11] if mode == "major" else [0, 2, 3, 5, 7, 8, 10]
    m = np.zeros(12, dtype=bool)
    for s in steps:
        m[(tonic + s) % 12] = True
    return m


def key_label(tonic: int | None, mode: str | None) -> str:
    if tonic is None or mode not in ("major", "minor"):
        return "Ukendt"
    return f"{NOTE_NAMES[tonic % 12]} {'dur' if mode == 'major' else 'mol'}"
