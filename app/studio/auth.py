"""Admin-login: adgangskode (scrypt), signeret sessions-cookie, begrænsning af forsøg."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from pathlib import Path

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

COOKIE = "studio_admin"
_WEAK = {"", "change-me", "changeme", "password", "admin", "12345678", "kodeord"}


def hash_password(password: str, salt: bytes | None = None) -> dict:
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return {"salt": salt.hex(), "hash": h.hex()}


def verify_password(password: str, rec: dict) -> bool:
    h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(rec["salt"]), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(h.hex(), rec["hash"])


def password_problem(pw: str | None) -> str | None:
    if not pw or pw.strip().lower() in _WEAK:
        return "Adgangskoden er tom eller en standardværdi"
    if len(pw) < 8:
        return "Adgangskoden skal være mindst 8 tegn"
    return None


def load_secret(state_dir: Path) -> str:
    env = os.environ.get("SESSION_SECRET")
    if env and len(env) >= 16:
        return env
    p = state_dir / "secret.key"
    if p.exists():
        return p.read_text().strip()
    s = secrets.token_hex(32)
    p.write_text(s)
    try:
        p.chmod(0o600)
    except Exception:
        pass
    return s


class Sessions:
    def __init__(self, secret: str, hours: int):
        self.ser = URLSafeTimedSerializer(secret, salt="studio-admin")
        self.max_age = hours * 3600

    def make(self, user: str) -> str:
        return self.ser.dumps({"u": user, "n": secrets.token_hex(4)})

    def read(self, token: str | None) -> str | None:
        if not token:
            return None
        try:
            return self.ser.loads(token, max_age=self.max_age).get("u")
        except (BadSignature, SignatureExpired):
            return None


class RateLimit:
    """Højst `limit` mislykkede logins pr. `window` sekunder pr. IP."""

    def __init__(self, limit: int = 5, window: int = 300):
        self.limit, self.window = limit, window
        self.hits: dict[str, list[float]] = {}
        self.lock = threading.Lock()

    def _prune(self, ip: str) -> list[float]:
        t = time.time()
        lst = [x for x in self.hits.get(ip, []) if t - x < self.window]
        self.hits[ip] = lst
        return lst

    def blocked(self, ip: str) -> bool:
        with self.lock:
            return len(self._prune(ip)) >= self.limit

    def fail(self, ip: str) -> None:
        with self.lock:
            self._prune(ip).append(time.time())

    def clear(self, ip: str) -> None:
        with self.lock:
            self.hits.pop(ip, None)
