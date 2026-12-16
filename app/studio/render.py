"""Rendering: fra rå optagelse til færdig stemme (pitch + effekter) og samlet mix."""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from . import audio, fx, keydetect, pitch, presets

ENGINE_VERSION = "2"
Progress = Optional[Callable[[float, str], None]]


def _p(cb: Progress, v: float, msg: str) -> None:
    if cb:
        cb(max(0.0, min(1.0, v)), msg)


def params_key(preset: str, overrides: dict | None, tonic, mode, offset_ms: float, denoise: bool, src: Path) -> str:
    st = src.stat()
    blob = json.dumps(
        {
            "v": ENGINE_VERSION,
            "preset": preset,
            "o": {k: overrides.get(k) for k in ("strength", "tau_ms", "reverb_wet")} if overrides else {},
            "tonic": tonic,
            "mode": mode,
            "offset": round(float(offset_ms), 1),
            "dn": bool(denoise),
            "size": st.st_size,
            "mtime": int(st.st_mtime),
        },
        sort_keys=True,
    )
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


def _load_mono_44k(src: Path, offset_ms: float) -> np.ndarray:
    data, sr = audio.read_wav(src)
    y = audio.to_mono(data)
    y = audio.resample(y, sr, audio.SR)
    off = int(round(offset_ms / 1000.0 * audio.SR))
    if off > 0:
        y = y[off:]
    elif off < 0:
        y = np.pad(y, (-off, 0))
    return y.astype(np.float32)


def render_take(
    src: Path,
    dst: Path,
    preset: str,
    overrides: dict | None,
    tonic: int | None,
    mode: str | None,
    offset_ms: float,
    denoise: bool = True,
    progress: Progress = None,
) -> None:
    p = presets.resolve(preset, overrides)
    _p(progress, 0.02, "Åbner optagelsen")
    y = _load_mono_44k(src, offset_ms)
    if len(y) < audio.SR // 4:
        raise audio.AudioError("Optagelsen er for kort")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        if denoise:
            _p(progress, 0.06, "Fjerner baggrundsstøj")
            a, b = td / "a.wav", td / "b.wav"
            audio.write_wav(a, y)
            audio.ffmpeg_filter(a, b, "highpass=f=70,afftdn=nr=9:nf=-45")
            y = audio.to_mono(audio.read_wav(b)[0]).astype(np.float32)
        if p.get("pitch"):
            _p(progress, 0.12, "Retter tonerne")
            mask = keydetect.scale_mask(tonic, mode)
            y = pitch.process(
                y,
                audio.SR,
                mask,
                strength=p["strength"],
                tau_ms=p["tau_ms"],
                shift=p.get("shift", 0.0),
                formant=p.get("formant", 1.0),
            )
        _p(progress, 0.7, "Tilføjer rum og effekter")
        st = fx.apply_chain(y, p)
        comp = presets.COMP.get(p.get("comp", 0))
        if comp:
            _p(progress, 0.85, "Udjævner lydstyrken")
            a, b = td / "c.wav", td / "d.wav"
            audio.write_wav(a, st, subtype="PCM_24")
            audio.ffmpeg_filter(a, b, comp)
            st = audio.read_wav(b)[0]
        audio.write_wav(dst, st, audio.SR)
    _p(progress, 0.95, "Færdig med stemmen")


def render_mix(
    backing: Optional[Path],
    vocals: list[tuple[Path, float]],
    dst: Path,
    backing_gain: float = 0.8,
    progress: Progress = None,
) -> None:
    """vocals = [(fx_wav, gain)]. Alt er 44,1 kHz stereo."""
    _p(progress, 0.96, "Blander sang og stemme")
    tracks: list[np.ndarray] = []
    if backing is not None and backing.exists():
        b, sr = audio.read_wav(backing)
        b = audio.resample(b, sr, audio.SR)
        if b.shape[1] == 1:
            b = np.repeat(b, 2, axis=1)
        tracks.append(b[:, :2] * float(backing_gain))
    for path, gain in vocals:
        v, sr = audio.read_wav(path)
        v = audio.resample(v, sr, audio.SR)
        if v.shape[1] == 1:
            v = np.repeat(v, 2, axis=1)
        tracks.append(v[:, :2] * float(gain))
    if not tracks:
        raise audio.AudioError("Ingen spor at blande")
    n = max(len(t) for t in tracks)
    mix = np.zeros((n, 2), dtype=np.float32)
    for t in tracks:
        mix[: len(t)] += t
    peak = float(np.max(np.abs(mix)))
    if peak > 0.97:
        mix *= 0.97 / peak
    audio.write_wav(dst, mix, audio.SR)
    _p(progress, 1.0, "Klar")
