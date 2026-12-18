"""Tillæg fra v0.9: favoritter, omslag, sanggaver, kopi, versioner, lydtest, backlog, KPI, backupkontrol og drift."""
from __future__ import annotations

import copy
import hashlib
import html
import shutil
import tarfile
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import audio, beats, config, presets, render
from .store import new_id, now, safe_filename

BACKLOG_SEED = [
    ("Flerspors-optagelse (multitrack)", "Flere stemmer og instrumenter som egne spor med fri redigering. Fravalgt i v0.9: stor ændring og ikke nødvendig for børnenes brug."),
    ("Avanceret mixer", "EQ, kompressor og automation pr. spor. Fravalgt: gør brugerfladen sværere for børn."),
    ("Syv-trins statusmodel for sange", "Fx kladde, optaget, behandlet, delt, arkiveret. Fravalgt: de tre nuværende statusser er nok."),
    ("Udvidet KPI og ressourceovervågning pr. job", "CPU og hukommelse pr. render. Fravalgt: Overblik viser kun få nøgletal; brug Grafana eller Uptime Kuma udenfor appen, hvis det bliver nødvendigt."),
    ("Produktside og markedsføring", "Landingsside, demovideo og USP-tekster. Fravalgt: appen er til familien, ikke til salg."),
    ("Krypteret backup uden for huset", "Backup med kryptering til en ekstern lagerplads. Fravalgt for nu; rclone-opsætningen findes allerede som valgfri fjernkopi."),
    ("Fuld adgangskode-login for børn", "Fravalgt: valgfri PIN pr. profil dækker behovet."),
    ("Fastlåst version af Caddy og MeTube", "Fravalgt: kan tages op, hvis en opdatering ødelægger noget."),
    ("Tidsgrænse pr. dag pr. profil", "Fra gennemgangen mod saem-design-kids: en voksen kan sætte en daglig grænse, og når den nås, afsluttes venligt uden straf."),
    ("Fast øvre lydstyrke for høretelefoner", "Fra saem-design-kids: grænse for lydstyrke sat af en voksen, især for Leg."),
    ("Læs op ved længere tekster", "Fra saem-design-kids: knappen Læs op for tekster på over to sætninger i stilen Leg."),
    ("Login-historik og Log alle enheder ud", "Fra saem-admin: oversigt over admin-logins og en knap, der afviser alle profil-cookies."),
    ("Tofaktor til admin", "Fra saem-admin. Fravalgt for nu, fordi studiet kun er på hjemmenetværket; tag det op, hvis det åbnes mod internettet."),
    ("Eksportér egne data (stilen Pro)", "Fra saem-design-kids: en profil kan hente alt, den ejer, som en zip."),
    ("Gammel 'prompt' ved omdøbning", "Skift den indbyggede browserdialog ud med en dialog i SAEM-design."),
]

KPI_DAYS = 30


def metric(store, ok: bool, secs: float, kind: str = "render") -> None:
    with store.lock:
        m = store.db.setdefault("metrics", [])
        m.append({"t": now(), "kind": kind, "ok": bool(ok), "s": round(float(secs), 2)})
        del m[:-500]
        store.save_db()


def kpi(store) -> dict:
    cut = now() - KPI_DAYS * 86400
    m = [x for x in store.db.get("metrics", []) if x["t"] >= cut and x.get("kind") == "render"]
    ok = [x["s"] for x in m if x["ok"]]
    return {
        "days": KPI_DAYS,
        "takes": sum(len(p.get("takes", [])) for p in store.projects.values()),
        "projects": len(store.projects),
        "saved": sum(1 for p in store.projects.values() if p.get("saved")),
        "renders": len(m), "failed_renders": sum(1 for x in m if not x["ok"]),
        "avg_render_s": round(sum(ok) / len(ok), 1) if ok else None,
    }


def cleanup_drafts(store, cfg) -> int:
    """Slet ikke-gemte kladder, der ikke er rørt i DRAFT_CLEANUP_DAYS dage. Gemte sange røres aldrig."""
    days = cfg.draft_cleanup_days
    if not days:
        return 0
    cut = now() - days * 86400
    n = 0
    for pid, pr in list(store.projects.items()):
        if not pr.get("saved") and pr.get("updated", now()) < cut:
            store.delete_project(pid)
            n += 1
    if n:
        store.audit("system", f"{n} gamle kladder slettet automatisk")
    return n


