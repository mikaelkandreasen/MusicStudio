"""Lydhjælpere: læsning/skrivning af WAV, ffmpeg-kald og simple konverteringer."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from math import gcd

SR = 44100  # internt samplerate for alt der mixes


class AudioError(RuntimeError):
    pass


def run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except FileNotFoundError as e:  # ffmpeg mangler
        raise AudioError(f"Værktøj mangler: {cmd[0]}") from e
    except subprocess.TimeoutExpired as e:
        raise AudioError("Lydbehandling tog for lang tid") from e
    if p.returncode != 0:
        tail = p.stderr.decode("utf-8", "replace")[-600:]
        raise AudioError(f"{cmd[0]} fejlede: {tail}")
    return p


def probe(path: Path) -> dict:
    """Returnerer {duration, has_video, has_audio}."""
    p = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], 60)
    info = json.loads(p.stdout or b"{}")
    streams = info.get("streams", [])
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    has_video = any(
        s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")
        for s in streams
    )
    dur = float((info.get("format") or {}).get("duration") or 0.0)
    tags = {}
    for src in [s.get("tags") or {} for s in streams] + [(info.get("format") or {}).get("tags") or {}]:
        for k, v in src.items():
            tags.setdefault(str(k).lower(), str(v))
    return {"duration": dur, "has_video": has_video, "has_audio": has_audio, "tags": tags}


def extract_backing(src: Path, dst: Path) -> None:
    """Udtræk lyden som 44,1 kHz stereo 16-bit WAV."""
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)])


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return data, sr


def to_mono(x: np.ndarray) -> np.ndarray:
    if x.ndim == 1:
        return x
    return x.mean(axis=1)


def resample(x: np.ndarray, sr_in: int, sr_out: int = SR) -> np.ndarray:
    if sr_in == sr_out:
        return x
    g = gcd(sr_in, sr_out)
    return resample_poly(x, sr_out // g, sr_in // g, axis=0).astype(np.float32)


def write_wav(path: Path, data: np.ndarray, sr: int = SR, subtype: str = "PCM_16") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    sf.write(str(tmp), np.clip(data, -1.0, 1.0), sr, subtype=subtype, format="WAV")
    tmp.replace(path)


def to_mp3(src_wav: Path, dst_mp3: Path, bitrate: str = "192k") -> None:
    tmp = dst_mp3.with_suffix(".tmp.mp3")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src_wav), "-codec:a", "libmp3lame", "-b:a", bitrate, str(tmp)])
    tmp.replace(dst_mp3)


def ffmpeg_filter(src: Path, dst: Path, af: str) -> None:
    """Kør ét lydfilter-kæde-trin fra WAV til WAV (44,1 kHz bevares)."""
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af, "-c:a", "pcm_s16le", str(dst)])


def vocal_reduce(src: Path, dst: Path) -> bool:
    """Dæmp sangstemmen: stemmen ligger typisk i midten, så siden (L-R) beholdes, og bassen under 150 Hz beholdes.
    Giver False, hvis lyden er (næsten) mono, fordi stemmen så ikke kan skilles fra."""
    from scipy.signal import butter, sosfiltfilt
    x, sr = read_wav(src)
    if x.shape[1] < 2:
        return False
    m, s = (x[:, 0] + x[:, 1]) / 2, (x[:, 0] - x[:, 1]) / 2
    if float(np.sqrt(np.mean(s ** 2))) < 0.02 * max(float(np.sqrt(np.mean(m ** 2))), 1e-9):
        return False
    lo = butter(4, 150, "lowpass", fs=sr, output="sos")
    hi = butter(4, 150, "highpass", fs=sr, output="sos")
    low, side = sosfiltfilt(lo, m), sosfiltfilt(hi, s)
    out = np.stack([low + side, low - side], axis=1).astype("float32")
    peak, ref = float(np.max(np.abs(out))) or 1.0, float(np.max(np.abs(x))) or 1.0
    out *= min(4.0, ref * 0.9 / peak)
    sf.write(str(dst), out, sr, subtype="PCM_16")
    return True
