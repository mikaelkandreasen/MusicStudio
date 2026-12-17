"""Pitch correction (naturlig og kraftig Auto-Tune) med WORLD-vocoderen.

Idéen: find grundtonen (f0) pr. 5 ms, flyt den mod nærmeste tilladte tone i sangens skala,
og syntetisér stemmen igen. Formanter (stemmens klang) bevares, så stemmen lyder som sig selv.
 - styrke (0-1): hvor langt mod målet vi går
 - tau_ms: hvor hurtigt. 0 = øjeblikkeligt (robot/T-Pain), 80-120 = naturligt (vibrato overlever)
"""
from __future__ import annotations

import numpy as np
import pyworld as pw
from scipy.ndimage import median_filter, uniform_filter1d

FRAME_MS = 5.0


def _hz_to_midi(f: np.ndarray) -> np.ndarray:
    return 69.0 + 12.0 * np.log2(f / 440.0)


def _midi_to_hz(m: np.ndarray) -> np.ndarray:
    return 440.0 * np.power(2.0, (m - 69.0) / 12.0)


def estimate_f0(y: np.ndarray, fs: int, floor: float = 80.0, ceil: float = 1000.0):
    y64 = np.ascontiguousarray(y, dtype=np.float64)
    f0, t = pw.dio(y64, fs, f0_floor=floor, f0_ceil=ceil, frame_period=FRAME_MS, speed=2)
    f0 = pw.stonemask(y64, f0, t, fs)
    return _clean_f0(f0), t


def _clean_f0(f0: np.ndarray) -> np.ndarray:
    """Fjern enkeltstående fejlramme og oktavspring (DIO's typiske fejl)."""
    f0 = f0.copy()
    voiced = f0 > 0
    if voiced.sum() < 5:
        return f0
    # Median over 5 frames (25 ms) på log-tonehøjde i stemte områder
    m = np.zeros_like(f0)
    m[voiced] = _hz_to_midi(f0[voiced])
    med = median_filter(np.where(voiced, m, np.nan_to_num(m)), size=5, mode="nearest")
    # Oktavspring: hvis en ramme afviger >9 halvtoner fra medianen, flyt den en eller flere oktaver
    dev = m - med
    fix = voiced & (np.abs(dev) > 9.0)
    m[fix] -= 12.0 * np.round(dev[fix] / 12.0)
    # Enkeltstående stemte rammer (< 4 i træk) fjernes
    run_start = None
    for i in range(len(voiced) + 1):
        v = voiced[i] if i < len(voiced) else False
        if v and run_start is None:
            run_start = i
        elif not v and run_start is not None:
            if i - run_start < 4:
                voiced[run_start:i] = False
            run_start = None
    out = np.zeros_like(f0)
    out[voiced] = _midi_to_hz(m[voiced])
    return out


def _nearest_allowed(midi: np.ndarray, mask: np.ndarray) -> np.ndarray:
    base = np.round(midi).astype(int)
    best = np.full(midi.shape, np.nan)
    best_d = np.full(midi.shape, 1e9)
    for off in range(-3, 4):
        cand = base + off
        ok = mask[np.mod(cand, 12)]
        d = np.abs(midi - cand)
        better = ok & (d < best_d)
        best = np.where(better, cand, best)
        best_d = np.where(better, d, best_d)
    return best


def _step_scale(notes: np.ndarray, mask: np.ndarray, steps: int) -> np.ndarray:
    """Flyt hver måltone `steps` trin op/ned i skalaen (til harmonistemmer)."""
    if steps == 0 or not mask.any():
        return notes
    out = notes.copy()
    direction = 1 if steps > 0 else -1
    for u in np.unique(notes[~np.isnan(notes)]):
        n, c = int(round(u)), abs(int(steps))
        while c > 0:
            n += direction
            if mask[n % 12]:
                c -= 1
        out[notes == u] = n
    return out