def touch_recent(store, p: dict, sid: str) -> None:
    with store.lock:
        r = [x for x in p.get("recent", []) if x != sid]
        r.insert(0, sid)
        p["recent"] = r[:12]
        store.save_db()


class GiftIn(BaseModel):
    to: str = ""
    note: str = Field("", max_length=200)


class VersionIn(BaseModel):
    label: str = Field("", max_length=60)


class PreviewIn(BaseModel):
    preset: str


class BacklogIn(BaseModel):
    title: str = Field("", max_length=120)
    note: str = Field("", max_length=600)
    done: Optional[bool] = None


class LydIn(BaseModel):
    ok: bool = False
    note: str = Field("", max_length=200)


_COVER = [("#0B1F3A", "#F7F6F2", "#C9A66B"), ("#33445E", "#F7F6F2", "#C9A66B"), ("#EDEBE3", "#0B1F3A", "#8A6A2F"), ("#5A6B85", "#F7F6F2", "#EDEBE3"), ("#F7F6F2", "#0B1F3A", "#8A6A2F")]


def cover_svg(sid: str, title: str) -> str:
    h = int(hashlib.sha1(sid.encode()).hexdigest(), 16)
    bg, fg, ac = _COVER[h % len(_COVER)]
    words = [w for w in title.replace("-", " ").split() if w[:1].isalpha()] or ["?"]
    ini = (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper()
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" role="img" aria-label="Omslag">'
        f'<rect width="200" height="200" fill="{bg}"/>'
        f'<rect x="20" y="20" width="160" height="160" fill="none" stroke="{ac}" stroke-width="1"/>'
        f'<text x="100" y="118" text-anchor="middle" font-family="Georgia, serif" font-size="64" fill="{fg}">{html.escape(ini)}</text>'
        f'<rect x="80" y="140" width="40" height="2" fill="{ac}"/></svg>'
    )


