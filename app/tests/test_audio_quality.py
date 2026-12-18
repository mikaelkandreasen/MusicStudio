"""Automatiske lydmålinger: ingen NaN, ingen klipning, ingen tavshed i alle stilarter og instrumenter.
Det erstatter ikke at lytte (se Admin, Lydtest), men fanger tekniske fejl."""
import numpy as np
import pytest

from studio import beats

PROG = beats.PROGRESSIONS["major"][0][1]
COMBOS = [(), ("trommer", "flere_trommer", "elbas", "elguitar", "guitar", "akkorder"), ("dakkebas", "beatbox", "trommer")]


@pytest.mark.parametrize("style", beats.ORDER)
@pytest.mark.parametrize("inst", COMBOS)
def test_style_measurements(style, inst):
    y = beats.render_beat(style, PROG, 0, 100, 6.0, inst or None)
    assert y.ndim == 2 and y.shape[1] == 2
    assert np.isfinite(y).all()
    peak = float(np.max(np.abs(y)))
    rms = float(np.sqrt(np.mean(y ** 2)))
    assert 0.05 < peak <= 1.0, f"peak {peak}"
    assert rms > 0.005, f"for stille: {rms}"
    assert abs(float(np.mean(y))) < 0.05  # ingen forskudt nulpunkt


@pytest.mark.parametrize("key", [k for k, _ in beats.INSTRUMENTS])
def test_each_instrument_audible(key):
    y = beats.render_beat("pop", PROG, 0, 100, 6.0, (key,))
    assert np.isfinite(y).all() and float(np.sqrt(np.mean(y ** 2))) > 0.002, key
