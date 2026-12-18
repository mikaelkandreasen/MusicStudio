"""Beat-forslag til en stemme: tonearten findes ud fra sangen, akkorderne vælges efter hvad der passer, og beatet laves af syntetiske lyde."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from scipy.signal import lfilter, butter, sosfilt

from . import audio, keydetect, pitch

SR = audio.SR
NOTE = keydetect.NOTE_NAMES
MIN_BPM, MAX_BPM = 60, 160

# (rod i halvtoner fra grundtonen, kvalitet) pr. takt, fire takter ad gangen
PROGRESSIONS = {
    "major": [
        ("I–V–vi–IV", [(0, "M"), (7, "M"), (9, "m"), (5, "M")]),
        ("vi–IV–I–V", [(9, "m"), (5, "M"), (0, "M"), (7, "M")]),
        ("I–vi–IV–V", [(0, "M"), (9, "m"), (5, "M"), (7, "M")]),
        ("I–IV–vi–V", [(0, "M"), (5, "M"), (9, "m"), (7, "M")]),
        ("I–iii–IV–V", [(0, "M"), (4, "m"), (5, "M"), (7, "M")]),
    ],
    "minor": [
        ("i–VI–III–VII", [(0, "m"), (8, "M"), (3, "M"), (10, "M")]),
        ("i–VII–VI–VII", [(0, "m"), (10, "M"), (8, "M"), (10, "M")]),
        ("i–iv–VII–III", [(0, "m"), (5, "m"), (10, "M"), (3, "M")]),
        ("i–VI–iv–v", [(0, "m"), (8, "M"), (5, "m"), (7, "m")]),
        ("i–III–VII–VI", [(0, "m"), (3, "M"), (10, "M"), (8, "M")]),
    ],
}

STYLES = {
    "pop": {"label": "Pop", "hint": "Lyst og tydeligt, med fast trommer og bløde flader"},
    "hiphop": {"label": "Hiphop", "hint": "Sløvt groove med dyb bas"},
    "lofi": {"label": "Lo-fi", "hint": "Blødt og lidt støvet, til at slappe af til"},
    "dance": {"label": "Dance", "hint": "Fire slag i takten og hakkede akkorder"},
    "ballade": {"label": "Ballade", "hint": "Klaver og bløde strygere, næsten uden trommer"},
    "rock": {"label": "Rock", "hint": "Kraftige guitarakkorder og hård trommer"},
    "trap": {"label": "Trap", "hint": "Lange bastoner og hurtige hi-hats"},
    "disco": {"label": "Disco", "hint": "Dansende bas og rytmiske stød"},
    "dakkedak": {"label": "Dakke dak", "hint": "Bum på hvert slag, dak imellem og hårde rave-stød"},
}
ORDER = ["pop", "dance", "hiphop", "ballade", "lofi", "rock", "disco", "trap", "dakkedak"]


def chord_name(tonic: int, root: int, q: str) -> str:
    return NOTE[(tonic + root) % 12] + ("m" if q == "m" else "")


def clamp_bpm(bpm) -> int:
    return int(max(MIN_BPM, min(MAX_BPM, round(float(bpm)))))


# ----------------------------------------------------------------- klik til optagelsen
def click_track(bpm: int, seconds: float = 240.0) -> np.ndarray:
    """Ét takt (4 slag) tæller ind, og derefter fortsætter klikket. Første slag i hver takt er kraftigere."""
    beat = 60.0 / bpm
    n = int((seconds + beat * 4) * SR)
    y = np.zeros(n, np.float32)
    t = np.arange(int(0.03 * SR)) / SR
    for i in range(int(seconds / beat) + 4):
        f, g = (1500.0, 0.9) if i % 4 == 0 else (1000.0, 0.6)
        s = (np.sin(2 * np.pi * f * t) * np.exp(-t * 90) * g).astype(np.float32)
        p = int(i * beat * SR)
        if p + len(s) > n:
            break
        y[p:p + len(s)] += s
    return y


# ----------------------------------------------------------------- analyse af stemmen
def analyze_vocal(y: np.ndarray, bpm: int) -> dict:
    """y er stemmen i 44,1 kHz mono, lagt så t=0 er første slag i indtællingen. Returnerer toneart og forslag til akkorder."""
    f0, t = pitch.estimate_f0(y, SR)
    voiced = f0 > 0
    if voiced.sum() * pitch.FRAME_MS / 1000.0 < 2.0:
        raise audio.AudioError("Der er for lidt sang til at finde en toneart. Syng mindst nogle sekunder.")
    midi = 69 + 12 * np.log2(f0[voiced] / 440.0)
    pcs = np.mod(np.round(midi).astype(int), 12)
    hist = np.bincount(pcs, minlength=12).astype(float)
    best = (-2.0, 0, "major")
    for mode, prof in (("major", keydetect._MAJOR), ("minor", keydetect._MINOR)):
        for tn in range(12):
            r = float(np.corrcoef(hist, np.roll(prof, tn))[0, 1])
            if r > best[0]:
                best = (r, tn, mode)
    _, tonic, mode = best

    bar_s = 4 * 60.0 / bpm
    frame_s = pitch.FRAME_MS / 1000.0
    bar_of = (np.arange(len(f0)) * frame_s // bar_s).astype(int)
    nbars = int(bar_of.max()) + 1
    per_bar = np.zeros((nbars, 12))
    vb, vp = bar_of[voiced], pcs
    np.add.at(per_bar, (vb, vp), 1.0)
    total = float(per_bar.sum()) or 1.0

    scored = []
    for name, prog in PROGRESSIONS[mode]:
        s = 0.0
        for b in range(nbars):
            if per_bar[b].sum() == 0:
                continue
            root, q = prog[(b - 1) % 4]
            r = (tonic + root) % 12
            third = (r + (3 if q == "m" else 4)) % 12
            fifth = (r + 7) % 12
            s += per_bar[b, r] + 0.9 * per_bar[b, third] + 0.9 * per_bar[b, fifth]
        scored.append((s / total, name, prog))
    scored.sort(key=lambda x: -x[0])
    return {
        "tonic": tonic, "mode": mode, "bars": nbars,
        "progressions": [
            {"name": n, "chords": [chord_name(tonic, r, q) for r, q in p], "fit": round(float(min(1.0, f)), 2), "prog": p}
            for f, n, p in scored
        ],
    }


def suggestions(an: dict, bpm: int) -> list[dict]:
    """Ni stilarter, fordelt på de tre akkordrækker, der passer bedst."""
    top = an["progressions"][:3]
    out = []
    for i, style in enumerate(ORDER):
        p = top[i % len(top)]
        out.append({
            "id": style, "label": STYLES[style]["label"], "hint": STYLES[style]["hint"], "bpm": bpm,
            "chords": " – ".join(p["chords"]), "numerals": p["name"], "fit": p["fit"], "prog": p["prog"],
        })
    return out


# ----------------------------------------------------------------- lyde
def _env(n: int, decay: float) -> np.ndarray:
    return np.exp(-np.arange(n) / SR * decay).astype(np.float32)


def _lp(x: np.ndarray, hz: float) -> np.ndarray:
    return sosfilt(butter(2, hz, "lowpass", fs=SR, output="sos"), x).astype(np.float32)


def _bp(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return sosfilt(butter(2, [lo, hi], "bandpass", fs=SR, output="sos"), x).astype(np.float32)


_RNG = np.random.default_rng(7)


def kick(deep: float = 1.0) -> np.ndarray:
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) * _env(n, 9 / deep)).astype(np.float32)


def snare(tone: float = 0.5, decay: float = 18.0) -> np.ndarray:
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    noise = _bp(_RNG.standard_normal(n).astype(np.float32), 1500, 9000)
    return (0.8 * noise * _env(n, decay) + tone * np.sin(2 * np.pi * 190 * t) * _env(n, 30)).astype(np.float32)


def clap() -> np.ndarray:
    n = int(0.25 * SR)
    noise = _bp(_RNG.standard_normal(n).astype(np.float32), 1000, 6000)
    e = _env(n, 22)
    for k in (0.012, 0.024):
        e[int(k * SR):] += 0.6 * _env(n - int(k * SR), 22)
    return (noise * e * 0.5).astype(np.float32)


def hat(open_: bool = False) -> np.ndarray:
    n = int((0.22 if open_ else 0.06) * SR)
    noise = sosfilt(butter(2, 7000, "highpass", fs=SR, output="sos"), _RNG.standard_normal(n)).astype(np.float32)
    return noise * _env(n, 12 if open_ else 70) * 0.35


def tone(midi: float, dur: float, kind: str) -> np.ndarray:
    """kind: pad, keys, pluck, saw, bass, sub"""
    f = 440.0 * 2 ** ((midi - 69) / 12)
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "sub":  # 808
        fg = f * (1 + 0.6 * np.exp(-t * 40))
        y = np.sin(2 * np.pi * np.cumsum(fg) / SR) * _env(n, 1.6)
        return np.tanh(2.2 * y).astype(np.float32) * 0.6
    if kind == "bass":
        y = np.zeros(n)
        for k in range(1, 6):
            y += np.sin(2 * np.pi * f * k * t) / k ** 1.4
        return (y * np.minimum(1, t * 200) * _env(n, 3.0)).astype(np.float32) * 0.5
    nh = max(1, min(14, int(4500 / f)))
    y = np.zeros(n)
    if kind == "pad":
        for d in (-0.004, 0.0, 0.004):
            for k in range(1, nh + 1):
                y += np.sin(2 * np.pi * f * (1 + d) * k * t) / k
        y *= np.minimum(1, t * 6) * np.minimum(1, (dur - t) * 6 + 0.0)
        return (y * 0.12).astype(np.float32)
    if kind == "keys":
        for k in range(1, min(nh, 6) + 1):
            y += np.sin(2 * np.pi * f * k * t) / k ** 1.8 * np.exp(-t * (1.5 + k))
        return (y * np.minimum(1, t * 300) * 0.35).astype(np.float32)
    if kind == "pluck":
        for k in range(1, nh + 1):
            y += np.sin(2 * np.pi * f * k * t) / k * np.exp(-t * (4 + 2.5 * k))
        return (y * 0.3).astype(np.float32)
    # saw: guitar-agtig, mættet
    for k in range(1, nh + 1):
        y += np.sin(2 * np.pi * f * k * t) / k
    return (np.tanh(1.6 * y * 0.5) * np.minimum(1, t * 300) * _env(n, 1.2) * 0.3).astype(np.float32)


def _notes(prog_chord, tonic: int):
    root, q = prog_chord
    r = 48 + (tonic + root) % 12
    return r, [r, r + (3 if q == "m" else 4), r + 7]


# ----------------------------------------------------------------- instrumenter, der kan slås til og fra
INSTRUMENTS = [
    ("trommer", "Trommer"), ("flere_trommer", "Flere trommer"), ("bas", "Synth-bas"), ("elbas", "Elektrisk bas"),
    ("elguitar", "Elektrisk guitar"), ("guitar", "Almindelig guitar"), ("dakkebas", "Dakke dak-bas"), ("beatbox", "Beatbox"), ("akkorder", "Akkorder og keys"),
]
DEFAULT_INST = ("trommer", "bas", "akkorder")
_INST_KEYS = {k for k, _ in INSTRUMENTS}


def parse_inst(s) -> tuple:
    """Gør en kommasepareret liste til en sorteret tuple af kendte instrumenter. Tom eller manglende giver standardmixet."""
    if s is None or s == "":
        return tuple(sorted(DEFAULT_INST))
    if isinstance(s, str):
        s = s.split(",")
    out = sorted({x.strip() for x in s if x.strip() in _INST_KEYS})
    return tuple(out)


def inst_key(inst: tuple) -> str:
    return "std" if inst == tuple(sorted(DEFAULT_INST)) else "-".join(inst) or "stille"


def _ks(midi: float, dur: float, bright: float = 0.5, gain: float = 0.996) -> np.ndarray:
    """Plukket streng (Karplus-Strong som filter): akustisk guitar og elektrisk bas."""
    f = 440.0 * 2 ** ((midi - 69) / 12)
    n = int(dur * SR)
    N = max(2, int(round(SR / f - 0.5)))
    x = np.zeros(n, np.float32)
    burst = _RNG.uniform(-1, 1, N).astype(np.float32)
    if bright < 1:
        burst = np.convolve(burst, np.ones(3) / 3, "same").astype(np.float32) * (1 - bright * 0.2)
    x[:N] = burst
    a = np.zeros(N + 2)
    a[0] = 1.0
    a[N] -= 0.5 * gain
    a[N + 1] -= 0.5 * gain
    y = lfilter([1.0], a, x).astype(np.float32)
    y *= np.minimum(1, np.arange(n) / SR * 400) * np.minimum(1, np.maximum(0, (dur - np.arange(n) / SR)) * 30)
    return y


_cache: dict = {}


def _cached(key, fn):
    if key not in _cache:
        if len(_cache) > 400:
            _cache.clear()
        _cache[key] = fn()
    return _cache[key]


def acoustic(midi: int, dur: float) -> np.ndarray:
    return _cached(("ag", midi, round(dur, 2)), lambda: _lp(_ks(midi, dur, 0.7, 0.997), 6500) * 0.9)


def ebass(midi: int, dur: float) -> np.ndarray:
    def mk():
        y = _ks(midi, dur, 0.2, 0.9985)
        y = _lp(y, 900) * 2.2
        t = np.arange(len(y)) / SR
        f = 440.0 * 2 ** ((midi - 69) / 12)
        y += np.sin(2 * np.pi * f * t) * np.exp(-t * 3.0) * 0.25  # grundtone, så den bærer på små højttalere
        return np.tanh(y * 1.2).astype(np.float32) * 0.8
    return _cached(("eb", midi, round(dur, 2)), mk)


def eguitar(midis: tuple, dur: float, mute: bool) -> np.ndarray:
    """Forvrænget guitarakkord (grund, kvint og oktav), med eller uden håndfladedæmpning."""
    def mk():
        n = int(dur * SR)
        t = np.arange(n) / SR
        y = np.zeros(n)
        for m in midis:
            f = 440.0 * 2 ** ((m - 69) / 12)
            for d in (-0.003, 0.003):
                for k in range(1, max(2, min(12, int(5000 / f))) + 1):
                    y += np.sin(2 * np.pi * f * (1 + d) * k * t) / k
        env = np.exp(-t * (28 if mute else 2.2)) * np.minimum(1, t * 400) * np.minimum(1, np.maximum(0, dur - t) * 40)
        y = np.tanh(5.0 * y / max(1, len(midis)) * env)  # kraftig forvrængning
        y = _lp(y.astype(np.float32), 3200)  # højttalerkabinet
        return (y * 0.38).astype(np.float32)
    return _cached(("eg", midis, round(dur, 2), mute), mk)


def tom(freq: float) -> np.ndarray:
    n = int(0.4 * SR)
    t = np.arange(n) / SR
    f = freq * (1 + 0.5 * np.exp(-t * 18))
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 9)
    y += 0.25 * _bp(_RNG.standard_normal(n).astype(np.float32), 800, 4000) * _env(n, 40)
    return y.astype(np.float32) * 0.9


def crash() -> np.ndarray:
    n = int(2.2 * SR)
    noise = sosfilt(butter(2, 4500, "highpass", fs=SR, output="sos"), _RNG.standard_normal(n)).astype(np.float32)
    return noise * _env(n, 2.2) * 0.35


def shaker() -> np.ndarray:
    n = int(0.05 * SR)
    noise = _bp(_RNG.standard_normal(n).astype(np.float32), 5500, 12000)
    return noise * np.minimum(1, np.arange(n) / SR * 400) * _env(n, 60) * 0.4


def tambourine() -> np.ndarray:
    n = int(0.18 * SR)
    noise = sosfilt(butter(2, 6000, "highpass", fs=SR, output="sos"), _RNG.standard_normal(n)).astype(np.float32)
    e = _env(n, 22)
    for k in (0.018, 0.034):
        e[int(k * SR):] += 0.7 * _env(n - int(k * SR), 22)
    return noise * e * 0.3


def bb_kick() -> np.ndarray:
    """Beatbox-bum: læberne popper, og stemmen falder hurtigt."""
    n = int(0.2 * SR)
    t = np.arange(n) / SR
    f = 52 + 90 * np.exp(-t * 35)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 16)
    pop = _bp(_RNG.standard_normal(n).astype(np.float32), 300, 1500) * _env(n, 220)
    return _lp((y + 0.5 * pop).astype(np.float32), 900) * 1.1


def bb_snare() -> np.ndarray:
    """Beatbox-pf: kort pust gennem tæt mund."""
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    noise = _bp(_RNG.standard_normal(n).astype(np.float32), 1800, 7500) * np.minimum(1, t * 800) * _env(n, 28)
    body = np.sin(2 * np.pi * 210 * t) * _env(n, 45) * 0.3
    pop = _bp(_RNG.standard_normal(n).astype(np.float32), 700, 2500) * _env(n, 300) * 0.5
    return (noise + body + pop).astype(np.float32) * 0.8


def bb_hat(open_: bool = False) -> np.ndarray:
    """Beatbox-ts (kort) eller tsss (åben)."""
    n = int((0.17 if open_ else 0.045) * SR)
    noise = sosfilt(butter(2, 6500, "highpass", fs=SR, output="sos"), _RNG.standard_normal(n)).astype(np.float32)
    return noise * np.minimum(1, np.arange(n) / SR * 600) * _env(n, 14 if open_ else 70) * 0.35


def bb_click() -> np.ndarray:
    """Beatbox-k: indadgående klik med tungen."""
    n = int(0.05 * SR)
    t = np.arange(n) / SR
    y = np.sin(2 * np.pi * 1100 * t * (1 + 0.6 * np.exp(-t * 90))) * _env(n, 110)
    y += _bp(_RNG.standard_normal(n).astype(np.float32), 2500, 4500) * _env(n, 150) * 0.7
    return y.astype(np.float32) * 0.6


def bb_roll(length: float = 0.4) -> np.ndarray:
    """Læbetrille, brrrr, der falder i tonehøjde."""
    n = int(length * SR)
    t = np.arange(n) / SR
    f = 180 - 70 * t / length
    saw = 2 * ((np.cumsum(f) / SR) % 1) - 1
    trill = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 32 * t))
    y = _bp((saw * trill).astype(np.float32), 200, 2200) * np.minimum(1, t * 60) * np.minimum(1, (length - t) * 25)
    return y.astype(np.float32) * 0.9


def bb_wub(length: float = 0.5) -> np.ndarray:
    """Beatbox-bas: wub-wub med stemmen, hvor filteret åbner og lukker."""
    n = int(length * SR)
    t = np.arange(n) / SR
    f = 62
    saw = 2 * ((f * t) % 1) - 1
    out = np.zeros(n, np.float32)
    seg = n // 8 + 1
    for i in range(0, n, seg):
        cut = 250 + 900 * (0.5 + 0.5 * np.sin(2 * np.pi * 4 * (i / SR)))
        out[i:i + seg] = _lp(saw[i:i + seg].astype(np.float32), cut)
    return np.tanh(out * 2.0) * np.minimum(1, t * 100) * np.minimum(1, (length - t) * 30) * 0.7


def dakke_bass(midi: int, dur: float) -> np.ndarray:
    """Kort, tung bas, som sidder mellem sparkene."""
    def mk():
        n = int(dur * SR)
        t = np.arange(n) / SR
        f = 440.0 * 2 ** ((midi - 69) / 12)
        saw = 2 * ((f * t) % 1) - 1
        y = _lp(saw.astype(np.float32), 700) + 0.9 * np.sin(2 * np.pi * f * t)
        y = np.tanh(y * 1.6) * np.minimum(1, t * 300) * np.exp(-t * 6) * np.minimum(1, np.maximum(0, dur - t) * 40)
        return (y * 0.75).astype(np.float32)
    return _cached(("db", midi, round(dur, 2)), mk)


def _guitar_notes(root: int, q: str) -> list[int]:
    """Åben stemning i guitarens leje (E2 til E4)."""
    r = root - 12
    while r < 40:
        r += 12
    while r > 52:
        r -= 12
    third = 3 if q == "m" else 4
    return [r, r + 7, r + 12, r + 12 + third, r + 19, r + 24]


# ----------------------------------------------------------------- mønstre (16 skridt pr. takt)
def _steps(*a):
    return set(a)


PATTERNS = {
    "pop": dict(kick=_steps(0, 8), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 8], bass_kind="bass", chord="pad", stab=_steps(0, 6, 8, 14), stab_kind="pluck", swing=0.0),
    "hiphop": dict(kick=_steps(0, 7, 10), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 10], bass_kind="sub", chord="pad", stab=_steps(0, 6), stab_kind="keys", swing=0.18),
    "lofi": dict(kick=_steps(0, 10), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 8], bass_kind="bass", chord="pad", stab=_steps(0, 5, 8, 13), stab_kind="keys", swing=0.2, soft=True),
    "dakkedak": dict(kick=_steps(0, 4, 8, 12), snare=_steps(), clap=_steps(4, 12), hat=_steps(*range(0, 16, 2)), ohat=_steps(2, 6, 10, 14), bass=[2, 6, 10, 14], bass_kind="bass", chord="pad", stab=_steps(0, 3, 6, 10, 12), stab_kind="saw", swing=0.0),
    "dance": dict(kick=_steps(0, 4, 8, 12), snare=_steps(), clap=_steps(4, 12), hat=_steps(2, 6, 10, 14), ohat=_steps(2, 6, 10, 14), bass=[2, 6, 10, 14], bass_kind="bass", chord="pad", stab=_steps(0, 3, 6, 10), stab_kind="pluck", swing=0.0),
    "ballade": dict(kick=_steps(0), snare=_steps(), hat=_steps(), bass=[0], bass_kind="bass", chord="pad", arp=True, swing=0.0),
    "rock": dict(kick=_steps(0, 8, 10), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 2, 4, 6, 8, 10, 12, 14], bass_kind="bass", chord=None, stab=_steps(0, 8, 12), stab_kind="saw", swing=0.0),
    "trap": dict(kick=_steps(0, 10), snare=_steps(), clap=_steps(8), hat=_steps(*range(16)), bass=[0, 10], bass_kind="sub", chord="pad", swing=0.0, roll=True),
    "disco": dict(kick=_steps(0, 4, 8, 12), snare=_steps(), clap=_steps(4, 12), hat=_steps(*range(16)), ohat=_steps(2, 6, 10, 14), bass=[0, 3, 4, 7, 8, 11, 12, 15], bass_kind="bass", octave=True, chord=None, stab=_steps(3, 6, 11, 14), stab_kind="pluck", swing=0.0),
}


EG_PAT = {  # (skridt, dæmpet)
    "rock": [(0, False), (2, True), (4, True), (6, True), (8, False), (10, True), (12, True), (14, True)],
    "pop": [(0, False), (3, True), (6, True), (8, False), (11, True), (14, True)],
    "ballade": [(0, False)],
    "dance": [(2, True), (6, True), (10, True), (14, True)],
    "dakkedak": [(2, True), (6, True), (10, True), (14, True)],
    "disco": [(2, True), (3, True), (6, True), (7, True), (10, True), (11, True), (14, True), (15, True)],
    "hiphop": [(0, False), (7, True), (10, True)],
    "lofi": [(0, False), (8, False)],
    "trap": [(0, False), (10, True)],
}
AG_PAT = {  # (skridt, retning)
    "pop": [(0, "d"), (4, "d"), (6, "u"), (10, "u"), (12, "d"), (14, "u")],
    "rock": [(0, "d"), (4, "d"), (6, "u"), (8, "d"), (12, "d"), (14, "u")],
    "ballade": "pick",
    "dance": [(0, "d"), (4, "d"), (8, "d"), (12, "d")],
    "dakkedak": [(0, "d"), (4, "d"), (8, "d"), (12, "d")],
    "disco": [(0, "d"), (2, "u"), (4, "d"), (6, "u"), (8, "d"), (10, "u"), (12, "d"), (14, "u")],
    "hiphop": [(0, "d"), (6, "u"), (8, "d")],
    "lofi": [(0, "d"), (6, "u"), (8, "d"), (14, "u")],
    "trap": [(0, "d"), (8, "d")],
}


def _extra_layers(style, p, inst, b, ch, root, tonic, at, step, bar, extra, ebs, egt, agt, snd, dbs, bbx) -> None:
    q = ch[1]
    if "flere_trommer" in inst:
        every4 = (b - 1) % 4 == 0
        if every4:
            _add(extra, crash(), at(0), 0.8)
        for s in (4, 12):
            _add(extra, tambourine(), at(s), 0.7)
        for s in range(1, 16, 2):  # sekstendedele på shaker, så der er mere puls
            _add(extra, shaker(), at(s), 0.55 if s % 4 == 1 else 0.4)
        for s in (7, 15):  # spøgelsesnoder på lilletrommen
            _add(extra, snd["s"], at(s), 0.22)
        if (b - 1) % 4 == 3:  # tom-fill i sidste slag hver fjerde takt
            for s, f in ((12, 190), (13, 190), (14, 140), (15, 100)):
                _add(extra, tom(f), at(s), 0.8)
    if "dakkebas" in inst:
        midi = root - 12
        while midi > 43:
            midi -= 12
        while midi < 28:
            midi += 12
        for s in (2, 6, 10, 14):  # "dak" mellem sparkene
            _add(dbs, dakke_bass(midi, step * 3.2 / SR), at(s), 0.95)
    if "beatbox" in inst:
        four = style in ("dakkedak", "dance", "disco")
        for s in ((0, 4, 8, 12) if four else (0, 8, 10)):
            _add(bbx, bb_kick(), at(s), 0.95)
        for s in (4, 12):
            _add(bbx, bb_snare(), at(s), 0.9)
        for s in (2, 6, 10):
            _add(bbx, bb_hat(), at(s), 0.7)
        _add(bbx, bb_hat(True), at(14), 0.6)
        for s in ((7, 15) if not four else (7,)):
            _add(bbx, bb_click(), at(s), 0.7)
        if (b - 1) % 4 == 3:
            _add(bbx, bb_roll(0.4), at(12), 0.8)
        elif (b - 1) % 4 == 1:
            _add(bbx, bb_wub(0.55), at(8), 0.7)
    if "elbas" in inst:
        steps = p["bass"] if len(p["bass"]) > 1 else [0]
        if style == "ballade":
            steps = [0, 8]
        for i, s in enumerate(steps):
            midi = root - 12 + (12 if p.get("octave") and i % 2 else 0)
            while midi > 43:
                midi -= 12
            while midi < 28:
                midi += 12
            dur = max(0.25, (step * (2 if len(steps) > 2 else 6)) / SR * 1.3)
            _add(ebs, ebass(midi, dur), at(s), 0.9 if s % 4 == 0 else 0.7)
    if "elguitar" in inst:
        r = root - 12
        while r < 40:
            r += 12
        while r > 52:
            r -= 12
        for s, mute in EG_PAT.get(style, EG_PAT["pop"]):
            long = (not mute) and style in ("rock", "ballade", "lofi", "hiphop", "trap")
            dur = (4 * 60.0 / (bar / SR * 60.0 / 4) ) if False else (bar / SR * (0.95 if style == "ballade" else 0.45 if long else 0.2))
            _add(egt, eguitar((r, r + 7, r + 12), dur if not mute else 0.16, mute), at(s), 0.9 if not mute else 0.65)
    if "guitar" in inst:
        notes = _guitar_notes(root, q)
        pat = AG_PAT.get(style, AG_PAT["pop"])
        if pat == "pick":
            order = [0, 1, 2, 3, 4, 3, 2, 1]
            for i, ix in enumerate(order):
                _add(agt, acoustic(notes[ix], 1.6), at(i * 2), 0.8)
        else:
            for s, d in pat:
                seq = notes if d == "d" else list(reversed(notes[1:5]))
                for k, m in enumerate(seq):
                    _add(agt, acoustic(m, 1.4 if s % 8 == 0 else 0.9), at(s) + int(k * 0.011 * SR), 0.7 if s % 4 == 0 else 0.5)


def _add(buf: np.ndarray, snd: np.ndarray, pos: int, g: float = 1.0) -> None:
    if pos < 0 or pos >= len(buf):
        return
    e = min(len(buf), pos + len(snd))
    buf[pos:e] += snd[: e - pos] * g


_DCBLOCK = butter(1, 20, "highpass", fs=44100, output="sos")


def render_beat(style: str, prog: list, tonic: int, bpm: int, seconds: float, inst=None) -> np.ndarray:
    """Stereo 44,1 kHz, som starter på første slag i indtællingen og varer mindst `seconds` (hele takter, plus en lang sidste akkord)."""
    p = PATTERNS[style]
    inst = set(parse_inst(inst))
    bar = int(4 * 60.0 / bpm * SR)
    step = bar / 16.0
    nbars = max(4, int(math.ceil(seconds * SR / bar)) + 1)
    n = nbars * bar + int(1.5 * SR)
    drums = np.zeros(n, np.float32)
    bass = np.zeros(n, np.float32)
    harm = np.zeros(n, np.float32)
    extra = np.zeros(n, np.float32)   # flere trommer
    ebs = np.zeros(n, np.float32)     # elektrisk bas
    egt = np.zeros(n, np.float32)     # elektrisk guitar
    agt = np.zeros(n, np.float32)     # almindelig guitar
    dbs = np.zeros(n, np.float32)     # dakke dak-bas
    bbx = np.zeros(n, np.float32)     # beatbox
    soft = 0.6 if p.get("soft") else 1.0
    snd = {"k": kick(), "s": snare(0.4 if style != "lofi" else 0.25), "c": clap(), "h": hat(), "o": hat(True)}
    for b in range(nbars):
        ch = prog[(b - 1) % 4]
        root, notes = _notes(ch, tonic)
        b0 = b * bar
        beat_bar = b >= 1 or True  # trommer og akkorder også i indtællingstakten, så beatet har en intro
        def at(s: int) -> int:
            sw = p["swing"] * step if s % 2 == 1 else 0.0
            return b0 + int(s * step + sw)
        for s in (p["kick"] if "trommer" in inst else ()):
            _add(drums, snd["k"], at(s), 0.9 * (soft if style == "ballade" else 1.0) * (0.5 if style == "ballade" else 1))
        for s in (p.get("snare", ()) if "trommer" in inst else ()):
            _add(drums, snd["s"], at(s), 0.75 * soft)
        for s in (p.get("clap", ()) if "trommer" in inst else ()):
            _add(drums, snd["c"], at(s), 0.8)
        for s in (p["hat"] if "trommer" in inst else ()):
            g = 0.6 if s % 4 else 0.9
            if p.get("roll") and s >= 12:
                g *= 0.8
            _add(drums, snd["h"], at(s), g * soft * (0.5 if style == "disco" else 1))
        for s in (p.get("ohat", ()) if "trommer" in inst else ()):
            _add(drums, snd["o"], at(s), 0.5)
        if p.get("roll") and "trommer" in inst:
            for s in (14, 15):  # hurtige hi-hat-ruller i enden af takten
                _add(drums, snd["h"], at(s) + int(step / 2), 0.5)
        blen = int((step * 2 if len(p["bass"]) > 2 else step * 6) )
        for i, s in enumerate(p["bass"] if "bas" in inst else ()):
            midi = root - 12 + (12 if p.get("octave") and i % 2 else 0)
            dur = 2.2 if p["bass_kind"] == "sub" else max(0.12, blen / SR * (1.0 if style != "ballade" else 6))
            _add(bass, tone(midi, dur, p["bass_kind"]), at(s), 0.9)
        if p.get("chord") and "akkorder" in inst:
            for m in notes + [notes[0] + 12]:
                _add(harm, tone(m, 4 * 60.0 / bpm, "pad"), b0, 0.7 * soft)
        if p.get("arp") and "akkorder" in inst:
            order = [notes[0], notes[2], notes[1] + 12, notes[2], notes[0] + 12, notes[2], notes[1] + 12, notes[2]]
            for i, m in enumerate(order):
                _add(harm, tone(m, 0.9, "keys"), at(i * 2), 0.8)
        if p.get("stab") and "akkorder" in inst:
            for s in p["stab"]:
                voices = [notes[0], notes[1], notes[2]] if p["stab_kind"] != "saw" else [notes[0] - 12, notes[0], notes[2]]
                for m in voices:
                    _add(harm, tone(m + (12 if p["stab_kind"] == "pluck" else 0), 0.45 if p["stab_kind"] != "saw" else 0.9, p["stab_kind"]), at(s), 0.55)
        if inst & {"flere_trommer", "elbas", "elguitar", "guitar", "dakkebas", "beatbox"}:
            _extra_layers(style, p, inst, b, ch, root, tonic, at, step, bar, extra, ebs, egt, agt, snd, dbs, bbx)
    mix = 0.9 * drums + 1.0 * bass + 0.8 * harm + 0.65 * extra + 1.0 * ebs + 0.75 * egt + 0.8 * agt + 1.0 * dbs + 0.95 * bbx
    if p.get("soft"):
        mix = _lp(mix, 4200)
        mix += _lp(_RNG.standard_normal(n).astype(np.float32), 3000) * 0.004  # let støj, som en gammel plade
    mix = sosfilt(_DCBLOCK, mix).astype(np.float32)  # fjerner forskudt nulpunkt fra de dybe toner (målt i lydtesten)
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = np.tanh(mix / peak * 1.4) / np.tanh(1.4) * 0.9
    st = np.stack([mix, mix], axis=1).astype(np.float32)
    # lidt bredde: lad akkorderne ligge en anelse forskudt i højre side
    w = int(0.012 * SR)
    st[w:, 1] = 0.85 * mix[w:] + 0.15 * np.roll(mix, w)[w:]
    return st
