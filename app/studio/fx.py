"""Stemmeeffekter i numpy/scipy: EQ, kor, ekko, rumklang, robot-kam og tremolo.
Alle funktioner arbejder ved 44,1 kHz og returnerer float32."""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, fftconvolve, lfilter, sosfilt

SR = 44100


def highpass(x: np.ndarray, fc: float = 80.0, fs: int = SR) -> np.ndarray:
    sos = butter(2, fc / (fs / 2), btype="highpass", output="sos")
    return sosfilt(sos, x, axis=0).astype(np.float32)


def peaking(x: np.ndarray, f0: float, gain_db: float, q: float = 0.9, fs: int = SR) -> np.ndarray:
    """RBJ-peakingfilter (til lidt luft/nærvær i stemmen)."""
    if abs(gain_db) < 0.05:
        return x
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / fs
    alpha = np.sin(w0) / (2 * q)
    b = [1 + alpha * A, -2 * np.cos(w0), 1 - alpha * A]
    a = [1 + alpha / A, -2 * np.cos(w0), 1 - alpha / A]
    return lfilter(np.array(b) / a[0], np.array(a) / a[0], x, axis=0).astype(np.float32)


def reverb(x: np.ndarray, decay_s: float, wet: float, predelay_ms: float = 18.0, fs: int = SR, seed: int = 7) -> np.ndarray:
    """Mono ind -> stereo ud. Syntetisk rum: eksponentielt henfaldende støj med dæmpede højder."""
    if wet <= 0.001:
        return np.stack([x, x], axis=1)
    n_ir = int(min(decay_s * 1.2, 4.0) * fs)
    t = np.arange(n_ir) / fs
    env = np.exp(-6.9 * t / max(decay_s, 0.05))
    out = []
    lp = butter(2, 7000 / (fs / 2), output="sos")
    for ch in range(2):
        rng = np.random.default_rng(seed + ch * 101)
        ir = rng.standard_normal(n_ir) * env
        # højderne dør hurtigere end bassen
        ir = sosfilt(lp, ir)
        ir[: int(predelay_ms / 1000 * fs)] = 0.0
        pre = int(predelay_ms / 1000 * fs)
        ir = np.concatenate([np.zeros(pre), ir[: n_ir - pre]]) if pre < n_ir else ir
        ir /= np.sqrt(np.sum(ir**2)) + 1e-9
        rev = fftconvolve(x.astype(np.float64), ir, mode="full")
        out.append(rev)
    L = len(out[0])
    dry = np.pad(x, (0, L - len(x)))
    stereo = np.stack(
        [dry * (1.0 - 0.3 * wet) + wet * out[0], dry * (1.0 - 0.3 * wet) + wet * out[1]],
        axis=1,
    )
    return stereo.astype(np.float32)


def delay(x: np.ndarray, ms: float, feedback: float, wet: float, fs: int = SR) -> np.ndarray:
    if wet <= 0.001 or ms <= 0:
        return x
    d = int(ms / 1000 * fs)
    taps = 5
    n = len(x)
    pad = d * taps
    out = np.concatenate([x, np.zeros((pad,) + x.shape[1:], dtype=x.dtype)], axis=0)
    for k in range(1, taps + 1):
        g = wet * (feedback ** (k - 1))
        if g < 0.01:
            break
        out[k * d : k * d + n] += g * x
    return out.astype(np.float32)


def _mod_delay(x: np.ndarray, base_ms: float, depth_ms: float, rate_hz: float, phase: float, fs: int = SR) -> np.ndarray:
    n = len(x)
    t = np.arange(n) / fs
    d = (base_ms + depth_ms * np.sin(2 * np.pi * rate_hz * t + phase)) / 1000 * fs
    idx = np.arange(n) - d
    return np.interp(idx, np.arange(n), x, left=0.0, right=0.0)


def chorus(x_stereo: np.ndarray, wet: float, fs: int = SR) -> np.ndarray:
    if wet <= 0.001:
        return x_stereo
    L = x_stereo[:, 0]
    R = x_stereo[:, 1]
    v1 = _mod_delay(L, 18.0, 5.0, 0.7, 0.0, fs)
    v2 = _mod_delay(R, 24.0, 6.0, 0.55, 2.1, fs)
    out = np.stack([L + wet * v1, R + wet * v2], axis=1)
    return out.astype(np.float32)


def comb(x: np.ndarray, ms: float, g: float, fs: int = SR) -> np.ndarray:
    """Metallisk 'robot'-klang: kort tilbagekoblet forsinkelse."""
    if g <= 0.001:
        return x
    d = max(1, int(ms / 1000 * fs))
    a = np.zeros(d + 1)
    a[0] = 1.0
    a[d] = -g
    y = lfilter([1.0], a, x, axis=0)
    return (y * (1.0 - 0.5 * g)).astype(np.float32)


def tremolo(x: np.ndarray, rate: float, depth: float, fs: int = SR) -> np.ndarray:
    if depth <= 0.001:
        return x
    t = np.arange(len(x)) / fs
    lfo = 1.0 - depth * (0.5 + 0.5 * np.sin(2 * np.pi * rate * t))
    if x.ndim == 2:
        lfo = lfo[:, None]
    return (x * lfo).astype(np.float32)


def bandpass(x: np.ndarray, lo: float, hi: float, fs: int = SR) -> np.ndarray:
    sos = butter(2, [lo / (fs / 2), min(hi, fs / 2 - 100) / (fs / 2)], btype="bandpass", output="sos")
    return sosfilt(sos, x, axis=0).astype(np.float32)


def saturate(x: np.ndarray, drive: float) -> np.ndarray:
    """Blød forvrængning (tanh). Niveauet holdes nogenlunde ens."""
    if drive <= 0.001:
        return x
    k = 1.0 + 6.0 * drive
    return (np.tanh(x * k) / np.tanh(k) * 0.9).astype(np.float32)


def apply_chain(mono: np.ndarray, p: dict) -> np.ndarray:
    """Mono ind -> stereo ud, efter parametrene i en forindstilling."""
    x = highpass(mono, 85.0)
    if p.get("band"):
        x = bandpass(x, p["band"][0], p["band"][1])
    if p.get("drive", 0.0) > 0:
        x = saturate(x, p["drive"])
    x = peaking(x, 3500.0, p.get("presence_db", 0.0), 0.9)
    x = peaking(x, 220.0, p.get("warmth_db", 0.0), 0.8)
    if p.get("comb_g", 0.0) > 0:
        x = comb(x, p.get("comb_ms", 8.0), p["comb_g"])
    if p.get("tremolo_depth", 0.0) > 0:
        x = tremolo(x, p.get("tremolo_rate", 6.0), p["tremolo_depth"])
    st = reverb(x, p.get("reverb_decay", 1.2), p.get("reverb_wet", 0.0), p.get("reverb_predelay", 18.0))
    st = chorus(st, p.get("chorus_wet", 0.0))
    st = delay(st, p.get("delay_ms", 0.0), p.get("delay_fb", 0.3), p.get("delay_wet", 0.0))
    return st
