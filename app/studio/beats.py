"""Beat-forslag til en stemme: tonearten findes ud fra sangen, akkorderne vælges efter hvad der passer, og beatet laves af syntetiske lyde."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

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
}
ORDER = ["pop", "dance", "hiphop", "ballade", "lofi", "rock", "disco", "trap"]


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
    """Otte stilarter, fordelt på de tre akkordrækker, der passer bedst."""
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


# ----------------------------------------------------------------- mønstre (16 skridt pr. takt)
def _steps(*a):
    return set(a)


PATTERNS = {
    "pop": dict(kick=_steps(0, 8), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 8], bass_kind="bass", chord="pad", stab=_steps(0, 6, 8, 14), stab_kind="pluck", swing=0.0),
    "hiphop": dict(kick=_steps(0, 7, 10), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 10], bass_kind="sub", chord="pad", stab=_steps(0, 6), stab_kind="keys", swing=0.18),
    "lofi": dict(kick=_steps(0, 10), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 8], bass_kind="bass", chord="pad", stab=_steps(0, 5, 8, 13), stab_kind="keys", swing=0.2, soft=True),
    "dance": dict(kick=_steps(0, 4, 8, 12), snare=_steps(), clap=_steps(4, 12), hat=_steps(2, 6, 10, 14), ohat=_steps(2, 6, 10, 14), bass=[2, 6, 10, 14], bass_kind="bass", chord="pad", stab=_steps(0, 3, 6, 10), stab_kind="pluck", swing=0.0),
    "ballade": dict(kick=_steps(0), snare=_steps(), hat=_steps(), bass=[0], bass_kind="bass", chord="pad", arp=True, swing=0.0),
    "rock": dict(kick=_steps(0, 8, 10), snare=_steps(4, 12), hat=_steps(*range(0, 16, 2)), bass=[0, 2, 4, 6, 8, 10, 12, 14], bass_kind="bass", chord=None, stab=_steps(0, 8, 12), stab_kind="saw", swing=0.0),
    "trap": dict(kick=_steps(0, 10), snare=_steps(), clap=_steps(8), hat=_steps(*range(16)), bass=[0, 10], bass_kind="sub", chord="pad", swing=0.0, roll=True),
    "disco": dict(kick=_steps(0, 4, 8, 12), snare=_steps(), clap=_steps(4, 12), hat=_steps(*range(16)), ohat=_steps(2, 6, 10, 14), bass=[0, 3, 4, 7, 8, 11, 12, 15], bass_kind="bass", octave=True, chord=None, stab=_steps(3, 6, 11, 14), stab_kind="pluck", swing=0.0),
}


def _add(buf: np.ndarray, snd: np.ndarray, pos: int, g: float = 1.0) -> None:
    if pos < 0 or pos >= len(buf):
        return
    e = min(len(buf), pos + len(snd))
    buf[pos:e] += snd[: e - pos] * g


def render_beat(style: str, prog: list, tonic: int, bpm: int, seconds: float) -> np.ndarray:
    """Stereo 44,1 kHz, som starter på første slag i indtællingen og varer mindst `seconds` (hele takter, plus en lang sidste akkord)."""
    p = PATTERNS[style]
    bar = int(4 * 60.0 / bpm * SR)
    step = bar / 16.0
    nbars = max(4, int(math.ceil(seconds * SR / bar)) + 1)
    n = nbars * bar + int(1.5 * SR)
    drums = np.zeros(n, np.float32)
    bass = np.zeros(n, np.float32)
    harm = np.zeros(n, np.float32)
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
        for s in p["kick"]:
            _add(drums, snd["k"], at(s), 0.9 * (soft if style == "ballade" else 1.0) * (0.5 if style == "ballade" else 1))
        for s in p.get("snare", ()):
            _add(drums, snd["s"], at(s), 0.75 * soft)
        for s in p.get("clap", ()):
            _add(drums, snd["c"], at(s), 0.8)
        for s in p["hat"]:
            g = 0.6 if s % 4 else 0.9
            if p.get("roll") and s >= 12:
                g *= 0.8
            _add(drums, snd["h"], at(s), g * soft * (0.5 if style == "disco" else 1))
        for s in p.get("ohat", ()):
            _add(drums, snd["o"], at(s), 0.5)
        if p.get("roll"):
            for s in (14, 15):  # hurtige hi-hat-ruller i enden af takten
                _add(drums, snd["h"], at(s) + int(step / 2), 0.5)
        blen = int((step * 2 if len(p["bass"]) > 2 else step * 6) )
        for i, s in enumerate(p["bass"]):
            midi = root - 12 + (12 if p.get("octave") and i % 2 else 0)
            dur = 2.2 if p["bass_kind"] == "sub" else max(0.12, blen / SR * (1.0 if style != "ballade" else 6))
            _add(bass, tone(midi, dur, p["bass_kind"]), at(s), 0.9)
        if p.get("chord"):
            for m in notes + [notes[0] + 12]:
                _add(harm, tone(m, 4 * 60.0 / bpm, "pad"), b0, 0.7 * soft)
        if p.get("arp"):
            order = [notes[0], notes[2], notes[1] + 12, notes[2], notes[0] + 12, notes[2], notes[1] + 12, notes[2]]
            for i, m in enumerate(order):
                _add(harm, tone(m, 0.9, "keys"), at(i * 2), 0.8)
        if p.get("stab"):
            for s in p["stab"]:
                voices = [notes[0], notes[1], notes[2]] if p["stab_kind"] != "saw" else [notes[0] - 12, notes[0], notes[2]]
                for m in voices:
                    _add(harm, tone(m + (12 if p["stab_kind"] == "pluck" else 0), 0.45 if p["stab_kind"] != "saw" else 0.9, p["stab_kind"]), at(s), 0.55)
    harm = harm
    mix = 0.9 * drums + 1.0 * bass + 0.8 * harm
    if p.get("soft"):
        mix = _lp(mix, 4200)
        mix += _lp(_RNG.standard_normal(n).astype(np.float32), 3000) * 0.004  # let støj, som en gammel plade
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = np.tanh(mix / peak * 1.4) / np.tanh(1.4) * 0.9
    st = np.stack([mix, mix], axis=1).astype(np.float32)
    # lidt bredde: lad akkorderne ligge en anelse forskudt i højre side
    w = int(0.012 * SR)
    st[w:, 1] = 0.85 * mix[w:] + 0.15 * np.roll(mix, w)[w:]
    return st
