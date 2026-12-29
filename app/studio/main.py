"""Familiens musikstudie – API og webserver."""
from __future__ import annotations

import mimetypes
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Optional

import soundfile as sf
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import audio, auth, beats, config, csvmeta, extras, keydetect, music, pads, presets, render, songs
from .jobs import Jobs
from .store import DEFAULT_STYLE, PROFILE_COLORS, STYLES, Store, new_id, now, safe_filename

START = time.time()


class LoginIn(BaseModel):
    username: str = Field(max_length=60)
    password: str = Field(max_length=200)


class PasswordIn(BaseModel):
    old: str
    new: str


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=24)
    color: Optional[str] = None
    karaoke: Optional[bool] = None
    kind: Optional[str] = None
    pin: Optional[str] = None
    style: Optional[str] = None


class StyleIn(BaseModel):
    style: str


class PinIn(BaseModel):
    pin: Optional[str] = None


class SongPatch(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    artist: Optional[str] = Field(default=None, max_length=120)
    tonic: Optional[int] = Field(default=None, ge=0, le=11)
    mode: Optional[str] = None
    genre: Optional[str] = Field(default=None, max_length=30)
    type: Optional[str] = Field(default=None, max_length=20)


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class SongFoldersIn(BaseModel):
    folders: list[str] = Field(default_factory=list, max_length=100)


class ProjectIn(BaseModel):
    song_id: str
    original: str = "med"


class BeatIn(BaseModel):
    bpm: int = Field(default=90, ge=60, le=160)


class ProjectPatch(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    backing_gain: Optional[float] = Field(default=None, ge=0.0, le=1.5)
    vocal_gain: Optional[float] = Field(default=None, ge=0.0, le=2.0)


class RenderIn(BaseModel):
    preset: str = presets.DEFAULT_PRESET
    music: str = "original"
    strength: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    tau_ms: Optional[float] = Field(default=None, ge=0.0, le=400.0)
    reverb_wet: Optional[float] = Field(default=None, ge=0.0, le=0.8)
    backing_gain: Optional[float] = Field(default=None, ge=0.0, le=1.5)
    vocal_gain: Optional[float] = Field(default=None, ge=0.0, le=2.0)


class TakePatch(BaseModel):
    kept: Optional[bool] = None
    label: Optional[str] = Field(default=None, max_length=40)


def create_app(cfg: config.Config | None = None) -> FastAPI:
    cfg = cfg or config.load()
    store = Store(cfg)
    sessions = auth.Sessions(auth.load_secret(cfg.state), cfg.session_hours)
    profile_sessions = auth.ProfileSessions(auth.load_secret(cfg.state))
    limiter = auth.RateLimit(5, 300)
    jobs = Jobs(workers=2)

    # ---- admin-konto ved første start ----
    if store.db.get("admin") is None or cfg.reset_admin_password:
        problem = auth.password_problem(cfg.admin_password)
        if problem:
            raise RuntimeError(f"ADMIN_PASSWORD mangler eller er for svag: {problem}. Sæt den i miljøvariablerne.")
        store.db["admin"] = {"user": cfg.admin_user, **auth.hash_password(cfg.admin_password)}
        store.save_db()
        store.audit("system", "admin-konto oprettet" if not cfg.reset_admin_password else "admin-adgangskode nulstillet")

    # Fjern tomme udkast (ingen optagelser) ældre end ét døgn
    for pid, pr in list(store.projects.items()):
        if not pr.get("takes") and now() - pr.get("created", now()) > 86400:
            store.delete_project(pid)
    try:
        songs.make_demo(store)
    except Exception as e:  # demo er kun en bekvemmelighed
        print("Demo-sang kunne ikke laves:", e)

    app = FastAPI(title="Familiens musikstudie", version=config.VERSION, docs_url=None, redoc_url=None, openapi_url=None)

    # ------------------------------------------------------------------ sikkerhed
    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api") and request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-studio") != "1":
                return JSONResponse({"detail": "Afvist (mangler header)"}, status_code=403)
            origin = request.headers.get("origin")
            if origin and origin.split("://", 1)[-1] != request.headers.get("host", ""):
                return JSONResponse({"detail": "Afvist (forkert oprindelse)"}, status_code=403)
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        resp.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "media-src 'self' blob:; connect-src 'self'; worker-src 'self' blob:; font-src 'self'; frame-ancestors 'none'"
        )
        if path.startswith("/api"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def ip_of(request: Request) -> str:
        return request.client.host if request.client else ""

    def admin_user(request: Request) -> Optional[str]:
        return sessions.read(request.cookies.get(auth.COOKIE))

    def need_admin(request: Request) -> str:
        u = admin_user(request)
        if not u:
            raise HTTPException(401, "Log ind som admin for at gøre det her")
        return u

    def cookie_profile(request: Request) -> Optional[dict]:
        return store.get_profile(profile_sessions.read(request.cookies.get(auth.PROFILE_COOKIE)))

    def me_profile(request: Request) -> Optional[dict]:
        """Profilen bag forespørgslen. En profil med PIN kan kun bruges, hvis enheden har låst den op (signeret cookie)."""
        cp = cookie_profile(request)
        hp = store.get_profile(request.headers.get("x-profile"))
        if hp and (not hp.get("pin") or (cp and cp["id"] == hp["id"])):
            return hp
        return cp

    def c_me(request: Request) -> dict:
        p = me_profile(request)
        if not p:
            raise HTTPException(401, "Vælg en profil først")
        return p

    def need_profile(request: Request) -> Optional[dict]:
        """Læsning af optagelser, mix og eksport kræver en valgt profil eller admin."""
        if admin_user(request):
            return None
        p = me_profile(request)
        if not p:
            raise HTTPException(401, "Vælg en profil først")
        return p

    def profile_public(p: dict) -> dict:
        kind = p.get("kind") or ("karaoke" if p.get("karaoke") else "studio")
        style = p["style"] if "style" in p else DEFAULT_STYLE.get(kind, "")
        return {"id": p["id"], "name": p["name"], "color": p["color"], "kind": kind, "karaoke": kind == "karaoke", "locked": bool(p.get("pin")), "style": style}

    def actor(request: Request) -> str:
        if admin_user(request):
            return "admin"
        p = me_profile(request)
        return p["id"] if p else "ukendt"

    def project_or_404(pid: str) -> dict:
        pr = store.projects.get(pid)
        if not pr:
            raise HTTPException(404, "Sangen findes ikke")
        return pr

    def need_owner(request: Request, pr: dict) -> None:
        if admin_user(request):
            return
        p = me_profile(request)
        if not p or p["id"] != pr["owner"]:
            raise HTTPException(403, "Kun den, der har lavet sangen, kan ændre den")

    # ------------------------------------------------------------------ visning
    def song_view(s: dict, admin: bool = False) -> dict:
        key = s.get("key") or {}
        v = {
            "id": s["id"], "title": s["title"], "artist": s.get("artist", ""), "has_video": s.get("has_video", False),
            "duration": s.get("duration", 0), "added": s.get("added", 0), "demo": bool(s.get("demo")),
            "genre": s.get("genre", ""), "type": s.get("type", ""), "folders": s.get("folders", []),
            "key": {**key, "label": keydetect.key_label(key.get("tonic"), key.get("mode"))},
        }
        if admin:
            v["file"] = s.get("file")
            v["size"] = s.get("size", 0)
            v["uses"] = sum(1 for p in store.projects.values() if p["song_id"] == s["id"])
        return v

    def status_of(pr: dict) -> str:
        if pr.get("render"):
            return "ready"
        return "recorded" if pr.get("takes") else "draft"

    def project_view(pr: dict) -> dict:
        s = store.songs.get(pr["song_id"])
        owner = store.get_profile(pr["owner"])
        rd = pr.get("render")
        return {
            "id": pr["id"], "owner": pr["owner"], "owner_name": owner["name"] if owner else "Ukendt", "owner_color": owner["color"] if owner else "muted",
            "song_id": pr["song_id"], "song_title": s["title"] if s else "Sang er slettet", "song_artist": s.get("artist", "") if s else "",
            "has_video": s.get("has_video", False) if s else False, "original": pr.get("original", "med"),
            "title": pr.get("title") or (s["title"] if s else "Sang"), "created": pr["created"], "updated": pr["updated"], "saved": pr.get("saved", False),
            "preset": pr.get("preset"), "music": pr.get("music", "original"), "overrides": pr.get("overrides", {}), "backing_gain": pr.get("backing_gain", 0.8), "vocal_gain": pr.get("vocal_gain", 1.0),
            "takes": [{k: t[k] for k in ("id", "track", "label", "created", "duration", "kept", "mic")} for t in pr.get("takes", [])],
            "gift": pr.get("gift"), "forked_from": pr.get("forked_from"), "versions": len(pr.get("versions", [])),
            "status": status_of(pr), "render": ({"preset": rd["preset"], "at": rd["at"]} if rd else None),
            "beat": ({k: v for k, v in pr["beat"].items() if k != "prog"} | {"options": [{k: v for k, v in o.items() if k != "prog"} for o in pr["beat"].get("options", [])]} if pr.get("beat") else None),
        }

    # ------------------------------------------------------------------ åbne endpoints
    @app.get("/api/health")
    def health():
        return {"ok": True, "version": config.VERSION}

    @app.get("/api/config")
    def get_config(request: Request):
        return {
            "version": config.VERSION,
            "presets": presets.public_list(),
            "music": music.public_list(),
            "default_preset": presets.DEFAULT_PRESET,
            "note_names": keydetect.NOTE_NAMES,
            "colors": PROFILE_COLORS,
            "genres": songs.GENRES, "instruments": [{"id": k, "label": v} for k, v in beats.INSTRUMENTS], "default_instruments": list(beats.DEFAULT_INST),
            "types": songs.TYPES,
            "admin": bool(admin_user(request)),
            "metube_url": cfg.metube_url if admin_user(request) else "",
            "profiles": [profile_public(p) for p in store.profiles()],
        }

    @app.get("/api/songs")
    def list_songs(q: str = "", letter: str = "", sort: str = "title", genre: str = "", folder: str = "", type: str = ""):
        if sort not in ("title", "artist", "genre", "type", "new"):
            sort = "title"
        res = store.search_songs(q, letter, sort, genre, folder, type)
        # Tallene i valgene tæller ud fra alle de ANDRE valg (søgning, mappe, genre, type), så de passer til listen
        tc: dict[str, int] = {}
        for s in store.search_songs(q, letter, sort, genre, folder, ""):
            tc[s.get("type") or "-"] = tc.get(s.get("type") or "-", 0) + 1
        gc: dict[str, int] = {}
        for s in store.songs.values():
            gc.setdefault(s.get("genre") or "-", 0)
        for s in store.search_songs(q, letter, sort, "", folder, type):
            gc[s.get("genre") or "-"] += 1
        fc: dict[str, int] = {}
        for s in store.search_songs(q, letter, sort, genre, "", type):
            for f in s.get("folders") or []:
                fc[f] = fc.get(f, 0) + 1
        alltypes = {s.get("type") or "-" for s in store.songs.values()}
        order = {g: i for i, g in enumerate(songs.GENRES)}
        return {
            "songs": [song_view(s) for s in res], "letters": store.letters(sort, store.search_songs(q, "", sort, genre, folder, type)), "total": len(store.songs),
            "genres": [{"name": g, "count": c} for g, c in sorted(gc.items(), key=lambda x: (x[0] == "-", order.get(x[0], 99)))],
            "types": [{"name": k, "count": tc.get(k, 0)} for k in [*songs.TYPES, "-"] if k in alltypes],
            "folders": [{"id": f["id"], "name": f["name"], "owner": f.get("owner", ""), "count": fc.get(f["id"], 0)} for f in sorted(store.folders(), key=lambda f: f["name"].lower())],
        }

    def folder_actor(request: Request) -> str:
        need_admin(request)  # kun admin kan lave og ændre mapper
        return "admin"

    def folder_or_404(fid: str) -> dict:
        f = next((f for f in store.folders() if f["id"] == fid), None)
        if not f:
            raise HTTPException(404, "Mappen findes ikke")
        return f

    @app.post("/api/folders")
    def folder_new(body: FolderIn, request: Request):
        who = folder_actor(request)
        name = body.name.strip()
        if not name:
            raise HTTPException(400, "Mappen skal have et navn")
        with store.lock:
            if any(f["name"].lower() == name.lower() for f in store.folders()):
                raise HTTPException(409, "Der findes allerede en mappe med det navn")
            f = {"id": new_id(), "name": name, "owner": who, "created": now()}
            store.folders().append(f)
            store.save_db()
        return f

    @app.patch("/api/folders/{fid}")
    def folder_rename(fid: str, body: FolderIn, request: Request):
        who = folder_actor(request)
        f = folder_or_404(fid)
        if who != "admin" and f.get("owner") != who:
            raise HTTPException(403, "Kun den, der har lavet mappen, kan ændre den")
        name = body.name.strip()
        with store.lock:
            if any(x["name"].lower() == name.lower() and x["id"] != fid for x in store.folders()):
                raise HTTPException(409, "Der findes allerede en mappe med det navn")
            f["name"] = name
            store.save_db()
        return f

    @app.delete("/api/folders/{fid}")
    def folder_delete(fid: str, request: Request):
        who = folder_actor(request)
        f = folder_or_404(fid)
        if who != "admin" and f.get("owner") != who:
            raise HTTPException(403, "Kun den, der har lavet mappen, kan slette den")
        store.delete_folder(fid)
        return {"ok": True}

    @app.put("/api/songs/{sid}/folders")
    def song_set_folders(sid: str, body: SongFoldersIn, request: Request):
        folder_actor(request)
        s = store.songs.get(sid)
        if not s:
            raise HTTPException(404, "Sangen findes ikke")
        valid = {f["id"] for f in store.folders()}
        s["folders"] = [f for f in dict.fromkeys(body.folders) if f in valid]
        store.save_song(s)
        return song_view(s)

    @app.get("/api/songs/{sid}")
    def one_song(sid: str):
        s = store.songs.get(sid)
        if not s:
            raise HTTPException(404, "Sangen findes ikke")
        return song_view(s)

    @app.get("/api/songs/{sid}/media")
    def song_media(sid: str):
        s = store.songs.get(sid)
        if not s:
            raise HTTPException(404, "Sangen findes ikke")
        p = store.song_dir(sid) / s["file"]
        mt = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return FileResponse(p, media_type=mt, content_disposition_type="inline")

    def novocal_path(sid: str) -> Path:
        d = store.song_dir(sid)
        p = d / "backing_novocal.wav"
        if not p.exists():
            tmp = d / "backing_novocal.tmp.wav"
            if not audio.vocal_reduce(d / "backing.wav", tmp):
                tmp.unlink(missing_ok=True)
                raise HTTPException(400, "Sangen er mono, så sangstemmen kan ikke dæmpes")
            tmp.replace(p)
        return p

    @app.get("/api/songs/{sid}/audio")
    def song_audio(sid: str, vocal: str = "on"):
        if sid not in store.songs:
            raise HTTPException(404, "Sangen findes ikke")
        if vocal == "off":
            return FileResponse(novocal_path(sid), media_type="audio/wav", content_disposition_type="inline")
        return FileResponse(store.song_dir(sid) / "backing.wav", media_type="audio/wav", content_disposition_type="inline")

    @app.get("/api/jobs/{jid}")
    def job_status(jid: str):
        j = jobs.get(jid)
        if not j:
            raise HTTPException(404, "Opgaven findes ikke")
        return {k: j[k] for k in ("id", "status", "progress", "message", "error", "result")}

    # ------------------------------------------------------------------ admin: login
    @app.get("/api/me")
    def me(request: Request):
        u = admin_user(request)
        p = cookie_profile(request)
        return {"admin": bool(u), "user": u, "profile": profile_public(p) if p else None}

    @app.post("/api/admin/login")
    def login(body: LoginIn, request: Request, response: Response):
        ip = ip_of(request)
        if limiter.blocked(ip):
            store.audit("system", "login blokeret (for mange forsøg)", "", ip)
            raise HTTPException(429, "For mange forsøg. Vent fem minutter og prøv igen")
        adm = store.db["admin"]
        ok = body.username.strip() == adm["user"] and auth.verify_password(body.password, adm)
        if not ok:
            limiter.fail(ip)
            time.sleep(0.6)
            store.audit("system", "login mislykkedes", "", ip)
            raise HTTPException(401, "Forkert brugernavn eller adgangskode")
        limiter.clear(ip)
        response.set_cookie(auth.COOKIE, sessions.make(adm["user"]), max_age=sessions.max_age, httponly=True, secure=cfg.cookie_secure, samesite="lax", path="/")
        store.audit("admin", "login", "", ip)
        return {"admin": True, "user": adm["user"]}

    @app.post("/api/admin/logout")
    def logout(request: Request, response: Response):
        response.delete_cookie(auth.COOKIE, path="/")
        store.audit(actor(request), "logout", "", ip_of(request))
        return {"admin": False}

    @app.post("/api/admin/password")
    def change_password(body: PasswordIn, request: Request):
        need_admin(request)
        adm = store.db["admin"]
        if not auth.verify_password(body.old, adm):
            raise HTTPException(400, "Den gamle adgangskode er forkert")
        prob = auth.password_problem(body.new)
        if prob:
            raise HTTPException(400, prob)
        store.db["admin"] = {"user": adm["user"], **auth.hash_password(body.new)}
        store.save_db()
        store.audit("admin", "adgangskode ændret", "", ip_of(request))
        return {"ok": True}

    # ------------------------------------------------------------------ admin: profiler
    def _kind_of(body: ProfileIn):
        if body.kind is not None and body.kind not in ("studio", "let", "karaoke"):
            raise HTTPException(400, "Ukendt profiltype")
        if body.style is not None and body.style not in STYLES:
            raise HTTPException(400, "Ukendt stil")
        if body.pin:
            prob = auth.pin_problem(body.pin)
            if prob:
                raise HTTPException(400, prob)
        return body.kind

    @app.post("/api/admin/profiles")
    def add_profile(body: ProfileIn, request: Request):
        need_admin(request)
        if len(store.profiles()) >= 12:
            raise HTTPException(400, "Der kan højst være 12 profiler")
        kind = _kind_of(body) or ("karaoke" if body.karaoke else "studio")
        p = store.add_profile(body.name, body.color or "", kind)
        if body.pin or body.style is not None:
            store.update_profile(p["id"], pin=body.pin or None, style=body.style)
        store.audit("admin", "profil oprettet", p["id"], ip_of(request))
        return profile_public(store.get_profile(p["id"]))

    @app.patch("/api/admin/profiles/{pid}")
    def edit_profile(pid: str, body: ProfileIn, request: Request):
        need_admin(request)
        kind = _kind_of(body)
        p = store.update_profile(pid, name=body.name, color=body.color, karaoke=body.karaoke, kind=kind, pin=body.pin, style=body.style)
        if not p:
            raise HTTPException(404, "Profilen findes ikke")
        store.audit("admin", "profil ændret" + (" (PIN ændret)" if body.pin is not None else ""), pid, ip_of(request))
        return profile_public(p)

    @app.delete("/api/admin/profiles/{pid}")
    def del_profile(pid: str, request: Request, purge: int = 0):
        need_admin(request)
        mine = [k for k, pr in store.projects.items() if pr["owner"] == pid]
        if mine and not purge:
            raise HTTPException(409, f"Profilen har {len(mine)} sange. Slet eller behold dem først")
        prof_rec = store.get_profile(pid)
        for k in mine:
            store.delete_project(k)
        if prof_rec and purge:
            shutil.rmtree(cfg.exports / safe_filename(prof_rec["name"]), ignore_errors=True)
        store.delete_profile(pid)
        store.audit("admin", f"profil slettet" + (f" med {len(mine)} sange" if mine else ""), pid, ip_of(request))
        return {"ok": True, "deleted_projects": len(mine)}

    # ------------------------------------------------------------------ profil: valg og lås op
    pin_limit = auth.RateLimit(5, 300)

    def set_profile_cookie(resp: Response, pid: str) -> None:
        resp.set_cookie(auth.PROFILE_COOKIE, profile_sessions.make(pid), max_age=60 * 86400, httponly=True, secure=cfg.cookie_secure, samesite="lax", path="/")

    @app.post("/api/profiles/{pid}/select")
    def select_profile(pid: str, body: PinIn, request: Request, response: Response):
        p = store.get_profile(pid)
        if not p:
            raise HTTPException(404, "Profilen findes ikke")
        if p.get("pin") and not admin_user(request):
            key = f"{ip_of(request)}|{pid}"
            if pin_limit.blocked(key):
                raise HTTPException(429, "For mange forsøg. Vent et par minutter")
            if not body.pin or not auth.verify_password(body.pin, p["pin"]):
                pin_limit.fail(key)
                store.audit(pid, "forkert PIN", "", ip_of(request))
                raise HTTPException(403, "Forkert PIN")
            pin_limit.clear(key)
        set_profile_cookie(response, pid)
        return profile_public(p)

    @app.post("/api/my/style")
    def my_style(body: StyleIn, request: Request):
        """Udseendet er en præference. Det ændrer hverken rettigheder eller indhold."""
        p = c_me(request)
        if body.style not in STYLES:
            raise HTTPException(400, "Ukendt stil")
        store.update_profile(p["id"], style=body.style)
        return profile_public(store.get_profile(p["id"]))

    @app.post("/api/profiles/leave")
    def leave_profile(response: Response):
        response.delete_cookie(auth.PROFILE_COOKIE, path="/")
        return {"ok": True}

    # ------------------------------------------------------------------ admin: sange
    @app.get("/api/admin/songs")
    def admin_songs(request: Request, q: str = ""):
        need_admin(request)
        return {"songs": [song_view(s, admin=True) for s in store.search_songs(q)]}

    @app.get("/api/admin/songs.csv")
    def songs_csv(request: Request):
        need_admin(request)
        data = csvmeta.export_csv(store)
        name = time.strftime("sange-%Y-%m-%d.csv")
        return Response(content=data.encode("utf-8"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    @app.post("/api/admin/songs/csv")
    async def songs_csv_import(request: Request, file: UploadFile = File(...), apply: int = 0):
        need_admin(request)
        raw = await file.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise HTTPException(413, "Filen er for stor")
        try:
            res = csvmeta.plan(store, raw)
        except ValueError as e:
            raise HTTPException(400, str(e))
        done = 0
        if apply:
            done = csvmeta.apply(store, res)
            store.audit("admin", f"CSV-opdatering: {done} sange ændret", "", ip_of(request))
        return {**csvmeta.public(res), "applied": bool(apply), "updated": done}

    @app.post("/api/admin/songs")
    def upload_song(request: Request, file: UploadFile = File(...), title: str = Form(""), artist: str = Form("")):
        need_admin(request)
        ext = Path(file.filename or "").suffix.lower()
        if ext not in songs.EXTS:
            raise HTTPException(400, f"Filtypen {ext or '(ingen)'} understøttes ikke")
        tmpdir = cfg.samples / ".tmp"
        tmpdir.mkdir(parents=True, exist_ok=True)
        tmp = tmpdir / f"{new_id()}{ext}"
        limit = cfg.max_upload_mb * 1024 * 1024
        size = 0
        try:
            with open(tmp, "wb") as out:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, f"Filen er større end {cfg.max_upload_mb} MB")
                    out.write(chunk)
            try:
                s = songs.import_file(store, tmp, title=title or None, artist=artist if artist else None, move=True, original_name=file.filename)
            except ValueError as e:
                raise HTTPException(400, str(e))
            except audio.AudioError as e:
                raise HTTPException(400, f"Lyden kunne ikke læses: {e}")
        finally:
            tmp.unlink(missing_ok=True)
        store.audit("admin", "sang importeret", s["id"], ip_of(request))
        return song_view(s, admin=True)

    @app.patch("/api/admin/songs/{sid}")
    def patch_song(sid: str, body: SongPatch, request: Request):
        need_admin(request)
        if sid not in store.songs:
            raise HTTPException(404, "Sangen findes ikke")
        if body.mode is not None and body.mode not in ("major", "minor", "chromatic"):
            raise HTTPException(400, "Ukendt toneart")
        if body.genre is not None and body.genre not in songs.GENRES and body.genre != "":
            raise HTTPException(400, "Ukendt genre")
        if body.type is not None and body.type not in songs.TYPES and body.type != "":
            raise HTTPException(400, "Ukendt type")
        s = songs.update_song(store, sid, body.title, body.artist, body.tonic, body.mode, body.genre, body.type)
        store.audit("admin", "sang ændret", sid, ip_of(request))
        return song_view(s, admin=True)

    @app.post("/api/admin/songs/{sid}/detect-key")
    def detect(sid: str, request: Request):
        need_admin(request)
        if sid not in store.songs:
            raise HTTPException(404, "Sangen findes ikke")
        return song_view(songs.redetect_key(store, sid), admin=True)

    @app.delete("/api/admin/songs/{sid}")
    def delete_song(sid: str, request: Request):
        need_admin(request)
        if sid not in store.songs:
            raise HTTPException(404, "Sangen findes ikke")
        n = sum(1 for p in store.projects.values() if p["song_id"] == sid)
        if n:
            raise HTTPException(409, f"Sangen bruges af {n} optagelser og kan ikke slettes")
        store.delete_song(sid)
        store.audit("admin", "sang slettet", sid, ip_of(request))
        return {"ok": True}

    import re
    import threading

    FRAGMENT = re.compile(r"\.f\d+\.[A-Za-z0-9]+$|\.temp\.|\.part$|\.ytdl$")

    def scan_folder(progress, who: str, ip: str = ""):
        now_t = time.time()
        files = []
        for p in sorted(cfg.import_dir.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in songs.EXTS or FRAGMENT.search(p.name):
                continue
            if cfg.import_min_age_s and now_t - p.stat().st_mtime < cfg.import_min_age_s:
                continue  # filen er måske stadig ved at blive hentet
            files.append(p)
        done = set(store.db.get("imported", []))
        ok_sigs = set(store.db.get("imported_ok", []))
        todo = []
        for f in files:
            st = f.stat()
            sig = f"{f.relative_to(cfg.import_dir)}|{st.st_size}|{int(st.st_mtime)}"
            if sig not in done:
                todo.append((f, sig))
        added, errors = 0, []
        for i, (f, sig) in enumerate(todo):
            progress(i / max(1, len(todo)), f"Henter {f.name}")
            try:
                songs.import_file(store, f, move=False)
                added += 1
                done.add(sig)
                ok_sigs.add(sig)
            except Exception as e:
                errors.append({"file": f.name, "error": str(e)})
                if isinstance(e, ValueError):
                    done.add(sig)  # ugyldig fil: prøv ikke igen og igen
        if todo:
            store.db["imported"] = sorted(done)
            store.db["imported_ok"] = sorted(ok_sigs)
            store.save_db()
        if added or who == "admin":
            store.audit(who, f"importmappe scannet: {added} nye", "", ip)
        return {"found": len(files), "added": added, "skipped": len(files) - len(todo), "errors": errors}

    CLEAN_STATE = {"at": None, "deleted": 0, "errors": 0, "last_error": ""}

    def cleanup_metube(who: str = "system", ip: str = ""):
        """Sletter kun filer i importmappens undermappe metube, som studiet allerede har hentet ind og som er mindst IMPORT_CLEANUP_HOURS gamle."""
        hours = cfg.import_cleanup_hours
        res = {"enabled": hours > 0, "deleted": 0, "errors": 0}
        if hours <= 0:
            return res
        base = cfg.import_dir / "metube"
        if not base.is_dir():
            return res
        base_r = base.resolve()
        ok = set(store.db.get("imported_ok", []))
        cutoff = time.time() - hours * 3600
        for p in sorted(base.rglob("*")):
            try:
                if p.is_symlink() or not p.is_file() or p.suffix.lower() not in songs.EXTS or FRAGMENT.search(p.name):
                    continue
                if not p.resolve().is_relative_to(base_r):
                    continue
                st = p.stat()
                if max(st.st_mtime, st.st_ctime) > cutoff:
                    continue
                sig = f"{p.relative_to(cfg.import_dir)}|{st.st_size}|{int(st.st_mtime)}"
                if sig not in ok:
                    continue
                p.unlink()
                ok.discard(sig)
                res["deleted"] += 1
            except OSError as e:
                res["errors"] += 1
                CLEAN_STATE["last_error"] = str(e)[:200]
        if res["deleted"]:
            store.db["imported_ok"] = sorted(ok)
            store.save_db()
        CLEAN_STATE.update(at=time.time(), deleted=res["deleted"], errors=res["errors"])
        if res["deleted"] or who == "admin":
            store.audit(who, f"metube-mappe ryddet: {res['deleted']} filer slettet", "", ip)
        return res

    @app.post("/api/admin/import/cleanup")
    def import_cleanup(request: Request):
        need_admin(request)
        return cleanup_metube("admin", ip_of(request))

    @app.post("/api/admin/import/scan")
    def scan_import(request: Request):
        need_admin(request)
        ip = ip_of(request)
        return jobs.submit("import", "scan", lambda progress: scan_folder(progress, "admin", ip))

    if cfg.auto_import_minutes > 0:
        def auto_loop():
            time.sleep(30)
            last_clean = 0.0
            while True:
                try:
                    jobs.submit("import", "scan", lambda progress: scan_folder(progress, "auto"))
                except Exception as e:
                    print("Automatisk import fejlede:", e)
                try:
                    if cfg.import_cleanup_hours > 0 and time.time() - last_clean >= 86400:
                        time.sleep(60)  # lad scanningen blive færdig først
                        cleanup_metube("system")
                        last_clean = time.time()
                except Exception as e:
                    print("Oprydning fejlede:", e)
                time.sleep(cfg.auto_import_minutes * 60)

        threading.Thread(target=auto_loop, daemon=True, name="auto-import").start()

    # ------------------------------------------------------------------ admin: drift
    @app.get("/api/admin/health")
    def admin_health(request: Request):
        need_admin(request)
        du = shutil.disk_usage(cfg.data_dir)
        backs = sorted(cfg.backups.glob("*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
        last = None
        if backs:
            st = backs[0].stat()
            last = {"name": backs[0].name, "at": st.st_mtime, "size": st.st_size, "age_hours": round((time.time() - st.st_mtime) / 3600, 1)}
        try:
            ff = subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=10).stdout.decode().splitlines()[0]
        except Exception:
            ff = None
        return {
            "version": config.VERSION, "uptime_s": int(time.time() - START),
            "disk": {"total": du.total, "free": du.free, "used": du.used},
            "counts": {"profiles": len(store.profiles()), "songs": len(store.songs), "projects": len(store.projects)},
            "backup": last, "backup_count": len(backs), "ffmpeg": ff,
            "import_dir_files": sum(1 for p in cfg.import_dir.rglob("*") if p.is_file()),
            "cleanup": {"hours": cfg.import_cleanup_hours, **CLEAN_STATE},
            "backup_pending": (cfg.state / "backup.now").exists(),
            "backup_check": store.db.get("backup_check"),
            "kpi": extras.kpi(store),
            "drafts": {"days": cfg.draft_cleanup_days, "old": sum(1 for p in store.projects.values() if not p.get("saved") and cfg.draft_cleanup_days and p.get("updated", 0) < time.time() - cfg.draft_cleanup_days * 86400)},
            "metube_url": cfg.metube_url,
            "errors": [e for e in store.read_audit(200) if "fejl" in e.get("action", "").lower()][-5:],
        }

    @app.post("/api/admin/backup/now")
    def backup_now(request: Request):
        need_admin(request)
        (cfg.state / "backup.now").write_text(str(int(time.time())))
        store.audit("admin", "manuel backup bestilt", "", ip_of(request))
        return {"ok": True}

    @app.get("/api/admin/changelog")
    def changelog(request: Request):
        need_admin(request)
        p = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
        return {"version": config.VERSION, "text": p.read_text(encoding="utf-8") if p.exists() else ""}

    @app.get("/api/admin/log")
    def admin_log(request: Request):
        need_admin(request)
        return {"log": store.read_audit(200)}

    # ------------------------------------------------------------------ projekter
    @app.get("/api/projects")
    def list_projects(request: Request, owner: str = ""):
        need_profile(request)
        res = [pr for pr in store.projects.values() if (not owner or pr["owner"] == owner)]
        res.sort(key=lambda p: -p["updated"])
        return {"projects": [project_view(p) for p in res]}

    @app.post("/api/projects")
    def create_project(body: ProjectIn, request: Request):
        p = me_profile(request)
        if not p:
            raise HTTPException(400, "Vælg en profil først")
        if p.get("karaoke"):
            raise HTTPException(403, "Den her profil kan kun synge karaoke")
        s = store.songs.get(body.song_id)
        if not s:
            raise HTTPException(404, "Sangen findes ikke")
        pr = {
            "id": new_id(), "owner": p["id"], "song_id": s["id"], "title": s["title"], "created": now(), "updated": now(), "saved": False,
            "original": "daempet" if body.original == "daempet" else "med", "preset": presets.DEFAULT_PRESET, "overrides": {}, "backing_gain": 0.8, "vocal_gain": 1.0, "takes": [], "render": None,
        }
        store.save_project(pr)
        extras.touch_recent(store, p, s["id"])
        return project_view(pr)


    # ------------------------------------------------------------------ beat til en stemme
    def beat_dir(pid: str) -> Path:
        d = store.rec_dir(pid) / "beat"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @app.get("/api/beat/click.wav")
    def beat_click(bpm: int = 90):
        bpm = beats.clamp_bpm(bpm)
        d = cfg.data_dir / "cache"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"click_{bpm}.wav"
        if not p.exists():
            audio.write_wav(p, beats.click_track(bpm), audio.SR)
        return FileResponse(p, media_type="audio/wav", content_disposition_type="inline")

    @app.post("/api/beats")
    def beat_new(body: BeatIn, request: Request):
        p = me_profile(request)
        if not p:
            raise HTTPException(400, "Vælg en profil først")
        if p.get("karaoke"):
            raise HTTPException(403, "Den her profil kan kun synge karaoke")
        bpm = beats.clamp_bpm(body.bpm)
        pr = {
            "id": new_id(), "owner": p["id"], "song_id": "", "title": "Ny sang med beat", "created": now(), "updated": now(), "saved": False,
            "original": "med", "preset": presets.DEFAULT_PRESET, "overrides": {}, "backing_gain": 0.8, "vocal_gain": 1.0, "takes": [], "render": None,
            "beat": {"bpm": bpm, "options": []},
        }
        store.save_project(pr)
        return project_view(pr)

    def beat_vocal(pid: str) -> Path:
        return beat_dir(pid) / "vocal.wav"

    def inst_of(inst: str) -> tuple:
        t = beats.parse_inst(inst)
        if not t:
            raise HTTPException(400, "Vælg mindst ét instrument")
        return t

    def beat_wav(pr: dict, style: str, inst: tuple = ()) -> Path:
        inst = inst or beats.parse_inst(None)
        info = pr.get("beat") or {}
        opt = next((o for o in info.get("options", []) if o["id"] == style), None)
        if not opt:
            raise HTTPException(404, "Ukendt beat")
        k = beats.inst_key(inst)
        p = beat_dir(pr["id"]) / (f"{style}.wav" if k == "std" else f"{style}__{k}.wav")
        if not p.exists():
            st = beats.render_beat(style, opt["prog"], info["tonic"], info["bpm"], info["duration"] + 2.0, inst)
            audio.write_wav(p, st, audio.SR)
        return p

    @app.post("/api/projects/{pid}/beat/analyze")
    def beat_analyze(pid: str, request: Request):
        pr = project_or_404(pid)
        need_owner(request, pr)
        if not pr.get("beat") or not any(t.get("kept", True) for t in pr["takes"]):
            raise HTTPException(400, "Der er ingen stemme at lave beat til endnu")

        def work(progress):
            with store.lock:
                cur = store.projects[pid]
                t = next(t for t in cur["takes"] if t.get("kept", True))
                bpm = cur["beat"]["bpm"]
            rd = store.rec_dir(pid)
            progress(0.1, "Lytter til stemmen")
            y = render._load_mono_44k(rd / t["file"], t["offset_ms"])
            an = beats.analyze_vocal(y, bpm)
            sug = beats.suggestions(an, bpm)
            progress(0.6, "Gør stemmen klar til at høre sammen med beats")
            bd = beat_dir(pid)
            for old in bd.glob("*.wav"):
                old.unlink(missing_ok=True)
            render.render_take(rd / t["file"], beat_vocal(pid), "none", {}, None, None, t["offset_ms"], True)
            with store.lock:
                cur = store.projects[pid]
                cur["beat"] = {"bpm": bpm, "tonic": an["tonic"], "mode": an["mode"], "key_label": keydetect.key_label(an["tonic"], an["mode"]),
                               "duration": round(len(y) / audio.SR, 2), "options": sug, "chosen": None}
                store.save_project(cur)
            return {"project": pid}

        return jobs.submit("beat", pid, work)

    @app.get("/api/projects/{pid}/beat/{style}/preview.wav")
    def beat_preview(pid: str, style: str, request: Request, inst: str = ""):
        need_profile(request)
        pr = project_or_404(pid)
        it = inst_of(inst)
        if not beat_vocal(pid).exists():
            raise HTTPException(409, "Stemmen er ikke klar endnu")
        k = beats.inst_key(it)
        out = beat_dir(pid) / (f"{style}_preview.wav" if k == "std" else f"{style}__{k}_preview.wav")
        if not out.exists():
            render.render_mix(beat_wav(pr, style, it), [(beat_vocal(pid), 1.0)], out, 0.8)
        return FileResponse(out, media_type="audio/wav", content_disposition_type="inline")

    @app.post("/api/projects/{pid}/beat/{style}/choose")
    def beat_choose(pid: str, style: str, request: Request, inst: str = ""):
        pr = project_or_404(pid)
        need_owner(request, pr)
        it = inst_of(inst)
        src = beat_wav(pr, style, it)
        info = pr["beat"]
        opt = next(o for o in info["options"] if o["id"] == style)
        names = dict(beats.INSTRUMENTS)
        extra = "" if beats.inst_key(it) == "std" else " med " + ", ".join(names[x].lower() for x in it)
        title = f"Beat: {opt['label']}, {info['key_label']}, {info['bpm']} bpm{extra}"
        with store.lock:
            sid = pr.get("song_id") or new_id()
            d = store.song_dir(sid)
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, d / "backing.wav")
            (d / "backing_novocal.wav").unlink(missing_ok=True)
            owner = store.get_profile(pr["owner"])
            song = store.songs.get(sid) or {"id": sid, "added": now(), "demo": False}
            song.update({
                "title": title, "artist": owner["name"] if owner else "", "file": "backing.wav", "ext": ".wav", "has_video": False,
                "duration": round(sf.info(str(d / "backing.wav")).duration, 2), "size": (d / "backing.wav").stat().st_size,
                "key": {"tonic": info["tonic"], "mode": info["mode"], "confidence": 1.0, "source": "vocal"}, "bpm": info["bpm"],
            })
            song.pop("_hay", None)
            store.save_song(song)
            pr["song_id"] = sid
            pr["title"] = title
            pr["render"] = None
            info["chosen"] = style
            info["inst"] = list(it)
            store.save_project(pr)
        rd = store.rec_dir(pid)
        (rd / "mix.wav").unlink(missing_ok=True)
        (rd / "mix.mp3").unlink(missing_ok=True)
        return project_view(pr)

    @app.get("/api/projects/{pid}")
    def get_project(pid: str, request: Request):
        need_profile(request)
        return project_view(project_or_404(pid))

    @app.patch("/api/projects/{pid}")
    def patch_project(pid: str, body: ProjectPatch, request: Request):
        pr = project_or_404(pid)
        need_owner(request, pr)
        if body.title is not None and body.title.strip():
            pr["title"] = body.title.strip()[:120]
        if body.backing_gain is not None:
            pr["backing_gain"] = body.backing_gain
        if body.vocal_gain is not None:
            pr["vocal_gain"] = body.vocal_gain
        store.save_project(pr)
        return project_view(pr)

    @app.delete("/api/projects/{pid}")
    def delete_project(pid: str, request: Request):
        pr = project_or_404(pid)
        need_owner(request, pr)
        store.delete_project(pid)
        store.audit(actor(request), "sang slettet", pid, ip_of(request))
        return {"ok": True}

    @app.post("/api/projects/{pid}/takes")
    def add_take(
        pid: str,
        request: Request,
        file: UploadFile = File(...),
        track: int = Form(1),
        label: str = Form(""),
        pre_roll_ms: float = Form(0.0),
        latency_ms: float = Form(0.0),
        mic: str = Form(""),
    ):
        pr = project_or_404(pid)
        need_owner(request, pr)
        rd = store.rec_dir(pid)
        rd.mkdir(parents=True, exist_ok=True)
        tid = new_id()
        dst = rd / f"take_{tid}.wav"
        limit = 600 * 1024 * 1024
        size = 0
        with open(dst, "wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    out.close()
                    dst.unlink(missing_ok=True)
                    raise HTTPException(413, "Optagelsen er for stor")
                out.write(chunk)
        try:
            info = sf.info(str(dst))
        except Exception:
            dst.unlink(missing_ok=True)
            raise HTTPException(400, "Optagelsen kunne ikke læses som lyd")
        if info.format != "WAV" or not 8000 <= info.samplerate <= 96000 or not 1 <= info.channels <= 2:
            dst.unlink(missing_ok=True)
            raise HTTPException(400, "Optagelsen skal være en almindelig WAV-fil (mono eller stereo)")
        if info.duration < 0.5:
            dst.unlink(missing_ok=True)
            raise HTTPException(400, "Optagelsen er for kort")
        if info.duration > 15 * 60:
            dst.unlink(missing_ok=True)
            raise HTTPException(400, "Optagelsen er for lang")
        pre = max(-1000.0, min(8000.0, pre_roll_ms))
        lat = max(0.0, min(1500.0, latency_ms))
        take = {
            "id": tid, "track": max(1, min(4, track)), "label": (label or f"Spor {track}")[:40], "file": dst.name, "created": now(),
            "pre_roll_ms": round(pre, 1), "latency_ms": round(lat, 1), "offset_ms": round(pre + lat, 1), "mic": mic[:80],
            "kept": True, "duration": round(info.duration, 2), "sr": info.samplerate,
        }
        with store.lock:
            pr["takes"].append(take)
            store.save_project(pr)
        return {k: take[k] for k in ("id", "track", "label", "created", "duration", "kept", "mic")}

    @app.patch("/api/projects/{pid}/takes/{tid}")
    def patch_take(pid: str, tid: str, body: TakePatch, request: Request):
        pr = project_or_404(pid)
        need_owner(request, pr)
        for t in pr["takes"]:
            if t["id"] == tid:
                if body.kept is not None:
                    t["kept"] = body.kept
                if body.label is not None:
                    t["label"] = body.label[:40]
                store.save_project(pr)
                return project_view(pr)
        raise HTTPException(404, "Optagelsen findes ikke")

    @app.delete("/api/projects/{pid}/takes/{tid}")
    def delete_take(pid: str, tid: str, request: Request):
        pr = project_or_404(pid)
        need_owner(request, pr)
        t = next((t for t in pr["takes"] if t["id"] == tid), None)
        if not t:
            raise HTTPException(404, "Optagelsen findes ikke")
        with store.lock:
            pr["takes"] = [x for x in pr["takes"] if x["id"] != tid]
            for f in [store.rec_dir(pid) / t["file"], *list((store.rec_dir(pid) / "fx").glob(f"{tid}_*.wav"))]:
                f.unlink(missing_ok=True)
            if not any(x.get("kept", True) for x in pr["takes"]):
                pr["render"] = None
            store.save_project(pr)
        return project_view(pr)

    @app.get("/api/projects/{pid}/takes/{tid}.wav")
    def take_audio(pid: str, tid: str, request: Request):
        need_profile(request)
        pr = project_or_404(pid)
        t = next((t for t in pr["takes"] if t["id"] == tid), None)
        if not t:
            raise HTTPException(404, "Optagelsen findes ikke")
        return FileResponse(store.rec_dir(pid) / t["file"], media_type="audio/wav")

    @app.post("/api/projects/{pid}/render")
    def start_render(pid: str, body: RenderIn, request: Request):
        pr = project_or_404(pid)
        need_owner(request, pr)
        if body.preset not in presets.PRESETS:
            raise HTTPException(400, "Ukendt stemmeeffekt")
        if body.music not in music.MUSIC:
            raise HTTPException(400, "Ukendt musikvalg")
        if not any(t.get("kept", True) for t in pr["takes"]):
            raise HTTPException(400, "Der er ingen optagelse at lave effekt på endnu")
        ov = {k: getattr(body, k) for k in ("strength", "tau_ms", "reverb_wet") if getattr(body, k) is not None}
        bg = body.backing_gain if body.backing_gain is not None else pr.get("backing_gain", 0.8)
        vg = body.vocal_gain if body.vocal_gain is not None else pr.get("vocal_gain", 1.0)

        def work(progress):
            t_start = time.time()
            try:
                res = work_inner(progress)
            except Exception:
                extras.metric(store, False, time.time() - t_start)
                raise
            extras.metric(store, True, time.time() - t_start)
            return res

        def work_inner(progress):
            with store.lock:
                cur = store.projects.get(pid)
                if not cur:
                    raise RuntimeError("Sangen findes ikke mere")
                takes = [dict(t) for t in cur["takes"] if t.get("kept", True)]
                song = store.songs.get(cur["song_id"])
            key = (song or {}).get("key") or {}
            tonic, mode = key.get("tonic"), key.get("mode")
            if tonic is not None:
                tonic = (int(tonic) + music.shift_of(body.music)) % 12  # skalaen følger musikkens toneart
            rd = store.rec_dir(pid)
            fxd = rd / "fx"
            fxd.mkdir(parents=True, exist_ok=True)
            n = len(takes)
            vocals = []
            for i, t in enumerate(takes):
                src = rd / t["file"]
                k = render.params_key(body.preset, ov, tonic, mode, t["offset_ms"], True, src)
                dst = fxd / f"{t['id']}_{k}.wav"
                if not dst.exists():
                    render.render_take(
                        src, dst, body.preset, ov, tonic, mode, t["offset_ms"], True,
                        progress=lambda v, m, i=i: progress(0.02 + 0.9 * (i + v) / n, m),
                    )
                else:
                    dst.touch()
                # behold kun de seneste 8 versioner pr. optagelse
                olds = sorted(fxd.glob(f"{t['id']}_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
                for old in olds[8:]:
                    old.unlink(missing_ok=True)
                vocals.append((dst, vg))
            quiet = pr.get("original") == "daempet"
            backing = (novocal_path(song["id"]) if quiet else store.song_dir(song["id"]) / "backing.wav") if song else None
            mix = rd / "mix.wav"
            render.render_mix(backing, vocals, mix, bg, progress=progress, music=body.music, music_cache=rd / f"music_{body.music}{'_q' if quiet else ''}.wav")
            (rd / "mix.mp3").unlink(missing_ok=True)
            with store.lock:
                cur = store.projects.get(pid)
                if cur:
                    cur["preset"] = body.preset
                    cur["music"] = body.music
                    cur["overrides"] = ov
                    cur["backing_gain"], cur["vocal_gain"] = bg, vg
                    cur["render"] = {"preset": body.preset, "at": now()}
                    store.save_project(cur)
            return {"project": pid}

        return jobs.submit("render", pid, work)

    def mix_path(pid: str) -> Path:
        p = store.rec_dir(pid) / "mix.wav"
        if not p.exists():
            raise HTTPException(404, "Der er ikke lavet en færdig version endnu")
        return p

    def dl_name(pr: dict, ext: str) -> str:
        owner = store.get_profile(pr["owner"])
        return safe_filename(f"{pr.get('title') or 'Sang'} - {owner['name'] if owner else ''}".strip(" -")) + ext

    @app.get("/api/projects/{pid}/mix.wav")
    def mix_wav(pid: str, request: Request, download: int = 0):
        need_profile(request)
        pr = project_or_404(pid)
        return FileResponse(mix_path(pid), media_type="audio/wav", filename=dl_name(pr, ".wav") if download else None, content_disposition_type="attachment" if download else "inline")

    @app.get("/api/projects/{pid}/mix.mp3")
    def mix_mp3(pid: str, request: Request, download: int = 0):
        need_profile(request)
        pr = project_or_404(pid)
        w = mix_path(pid)
        m = store.rec_dir(pid) / "mix.mp3"
        if not m.exists() or m.stat().st_mtime < w.stat().st_mtime:
            audio.to_mp3(w, m)
        return FileResponse(m, media_type="audio/mpeg", filename=dl_name(pr, ".mp3") if download else None, content_disposition_type="attachment" if download else "inline")

    def build_export(pr: dict, target: Path) -> list[str]:
        """Skriv mix og enkeltspor ind i en mappe. Returnerer filnavne."""
        pid = pr["id"]
        rd = store.rec_dir(pid)
        target.mkdir(parents=True, exist_ok=True)
        names = []
        shutil.copy2(mix_path(pid), target / "Færdig sang.wav")
        names.append("Færdig sang.wav")
        m = rd / "mix.mp3"
        if not m.exists() or m.stat().st_mtime < (rd / "mix.wav").stat().st_mtime:
            audio.to_mp3(rd / "mix.wav", m)
        shutil.copy2(m, target / "Færdig sang.mp3")
        names.append("Færdig sang.mp3")
        s = store.songs.get(pr["song_id"])
        if s and (store.song_dir(s["id"]) / "backing.wav").exists():
            shutil.copy2(store.song_dir(s["id"]) / "backing.wav", target / "Instrumental.wav")
            names.append("Instrumental.wav")
        rd_fx = rd / "fx"
        rr = pr.get("render") or {}
        for i, t in enumerate([t for t in pr["takes"] if t.get("kept", True)], 1):
            raw = rd / t["file"]
            if raw.exists():
                shutil.copy2(raw, target / f"Stemme {i} (rå).wav")
                names.append(f"Stemme {i} (rå).wav")
            fxs = sorted(rd_fx.glob(f"{t['id']}_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
            if fxs:
                shutil.copy2(fxs[0], target / f"Stemme {i} (med effekt).wav")
                names.append(f"Stemme {i} (med effekt).wav")
        names += build_stems(pr, rd, target)
        return names

    def build_stems(pr: dict, rd: Path, target: Path) -> list[str]:
        """Stemme og musik som hver sin fil, så de kan blandes om i et andet program."""
        import numpy as np

        out = []
        (target / "Stems").mkdir(exist_ok=True)
        vg = float(pr.get("vocal_gain", 1.0))
        vocal = None
        for t in [t for t in pr["takes"] if t.get("kept", True)]:
            fxs = sorted((rd / "fx").glob(f"{t['id']}_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not fxs:
                continue
            v, sr = audio.read_wav(fxs[0])
            v = audio.resample(v, sr, audio.SR)
            v = np.repeat(v, 2, axis=1) if v.shape[1] == 1 else v[:, :2]
            if vocal is None:
                vocal = np.zeros_like(v)
            if len(v) > len(vocal):
                vocal = np.pad(vocal, ((0, len(v) - len(vocal)), (0, 0)))
            vocal[: len(v)] += v * vg
        if vocal is not None:
            pk = float(np.max(np.abs(vocal))) or 1.0
            audio.write_wav(target / "Stems" / "Stemme (med effekt).wav", vocal * (0.97 / pk if pk > 0.97 else 1.0), audio.SR)
            out.append("Stems/Stemme (med effekt).wav")
        quiet = pr.get("original") == "daempet"
        music_id = pr.get("music", "original")
        cache = rd / f"music_{music_id}{'_q' if quiet else ''}.wav"
        src = cache if music_id != "original" and cache.exists() else (novocal_path(pr["song_id"]) if quiet and pr["song_id"] in store.songs else store.song_dir(pr["song_id"]) / "backing.wav")
        if src and Path(src).exists():
            b, sr = audio.read_wav(Path(src))
            b = audio.resample(b, sr, audio.SR)
            b = np.repeat(b, 2, axis=1) if b.shape[1] == 1 else b[:, :2]
            b = b * float(pr.get("backing_gain", 0.8))
            pk = float(np.max(np.abs(b))) or 1.0
            audio.write_wav(target / "Stems" / "Musik.wav", b * (0.97 / pk if pk > 0.97 else 1.0), audio.SR)
            out.append("Stems/Musik.wav")
        return out

    @app.get("/api/projects/{pid}/export.zip")
    def export_zip(pid: str, bg: BackgroundTasks, request: Request):
        need_profile(request)
        pr = project_or_404(pid)
        mix_path(pid)
        tmpd = Path(tempfile.mkdtemp(prefix="export-", dir=cfg.exports))
        names = build_export(pr, tmpd / "files")
        zpath = tmpd / "sang.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
            for n in names:
                z.write(tmpd / "files" / n, n)
        bg.add_task(shutil.rmtree, tmpd, True)
        return FileResponse(zpath, media_type="application/zip", filename=dl_name(pr, ".zip"))

    @app.post("/api/projects/{pid}/save")
    def save_project(pid: str, request: Request, title: str = Form("")):
        pr = project_or_404(pid)
        need_owner(request, pr)
        mix_path(pid)
        if title.strip():
            pr["title"] = title.strip()[:120]
        pr["saved"] = True
        store.save_project(pr)
        owner = store.get_profile(pr["owner"])
        folder = cfg.exports / safe_filename(owner["name"] if owner else "Ukendt") / safe_filename(pr.get("title") or "Sang")
        build_export(pr, folder)
        store.audit(actor(request), "sang gemt", pid, ip_of(request))
        return project_view(pr)

    # ------------------------------------------------------------------ tillæg (v0.9)
    from types import SimpleNamespace
    extras.register(app, SimpleNamespace(
        store=store, cfg=cfg, jobs=jobs, me_profile=me_profile, need_profile=need_profile, need_admin=need_admin, need_owner=need_owner,
        project_or_404=project_or_404, project_view=project_view, mix_path=mix_path, actor=actor, ip_of=ip_of,
    ))
    pads.register(app, SimpleNamespace(store=store, cfg=cfg, need_profile=need_profile, need_admin=need_admin))
    extras.start_draft_cleanup(store, cfg)

    # ------------------------------------------------------------------ statiske filer
    app.mount("/", StaticFiles(directory=cfg.static_dir, html=True), name="static")
    app.state.store = store
    app.state.cfg = cfg
    app.state.jobs = jobs
    return app
