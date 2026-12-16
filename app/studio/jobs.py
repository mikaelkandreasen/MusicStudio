"""Små baggrundsjob (rendering, import) med fremdrift, som brugerfladen kan følge."""
from __future__ import annotations

import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .store import new_id


class Jobs:
    def __init__(self, workers: int = 2):
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="job")
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()

    def submit(self, kind: str, key: str, fn: Callable[[Callable[[float, str], None]], dict | None]) -> dict:
        """Hvis der allerede kører et job med samme (kind, key), returneres det."""
        with self.lock:
            for j in self.jobs.values():
                if j["kind"] == kind and j["key"] == key and j["status"] in ("queued", "running"):
                    return dict(j)
            jid = new_id()
            job = {"id": jid, "kind": kind, "key": key, "status": "queued", "progress": 0.0, "message": "I kø", "error": None, "result": None, "t0": time.time()}
            self.jobs[jid] = job
            self._gc()

        def progress(v: float, msg: str = "") -> None:
            with self.lock:
                job["progress"] = float(v)
                if msg:
                    job["message"] = msg

        def run() -> None:
            with self.lock:
                job["status"] = "running"
                job["message"] = "Går i gang"
            try:
                res = fn(progress)
                with self.lock:
                    job["status"] = "done"
                    job["progress"] = 1.0
                    job["message"] = "Færdig"
                    job["result"] = res
            except Exception as e:  # vis en forståelig fejl, log detaljer
                traceback.print_exc()
                with self.lock:
                    job["status"] = "error"
                    job["error"] = str(e) or e.__class__.__name__
                    job["message"] = "Noget gik galt"

        self.pool.submit(run)
        return dict(job)

    def get(self, jid: str) -> dict | None:
        with self.lock:
            j = self.jobs.get(jid)
            return dict(j) if j else None

    def _gc(self) -> None:
        cutoff = time.time() - 3600
        for k in [k for k, v in self.jobs.items() if v["status"] in ("done", "error") and v["t0"] < cutoff]:
            self.jobs.pop(k, None)
