"""Syntetisk 'stemme' til tests: harmonisk signal med formanter, vibrato og bevidst forkerte toner."""
import numpy as np
from scipy.signal import lfilter


def voice(notes, dur, fs=44100, detune_cents=None, vib_cents=25, seed=0):
    rng = np.random.default_rng(seed)
    n = int(dur * fs)
    m = np.concatenate([np.full(n, notes[i] + (detune_cents[i] if detune_cents else rng.uniform(-45, 45)) / 100) for i in range(len(notes))])
    t = np.arange(len(m)) / fs
    m = m + vib_cents / 100 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t % dur) / 0.3, 0, 1)
    f = 440 * 2 ** ((m - 69) / 12)
    ph = 2 * np.pi * np.cumsum(f) / fs
    sig = sum(np.sin(h * ph) / h**1.2 for h in range(1, 30))

    def reson(x, fc, bw):
        r = np.exp(-np.pi * bw / fs)
        th = 2 * np.pi * fc / fs
        return lfilter([1 - r], [1, -2 * r * np.cos(th), r * r], x)

    y = reson(sig, 700, 90) + 0.6 * reson(sig, 1200, 110) + 0.3 * reson(sig, 2600, 160)
    env = np.ones_like(y)
    k = int(0.05 * fs)
    for i in range(len(notes)):
        seg = env[i * n : (i + 1) * n]
        seg[:k] *= np.linspace(0, 1, k)
        seg[-k:] *= np.linspace(1, 0, k)
    y *= env
    y += 0.002 * rng.standard_normal(len(y))
    return (y / np.max(np.abs(y)) * 0.5).astype(np.float32)