def correct_f0(f0: np.ndarray, mask: np.ndarray, strength: float, tau_ms: float, shift: float = 0.0, hyst: float = 0.18, steps: int = 0):
    """Returnerer ny f0-kurve."""
    out = f0.copy()
    idx = np.flatnonzero(f0 > 0)
    if idx.size == 0:
        return out
    midi = _hz_to_midi(f0[idx])
    cand = _nearest_allowed(midi, mask)
    # Hysterese: skift kun måltone, når tonen tydeligt er tættere på en ny tone
    target = cand.copy()
    cur = cand[0]
    prev_i = idx[0]
    for k in range(len(idx)):
        if idx[k] - prev_i > 1:  # ny stemt strækning: vælg frit
            cur = cand[k]
        elif cand[k] != cur and abs(midi[k] - cur) > abs(midi[k] - cand[k]) + hyst:
            cur = cand[k]
        target[k] = cur
        prev_i = idx[k]
    target = _step_scale(target, mask, steps)
    d = target - midi
    a = 1.0 if tau_ms <= 0.5 else 1.0 - np.exp(-FRAME_MS / tau_ms)
    ds = np.zeros_like(d)
    state = 0.0
    prev_i = -10
    for k in range(len(idx)):
        if idx[k] - prev_i > 1:
            state = d[k] if tau_ms <= 20 else 0.0
        state += a * (d[k] - state)
        ds[k] = state
        prev_i = idx[k]
    new_midi = midi + strength * ds + shift
    out[idx] = _midi_to_hz(new_midi)
    return out


def _warp_envelope(sp: np.ndarray, ratio: float) -> np.ndarray:
    """Formantskift: ratio>1 løfter formanterne (lysere/mindre stemme), <1 sænker dem."""
    if abs(ratio - 1.0) < 1e-3:
        return sp
    K = sp.shape[1]
    src = np.arange(K) / ratio
    i0 = np.clip(np.floor(src).astype(int), 0, K - 1)
    i1 = np.clip(i0 + 1, 0, K - 1)
    w = (src - i0).astype(sp.dtype)
    return sp[:, i0] * (1.0 - w) + sp[:, i1] * w


def process(
    y: np.ndarray,
    fs: int,
    mask: np.ndarray,
    strength: float = 0.8,
    tau_ms: float = 40.0,
    shift: float = 0.0,
    formant: float = 1.0,
    steps: int = 0,
    f0_floor: float = 80.0,
    f0_ceil: float = 1000.0,
) -> np.ndarray:
    """Pitch-korrigér en mono-vokal. Stavelser uden tone (s, t, k) bevares fra originalen."""
    y = np.asarray(y, dtype=np.float64)
    n = len(y)
    if n < fs // 2 or float(np.max(np.abs(y))) < 1e-4:
        return y.astype(np.float32)
    f0, t = estimate_f0(y, fs, f0_floor, f0_ceil)
    if (f0 > 0).sum() < 10:
        return y.astype(np.float32)
    new_f0 = correct_f0(f0, mask, strength, tau_ms, shift, steps=steps)
    y64 = np.ascontiguousarray(y)
    sp = pw.cheaptrick(y64, f0, t, fs)
    ap = pw.d4c(y64, f0, t, fs)
    sp = _warp_envelope(sp, formant)
    synth = pw.synthesize(np.ascontiguousarray(new_f0), np.ascontiguousarray(sp), np.ascontiguousarray(ap), fs, FRAME_MS)
    if len(synth) < n:
        synth = np.pad(synth, (0, n - len(synth)))
    synth = synth[:n]
    # Bland: stemte områder = syntese, øvrige = original (konsonanter, vejrtrækning)
    hop = int(round(fs * FRAME_MS / 1000.0))
    voiced = (f0 > 0).astype(np.float64)
    voiced = uniform_filter1d(voiced, size=5, mode="nearest")  # glat overgang
    frame_pos = np.arange(len(voiced)) * hop
    mix = np.interp(np.arange(n), frame_pos, voiced)
    mix = np.clip(mix * 1.5, 0.0, 1.0)  # lidt tidligere skift til syntese
    # Match niveau mellem syntese og original i stemte områder
    num = float(np.sqrt(np.mean((y * mix) ** 2)) + 1e-9)
    den = float(np.sqrt(np.mean((synth * mix) ** 2)) + 1e-9)
    gain = np.clip(num / den, 0.5, 2.0)
    out = synth * gain * mix + y * (1.0 - mix)
    return out.astype(np.float32)
