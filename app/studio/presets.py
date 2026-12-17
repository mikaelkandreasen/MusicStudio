"""Forindstillede stemmeeffekter. Børn vælger kun navn og ikon; voksne kan justere
styrke, hastighed og rum. Navne er på dansk i brugerfladen."""
from __future__ import annotations

# strength: 0-1 (hvor meget vi trækker mod tonen), tau_ms: retune-tid (0 = øjeblikkeligt)
PRESETS: dict[str, dict] = {
    "none": {
        "group": "tune",
        "label": "Ren stemme",
        "hint": "Din egen stemme, uden Auto-Tune.",
        "pitch": False,
        "reverb_wet": 0.05, "reverb_decay": 0.6,
        "comp": 1,
    },
    "natural": {
        "group": "tune",
        "label": "Naturlig stemme",
        "hint": "Retter de falske toner, men lyder som dig.",
        "pitch": True, "strength": 0.7, "tau_ms": 90.0,
        "reverb_wet": 0.10, "reverb_decay": 0.9,
        "presence_db": 1.5,
        "comp": 1,
    },
    "pop": {
        "group": "tune",
        "label": "Popstjerne",
        "hint": "Glat og skinnende som i radioen.",
        "pitch": True, "strength": 0.9, "tau_ms": 30.0,
        "reverb_wet": 0.22, "reverb_decay": 1.5,
        "chorus_wet": 0.25,
        "presence_db": 3.0,
        "comp": 2,
    },
    "robot": {
        "group": "tune",
        "label": "Robotstemme",
        "hint": "Metallisk og firkantet.",
        "pitch": True, "strength": 1.0, "tau_ms": 0.0,
        "comb_ms": 9.0, "comb_g": 0.55,
        "reverb_wet": 0.10, "reverb_decay": 0.7,
        "presence_db": 2.0,
        "comp": 2,
    },
    "tpain": {
        "group": "tune",
        "label": "T-Pain",
        "hint": "Kraftig Auto-Tune, hvor tonerne hopper.",
        "pitch": True, "strength": 1.0, "tau_ms": 0.0,
        "reverb_wet": 0.20, "reverb_decay": 1.3,
        "chorus_wet": 0.18,
        "delay_ms": 260.0, "delay_fb": 0.28, "delay_wet": 0.18,
        "presence_db": 3.0, "warmth_db": 1.5,
        "comp": 3,
    },
    "alien": {
        "group": "tune",
        "label": "Rumvæsen",
        "hint": "Lys, mærkelig stemme fra en anden planet.",
        "pitch": True, "strength": 0.6, "tau_ms": 40.0,
        "shift": 5.0, "formant": 1.28,
        "tremolo_rate": 7.0, "tremolo_depth": 0.3,
        "reverb_wet": 0.25, "reverb_decay": 1.6,
        "chorus_wet": 0.35,
        "delay_ms": 180.0, "delay_fb": 0.4, "delay_wet": 0.2,
        "comp": 1,
    },
    "kor": {
        "group": "fun", "label": "Kirkekor", "hint": "Mange stemmer i en stor kirke.",
        "pitch": True, "strength": 0.75, "tau_ms": 70.0,
        "chorus_wet": 0.6, "reverb_wet": 0.35, "reverb_decay": 2.4,
        "presence_db": 1.5, "comp": 1,
    },
    "bjerg": {
        "group": "fun", "label": "Bjergtop", "hint": "Stemmen kaster ekko mellem bjergene.",
        "pitch": True, "strength": 0.8, "tau_ms": 50.0,
        "delay_ms": 420.0, "delay_fb": 0.55, "delay_wet": 0.5,
        "reverb_wet": 0.3, "reverb_decay": 2.0, "presence_db": 2.0, "comp": 2,
    },
    "monster": {
        "group": "fun", "label": "Dyb monster", "hint": "Brummende, dyb kæmpestemme.",
        "pitch": True, "strength": 0.6, "tau_ms": 60.0, "shift": -6.0, "formant": 0.75,
        "warmth_db": 3.0, "reverb_wet": 0.12, "reverb_decay": 0.9, "comp": 2,
    },
    "egern": {
        "group": "fun", "label": "Egern", "hint": "Lys og hurtig lillestemme.",
        "pitch": True, "strength": 0.7, "tau_ms": 50.0, "shift": 8.0, "formant": 1.4,
        "presence_db": 2.0, "reverb_wet": 0.10, "reverb_decay": 0.8, "comp": 1,
    },
    "telefon": {
        "group": "fun", "label": "Gammel telefon", "hint": "Som i en telefon fra gamle dage.",
        "pitch": False, "band": (350.0, 3200.0), "drive": 0.25,
        "reverb_wet": 0.02, "reverb_decay": 0.4, "comp": 2,
    },
    "radio": {
        "group": "fun", "label": "Gammel radio", "hint": "Varm og lidt snavset som en radio.",
        "pitch": True, "strength": 0.6, "tau_ms": 80.0, "band": (180.0, 5500.0), "drive": 0.5,
        "reverb_wet": 0.06, "reverb_decay": 0.6, "comp": 2,
    },
    "stadion": {
        "group": "fun", "label": "Stadion", "hint": "Som om hele stadion lytter.",
        "pitch": True, "strength": 0.85, "tau_ms": 35.0,
        "reverb_wet": 0.45, "reverb_decay": 3.2, "chorus_wet": 0.15,
        "delay_ms": 150.0, "delay_fb": 0.35, "delay_wet": 0.3,
        "presence_db": 3.0, "comp": 3,
    },
    "drom": {
        "group": "fun", "label": "Drømmende", "hint": "Blød og svævende.",
        "pitch": True, "strength": 0.8, "tau_ms": 100.0,
        "tremolo_rate": 4.0, "tremolo_depth": 0.25, "chorus_wet": 0.5,
        "reverb_wet": 0.4, "reverb_decay": 2.8,
        "delay_ms": 380.0, "delay_fb": 0.4, "delay_wet": 0.25, "comp": 1,
    },
    "harmoni": {
        "group": "fun", "label": "Tre stemmer", "hint": "Du synger med to ekstra stemmer i harmoni.",
        "pitch": True, "strength": 0.95, "tau_ms": 25.0,
        "harmony": ((2, 0.55), (4, 0.45)),
        "reverb_wet": 0.2, "reverb_decay": 1.4, "chorus_wet": 0.15, "presence_db": 2.0, "comp": 2,
    },
    "opera": {
        "group": "fun", "label": "Opera", "hint": "Stor og dramatisk.",
        "pitch": True, "strength": 0.85, "tau_ms": 80.0,
        "tremolo_rate": 5.5, "tremolo_depth": 0.12,
        "reverb_wet": 0.5, "reverb_decay": 3.5, "presence_db": 2.5, "warmth_db": 2.0, "comp": 1,
    },
}

