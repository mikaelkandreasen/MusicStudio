import subprocess, sys, os
from pathlib import Path
import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient  # noqa: E402
from studio import config, main  # noqa: E402
from synth import voice  # noqa: E402

H = {"X-Studio": "1"}


@pytest.fixture()
def cfg(tmp_path):
    return config.Config(
        data_dir=tmp_path / "data", admin_user="admin", admin_password="hemmeligt-kodeord", reset_admin_password=False,
        cookie_secure=False, max_upload_mb=200, session_hours=1, static_dir=Path(__file__).resolve().parent.parent / "static",
    )


@pytest.fixture()
def client(cfg):
    app = main.create_app(cfg)
    with TestClient(app, base_url="http://testserver") as c:
        c.headers.update(H)
        yield c


@pytest.fixture()
def admin(client):
    r = client.post("/api/admin/login", json={"username": "admin", "password": "hemmeligt-kodeord"})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    fs = 44100
    t = np.arange(fs * 12) / fs
    chord = sum(np.sin(2 * np.pi * f * t) for f in (261.63, 329.63, 392.0)) * 0.1
    sf.write(d / "Test Artist - Jeg elsker København.wav", np.stack([chord, chord], 1), fs)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15:duration=12", "-i", str(d / "Test Artist - Jeg elsker København.wav"),
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(d / "Video Sang.mp4")], check=True)
    y = voice([60, 64, 67, 72, 71, 67, 64, 62], 0.5, 48000)  # 4 s, mikrofon ved 48 kHz
    take = np.concatenate([np.zeros(int(0.2 * 48000), dtype=np.float32), y])
    sf.write(d / "take.wav", take, 48000, subtype="PCM_16")
    return d