def register(app, c) -> None:
    """c: samling af hjælpefunktioner fra create_app."""
    store, cfg, jobs = c.store, c.cfg, c.jobs

    def prof(request: Request) -> dict:
        p = c.me_profile(request)
        if not p:
            raise HTTPException(401, "Vælg en profil først")
        return p

    # ---------- favoritter og seneste ----------
    @app.get("/api/my/songs")
    def my_songs(request: Request):
        p = prof(request)
        return {"favs": [s for s in p.get("favs", []) if s in store.songs], "recent": [s for s in p.get("recent", []) if s in store.songs]}

    @app.post("/api/my/fav/{sid}")
    def toggle_fav(sid: str, request: Request):
        p = prof(request)
        if sid not in store.songs:
            raise HTTPException(404, "Sangen findes ikke")
        with store.lock:
            f = list(p.get("favs", []))
            f.remove(sid) if sid in f else f.insert(0, sid)
            p["favs"] = f[:60]
            store.save_db()
        return {"favs": p["favs"]}

    @app.post("/api/my/recent/{sid}")
    def add_recent(sid: str, request: Request):
        p = prof(request)
        if sid in store.songs:
            touch_recent(store, p, sid)
        return {"ok": True}

    @app.get("/api/songs/{sid}/cover.svg")
    def cover(sid: str):
        s = store.songs.get(sid)
        if not s:
            raise HTTPException(404, "Sangen findes ikke")
        return Response(cover_svg(sid, s["title"]), media_type="image/svg+xml")

    # ---------- sanggave og kopi ----------
    @app.post("/api/projects/{pid}/gift")
    def gift(pid: str, body: GiftIn, request: Request):
        pr = c.project_or_404(pid)
        c.need_owner(request, pr)
        if body.to and not store.get_profile(body.to):
            raise HTTPException(404, "Modtageren findes ikke")
        pr["gift"] = {"to": body.to, "note": body.note.strip(), "at": now()} if (body.to or body.note.strip()) else None
        store.save_project(pr)
        return c.project_view(pr)

    @app.post("/api/projects/{pid}/fork")
    def fork(pid: str, request: Request):
        src = c.project_or_404(pid)
        c.need_profile(request)
        p = prof(request)
        if p.get("karaoke"):
            raise HTTPException(403, "Den her profil kan kun synge karaoke")
        nid = new_id()
        sd, dd = store.rec_dir(pid), store.rec_dir(nid)
        if sd.exists():
            shutil.copytree(sd, dd, ignore=shutil.ignore_patterns("mix.wav", "mix.mp3", "fx", "versions", "prev", "music_*"))
        else:
            dd.mkdir(parents=True, exist_ok=True)
        pr = copy.deepcopy(src)
        owner = store.get_profile(src["owner"])
        pr.update(
            id=nid, owner=p["id"], created=now(), updated=now(), saved=False, render=None, gift=None, versions=[],
            title=(f"{src.get('title') or 'Sang'} (fortsat af {p['name']})")[:120],
            forked_from={"id": pid, "owner_name": owner["name"] if owner else "Ukendt"},
        )
        if src.get("beat") and src.get("song_id") in store.songs:  # beatets lyd er projektets egen: kopiér, så originalen ikke ændres
            sid = new_id()
            shutil.copytree(store.song_dir(src["song_id"]), store.song_dir(sid))
            song = copy.deepcopy(store.songs[src["song_id"]])
            song["id"] = sid
            store.save_song(song)
            pr["song_id"] = sid
        store.save_project(pr)
        touch_recent(store, p, pr["song_id"])
        store.audit(p["id"], "sang kopieret", f"{pid} -> {nid}", c.ip_of(request))
        return c.project_view(pr)

    # ---------- versioner ----------
    def vdir(pid: str) -> Path:
        d = store.rec_dir(pid) / "versions"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @app.get("/api/projects/{pid}/versions")
    def versions(pid: str, request: Request):
        c.need_profile(request)
        return {"versions": c.project_or_404(pid).get("versions", [])}

    @app.post("/api/projects/{pid}/versions")
    def make_version(pid: str, body: VersionIn, request: Request):
        pr = c.project_or_404(pid)
        c.need_owner(request, pr)
        mix = c.mix_path(pid)
        vs = pr.setdefault("versions", [])
        n = max([v["n"] for v in vs], default=0) + 1
        audio.to_mp3(mix, vdir(pid) / f"v{n}.mp3")
        beat = pr.get("beat") or {}
        vs.append({
            "n": n, "at": now(), "label": body.label.strip() or f"Version {n}", "app_version": config.VERSION,
            "preset": pr.get("preset"), "music": pr.get("music", "original"), "overrides": pr.get("overrides", {}),
            "backing_gain": pr.get("backing_gain", 0.8), "vocal_gain": pr.get("vocal_gain", 1.0), "original": pr.get("original", "med"),
            "kept": {t["id"]: bool(t.get("kept", True)) for t in pr.get("takes", [])},
            "beat": {"style": beat.get("chosen"), "inst": beat.get("inst") or []} if beat else None,
        })
        while len(vs) > 10:
            old = vs.pop(0)
            (vdir(pid) / f"v{old['n']}.mp3").unlink(missing_ok=True)
        store.save_project(pr)
        return {"versions": vs}

    @app.get("/api/projects/{pid}/versions/{n}.mp3")
    def version_audio(pid: str, n: int, request: Request):
        c.need_profile(request)
        c.project_or_404(pid)
        p = vdir(pid) / f"v{n}.mp3"
        if not p.exists():
            raise HTTPException(404, "Versionen findes ikke")
        return FileResponse(p, media_type="audio/mpeg", content_disposition_type="inline")

    @app.post("/api/projects/{pid}/versions/{n}/restore")
    def restore_version(pid: str, n: int, request: Request):
        pr = c.project_or_404(pid)
        c.need_owner(request, pr)
        v = next((x for x in pr.get("versions", []) if x["n"] == n), None)
        if not v:
            raise HTTPException(404, "Versionen findes ikke")
        pr.update(preset=v["preset"], music=v["music"], overrides=v["overrides"], backing_gain=v["backing_gain"], vocal_gain=v["vocal_gain"], original=v["original"])
        for t in pr.get("takes", []):
            if t["id"] in v["kept"]:
                t["kept"] = v["kept"][t["id"]]
        store.save_project(pr)
        store.audit(c.actor(request), f"version {n} gendannet", pid, c.ip_of(request))
        return c.project_view(pr)

    # ---------- effekt med ét tryk ----------
    @app.post("/api/projects/{pid}/preview")
    def preview(pid: str, body: PreviewIn, request: Request):
        pr = c.project_or_404(pid)
        c.need_owner(request, pr)
        if body.preset not in presets.PRESETS:
            raise HTTPException(400, "Ukendt stemmeeffekt")
        take = next((t for t in pr["takes"] if t.get("kept", True)), None)
        if not take:
            raise HTTPException(400, "Der er ingen optagelse at prøve effekten på endnu")

        def work(progress):
            rd = store.rec_dir(pid)
            pd = rd / "prev"
            pd.mkdir(exist_ok=True)
            crop = pd / f"crop_{take['id']}.wav"
            if not crop.exists():
                y = render._load_mono_44k(rd / take["file"], max(0.0, take["offset_ms"]))
                audio.write_wav(crop, np.stack([y[: audio.SR * 8]] * 1, 1) if y.ndim == 1 else y[: audio.SR * 8], audio.SR)
            dst = pd / f"{take['id']}_{body.preset}.wav"
            if not dst.exists():
                song = store.songs.get(pr["song_id"]) or {}
                key = song.get("key") or {}
                render.render_take(crop, dst, body.preset, {}, key.get("tonic"), key.get("mode"), 0.0, True)
            return {"project": pid}

        return jobs.submit("preview", f"{pid}:{body.preset}", work)

    @app.get("/api/projects/{pid}/preview.wav")
    def preview_audio(pid: str, preset: str, request: Request):
        c.need_profile(request)
        pr = c.project_or_404(pid)
        take = next((t for t in pr["takes"] if t.get("kept", True)), None)
        p = store.rec_dir(pid) / "prev" / f"{take['id']}_{preset}.wav" if take and preset in presets.PRESETS else None
        if not p or not p.exists():
            raise HTTPException(404, "Prøven er ikke klar endnu")
        return FileResponse(p, media_type="audio/wav", content_disposition_type="inline")

    # ---------- admin: backlog ----------
    have = {x["title"] for x in store.db.get("backlog", [])}
    fresh = [(t, n) for t, n in BACKLOG_SEED if t not in have]
    if fresh:  # nye standardpunkter lægges til ved opdatering; ændrede eller slettede punkter røres ikke
        store.db.setdefault("backlog", []).extend({"id": new_id(), "title": t, "note": n, "done": False, "created": now(), "source": f"gennemgang {config.VERSION}"} for t, n in fresh)
        store.save_db()

    @app.get("/api/admin/backlog")
    def backlog(request: Request):
        c.need_admin(request)
        return {"items": store.db["backlog"]}

    @app.post("/api/admin/backlog")
    def backlog_add(body: BacklogIn, request: Request):
        c.need_admin(request)
        if not body.title.strip():
            raise HTTPException(400, "Skriv en titel")
        it = {"id": new_id(), "title": body.title.strip(), "note": body.note.strip(), "done": False, "created": now(), "source": "tilføjet i Admin"}
        with store.lock:
            store.db["backlog"].append(it)
            store.save_db()
        return it

    @app.patch("/api/admin/backlog/{bid}")
    def backlog_edit(bid: str, body: BacklogIn, request: Request):
        c.need_admin(request)
        it = next((x for x in store.db["backlog"] if x["id"] == bid), None)
        if not it:
            raise HTTPException(404, "Punktet findes ikke")
        with store.lock:
            if body.title.strip():
                it["title"] = body.title.strip()
            it["note"] = body.note.strip() if body.note is not None else it["note"]
            if body.done is not None:
                it["done"] = body.done
            store.save_db()
        return it

    @app.delete("/api/admin/backlog/{bid}")
    def backlog_del(bid: str, request: Request):
        c.need_admin(request)
        with store.lock:
            store.db["backlog"] = [x for x in store.db["backlog"] if x["id"] != bid]
            store.save_db()
        return {"ok": True}

    @app.get("/api/admin/backlog.md")
    def backlog_md(request: Request):
        c.need_admin(request)
        lines = [
            "# Backlog for Familiens musikstudie (Music Studio)", "",
            f"Eksporteret fra version {config.VERSION}. Giv filen til Claude, når et punkt skal bygges.",
            "Appen er en selvhostet FastAPI-app (Python, Docker, Dockhand) med SAEM-design; leveres som zip med .git via GitHub Desktop.", "",
            "## Åbne punkter", "",
        ]
        for it in store.db["backlog"]:
            if not it["done"]:
                lines += [f"- [ ] **{it['title']}** ({it.get('source', '')})", f"  {it['note']}" if it["note"] else ""]
        lines += ["", "## Lukkede punkter", ""]
        for it in store.db["backlog"]:
            if it["done"]:
                lines.append(f"- [x] {it['title']}")
        return PlainTextResponse("\n".join(x for x in lines if x is not None) + "\n", media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="music-studio-backlog.md"'})

    # ---------- admin: lydtest ----------
    CHECKS = [
        "Alle stilarter kan høres uden knas, hak eller kraftig støj",
        "Trommer og bas er i takt med hinanden",
        "Beatbox og dakke dak-bas lyder som tænkt og ligger på de rigtige slag",
        "Stemmeeffekterne Min stemme, Popstjerne og Robot lyder pæne på en barnestemme",
        "Lydstyrken i den færdige sang er behagelig, og intet klipper",
    ]

    def demo_beat(style: str, inst: tuple):
        prog = beats.PROGRESSIONS["major"][0][1]
        return beats.render_beat(style, prog, 0, 96, 10.0, inst)

    @app.get("/api/admin/lydtest")
    def lydtest(request: Request):
        c.need_admin(request)
        st = store.db.get("lydtest", {}).get(config.VERSION, {})
        return {
            "version": config.VERSION, "checks": CHECKS, "checked": st.get("checks", {}),
            "styles": [{"id": k, "label": beats.STYLES[k]["label"], **st.get("styles", {}).get(k, {"ok": False, "note": ""})} for k in beats.ORDER],
            "instruments": [{"id": k, "label": v} for k, v in beats.INSTRUMENTS],
        }

    @app.put("/api/admin/lydtest/{key}")
    def lydtest_set(key: str, body: LydIn, request: Request):
        c.need_admin(request)
        if key not in beats.ORDER and key not in range(len(CHECKS)) and not (key.isdigit() and int(key) < len(CHECKS)):
            raise HTTPException(404, "Ukendt punkt")
        with store.lock:
            v = store.db.setdefault("lydtest", {}).setdefault(config.VERSION, {"styles": {}, "checks": {}})
            if key.isdigit():
                v["checks"][key] = body.ok
            else:
                v["styles"][key] = {"ok": body.ok, "note": body.note.strip()}
            store.save_db()
        return {"ok": True}

    @app.get("/api/admin/lydtest/{style}.wav")
    def lydtest_wav(style: str, request: Request, inst: str = ""):
        c.need_admin(request)
        if style not in beats.STYLES:
            raise HTTPException(404, "Ukendt stil")
        t = beats.parse_inst(inst)
        d = cfg.data_dir / "cache"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"lydtest_{config.VERSION}_{style}_{beats.inst_key(t)}.wav"
        if not p.exists():
            audio.write_wav(p, demo_beat(style, t), audio.SR)
        return FileResponse(p, media_type="audio/wav", content_disposition_type="inline")

    # ---------- admin: backupkontrol ----------
    @app.post("/api/admin/backup/check")
    def backup_check(request: Request):
        c.need_admin(request)
        backs = sorted(cfg.backups.glob("*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not backs:
            res = {"ok": False, "name": None, "problem": "Der er ingen sikkerhedskopier endnu"}
        else:
            f = backs[0]
            try:
                names, size = set(), 0
                with tarfile.open(f, "r:gz") as tf:
                    for m in tf:
                        names.add(m.name.split("/")[0])
                        if m.isfile():
                            size += m.size
                            ex = tf.extractfile(m)
                            while ex and ex.read(1 << 20):
                                pass
                need = {"state", "samples", "projects", "recordings"}
                miss = sorted(need - names)
                res = {"ok": not miss, "name": f.name, "files_bytes": size, "folders": sorted(names), "problem": ("Mangler: " + ", ".join(miss)) if miss else ""}
            except Exception as e:
                res = {"ok": False, "name": f.name, "problem": f"Arkivet kan ikke læses: {str(e)[:120]}"}
        res["at"] = now()
        with store.lock:
            store.db["backup_check"] = res
            store.save_db()
        store.audit("admin", "backup kontrolleret: " + ("ok" if res["ok"] else "fejl"), res.get("name") or "", c.ip_of(request))
        return res

    # ---------- om ----------
    @app.get("/api/about")
    def about():
        return {
            "name": "Familiens musikstudie", "version": config.VERSION,
            "developer": "Mikael Kældsø Andreasen", "company": "SAEM", "built_with": "Claude fra Anthropic",
            "licenses": {"code": "MIT", "design": "SAEM-designlicens (LICENSE-DESIGN.md)"},
        }


def start_draft_cleanup(store, cfg) -> None:
    if not cfg.draft_cleanup_days:
        return
    cleanup_drafts(store, cfg)

    def loop():
        while True:
            time.sleep(3600)
            try:
                cleanup_drafts(store, cfg)
            except Exception as e:  # skal aldrig vælte appen
                print("Oprydning af kladder fejlede:", e)

    threading.Thread(target=loop, daemon=True, name="drafts").start()