DEFAULT_PRESET = "pop"

COMP = {
    0: None,
    1: "acompressor=threshold=0.125:ratio=2:attack=20:release=200:makeup=1.5",
    2: "acompressor=threshold=0.09:ratio=3:attack=15:release=160:makeup=2",
    3: "acompressor=threshold=0.07:ratio=4:attack=10:release=140:makeup=2.5",
}


def resolve(preset: str, overrides: dict | None = None) -> dict:
    """Returnér effektive parametre. Overrides (fra voksenvisning): strength, tau_ms, reverb_wet."""
    if preset not in PRESETS:
        raise KeyError(preset)
    p = dict(PRESETS[preset])
    o = overrides or {}
    if "strength" in o and o["strength"] is not None and p.get("pitch"):
        p["strength"] = float(min(1.0, max(0.0, o["strength"])))
    if "tau_ms" in o and o["tau_ms"] is not None and p.get("pitch"):
        p["tau_ms"] = float(min(400.0, max(0.0, o["tau_ms"])))
    if "reverb_wet" in o and o["reverb_wet"] is not None:
        p["reverb_wet"] = float(min(0.8, max(0.0, o["reverb_wet"])))
    return p


def public_list() -> list[dict]:
    return [
        {
            "id": k,
            "group": v.get("group", "tune"),
            "label": v["label"],
            "hint": v["hint"],
            "pitch": v.get("pitch", False),
            "strength": v.get("strength"),
            "tau_ms": v.get("tau_ms"),
            "reverb_wet": v.get("reverb_wet", 0.0),
        }
        for k, v in PRESETS.items()
    ]
