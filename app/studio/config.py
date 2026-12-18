"""Konfiguration fra miljøvariabler."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

VERSION = (Path(__file__).resolve().parent.parent / "VERSION").read_text().strip() if (Path(__file__).resolve().parent.parent / "VERSION").exists() else "0.0.0"


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "ja", "on")


@dataclass(frozen=True)
class Config:
    data_dir: Path
    admin_user: str
    admin_password: str | None
    reset_admin_password: bool
    cookie_secure: bool
    max_upload_mb: int
    session_hours: int
    static_dir: Path
    auto_import_minutes: int = 0
    import_min_age_s: int = 0
    metube_url: str = ""
    import_cleanup_hours: int = 0
    draft_cleanup_days: int = 0

    @property
    def state(self) -> Path:
        return self.data_dir / "state"

    @property
    def samples(self) -> Path:
        return self.data_dir / "samples"

    @property
    def recordings(self) -> Path:
        return self.data_dir / "recordings"

    @property
    def projects(self) -> Path:
        return self.data_dir / "projects"

    @property
    def exports(self) -> Path:
        return self.data_dir / "exports"

    @property
    def backups(self) -> Path:
        return self.data_dir / "backups"

    @property
    def import_dir(self) -> Path:
        return self.data_dir / "import"


def load() -> Config:
    here = Path(__file__).resolve().parent.parent
    return Config(
        data_dir=Path(os.environ.get("STUDIO_DATA", "/data")),
        admin_user=os.environ.get("ADMIN_USER", "admin").strip() or "admin",
        admin_password=os.environ.get("ADMIN_PASSWORD") or None,
        reset_admin_password=_bool("RESET_ADMIN_PASSWORD", False),
        cookie_secure=_bool("COOKIE_SECURE", True),
        max_upload_mb=int(os.environ.get("MAX_UPLOAD_MB", "2048")),
        session_hours=int(os.environ.get("SESSION_HOURS", "12")),
        static_dir=Path(os.environ.get("STATIC_DIR", str(here / "static"))),
        auto_import_minutes=int(os.environ.get("AUTO_IMPORT_MINUTES", "0")),
        import_min_age_s=int(os.environ.get("IMPORT_MIN_AGE_S", "90")),
        metube_url=os.environ.get("METUBE_URL", "").strip(),
        import_cleanup_hours=max(0, int(os.environ.get("IMPORT_CLEANUP_HOURS", "0") or 0)),
        draft_cleanup_days=max(0, int(os.environ.get("DRAFT_CLEANUP_DAYS", "0") or 0)),
    )
