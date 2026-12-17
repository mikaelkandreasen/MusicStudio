"""CSV-udtræk og masseopdatering af sangoplysninger. Hver række har sangens tag (id), så den rigtige sang opdateres."""
from __future__ import annotations

import csv
import io

from . import keydetect, songs
from .store import Store, new_id, now

HEADER = ["tag", "titel", "kunstner", "genre", "type", "mappe", "toneart", "dur_mol", "varighed", "fil"]
ALIAS = {"foreslået mappe": "mappe", "foreslaaet mappe": "mappe", "foreslaet mappe": "mappe", "mapper": "mappe", "title": "titel", "artist": "kunstner", "kunstner/artist": "kunstner"}
READ_ONLY = {"varighed", "fil"}
MODE_OUT = {"major": "dur", "minor": "mol", "chromatic": "alle toner"}
MODE_IN = {"dur": "major", "major": "major", "mol": "minor", "minor": "minor", "alle toner": "chromatic", "alle": "chromatic", "chromatic": "chromatic", "kromatisk": "chromatic"}
NOTE_ALIAS = {"C#": 1, "D#": 3, "Gb": 6, "G#": 8, "A#": 10, "H": 11, "Cb": 11, "Fb": 4, "E#": 5, "B#": 0}


def _fmt_dur(sec: float) -> str:
    sec = int(round(sec or 0))
    return f"{sec // 60}:{sec % 60:02d}"


def export_csv(store: Store) -> str:
    names = {f["id"]: f["name"] for f in store.folders()}
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    w.writerow(HEADER)
    for s in sorted(store.songs.values(), key=lambda s: (s.get("artist", "").lower(), s.get("title", "").lower())):
        k = s.get("key") or {}
        w.writerow([
            s["id"], s.get("title", ""), s.get("artist", ""), s.get("genre", ""), s.get("type", ""),
            "|".join(names[f] for f in s.get("folders", []) if f in names),
            keydetect.NOTE_NAMES[int(k.get("tonic", 0)) % 12] if k.get("mode") in ("major", "minor") else "",
            MODE_OUT.get(k.get("mode", ""), ""), _fmt_dur(s.get("duration", 0)), s.get("file", ""),
        ])
    return "\ufeff" + out.getvalue()  # BOM, så Excel åbner æ, ø og å rigtigt


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _note(txt: str):
    t = txt.strip()
    if not t:
        return None
    for i, n in enumerate(keydetect.NOTE_NAMES):
        if t.lower() == n.lower():
            return i
    for k, v in NOTE_ALIAS.items():
        if t.lower() == k.lower():
            return v
    raise ValueError(f"ukendt toneart “{t}”")


def plan(store: Store, raw: bytes) -> dict:
    """Læser CSV og siger, hvad der ville ændres. Rører ikke noget."""
    text = _decode(raw)
    if not text.strip():
        raise ValueError("Filen er tom")
    first = text.splitlines()[0]
    delim = ";" if first.count(";") >= first.count(",") else ","
    rd = csv.reader(io.StringIO(text), delimiter=delim)
    rows = list(rd)
    head = [h.strip().lower().lstrip("\ufeff") for h in rows[0]]
    head = [ALIAS.get(h, h) for h in head]
    by_title = "tag" not in head
    if by_title and "titel" not in head:
        raise ValueError("Filen mangler kolonnen tag (og titel). Hent en frisk CSV fra studiet, og ret i den.")
    idx = {h: i for i, h in enumerate(head) if h}
    known = set(HEADER)
    unknown_cols = [h for h in head if h and h not in known]
    folder_by_name = {f["name"].lower(): f for f in store.folders()}
    genre_by_name = {g.lower(): g for g in songs.GENRES}
    changes, errors, unchanged, seen, total = [], [], 0, set(), 0
    title_index: dict[str, list[str]] = {}
    if by_title:
        from .store import fold
        for sid, sg in store.songs.items():
            title_index.setdefault(fold(sg.get("title", "")), []).append(sid)
    new_folders: list[str] = []

    def cell(r, name):
        i = idx.get(name)
        return r[i].strip() if i is not None and i < len(r) else None

    for ln, r in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in r):
            continue
        total += 1
        if by_title:
            from .store import fold
            found = title_index.get(fold(cell(r, "titel") or ""), [])
            if len(found) != 1:
                errors.append({"line": ln, "msg": f"Titlen “{cell(r, 'titel')}” " + ("findes ikke i studiet" if not found else "passer på flere sange, så der skal bruges tag") + ". Rækken er sprunget over."})
                continue
            tag = found[0]
        else:
            tag = (cell(r, "tag") or "").strip()
        s = store.songs.get(tag)
        if not s:
            errors.append({"line": ln, "msg": f"Tagget “{tag}” findes ikke i studiet. Rækken er sprunget over."})
            continue
        if tag in seen:
            errors.append({"line": ln, "msg": f"Tagget {tag} står flere gange. Rækken er sprunget over."})
            continue
        seen.add(tag)
        upd, fields, bad = {}, [], False
        t = cell(r, "titel")
        if t is not None and t and t != s.get("title", ""):
            upd["title"] = t[:120]; fields.append(("titel", s.get("title", ""), t[:120]))
        a = cell(r, "kunstner")
        if a is not None and a != s.get("artist", ""):
            upd["artist"] = a[:120]; fields.append(("kunstner", s.get("artist", ""), a[:120]))
        g = cell(r, "genre")
        if g is not None and g != s.get("genre", ""):
            if g == "":
                upd["genre"] = ""; fields.append(("genre", s.get("genre", ""), ""))
            elif g.lower() in genre_by_name:
                gg = genre_by_name[g.lower()]
                if gg != s.get("genre", ""):
                    upd["genre"] = gg; fields.append(("genre", s.get("genre", ""), gg))
            else:
                errors.append({"line": ln, "msg": f"Genren “{g}” findes ikke. Brug en af: {', '.join(songs.GENRES)}. Rækken er sprunget over."}); bad = True
        ty = cell(r, "type")
        if ty is not None and ty != s.get("type", "") and not bad:
            tmap = {x.lower(): x for x in songs.TYPES}
            if ty == "":
                upd["type"] = ""; fields.append(("type", s.get("type", ""), ""))
            elif ty.lower() in tmap:
                tt = tmap[ty.lower()]
                if tt != s.get("type", ""):
                    upd["type"] = tt; fields.append(("type", s.get("type", ""), tt))
            else:
                errors.append({"line": ln, "msg": f"Typen “{ty}” findes ikke. Brug en af: {', '.join(songs.TYPES)}. Rækken er sprunget over."}); bad = True
        fm = cell(r, "mappe")
        if fm is not None and not bad:
            want = [x.strip() for x in fm.replace(",", "|").split("|") if x.strip()]
            cur_names = [next((f["name"] for f in store.folders() if f["id"] == i), "") for i in s.get("folders", [])]
            if sorted(x.lower() for x in want) != sorted(x.lower() for x in cur_names if x):
                upd["folders"] = want; fields.append(("mapper", " | ".join(cur_names), " | ".join(want)))
                for x in want:
                    if x.lower() not in folder_by_name and x.lower() not in [n.lower() for n in new_folders]:
                        new_folders.append(x[:40])
        tn, md = cell(r, "toneart"), cell(r, "dur_mol")
        if (tn is not None or md is not None) and not bad:
            try:
                k = s.get("key") or {}
                tonic = _note(tn) if tn else k.get("tonic", 0)
                mode = MODE_IN.get(md.lower()) if md else k.get("mode", "major")
                if md and mode is None:
                    raise ValueError(f"ukendt dur/mol “{md}”. Brug dur, mol eller alle toner")
                if tn and not md and k.get("mode") not in ("major", "minor"):
                    mode = "major"
                if (tonic, mode) != (k.get("tonic"), k.get("mode")) and not (mode == "chromatic" and k.get("mode") == "chromatic"):
                    upd["tonic"], upd["mode"] = int(tonic or 0), mode
                    old = (keydetect.key_label(k.get("tonic"), k.get("mode")) if k else "")
                    fields.append(("toneart", old, keydetect.key_label(int(tonic or 0), mode)))
            except ValueError as e:
                errors.append({"line": ln, "msg": f"{e}. Rækken er sprunget over."}); bad = True
        if bad:
            continue
        if upd:
            changes.append({"tag": tag, "title": s.get("title", ""), "fields": [{"field": f, "old": o, "new": n} for f, o, n in fields], "_upd": upd})
        else:
            unchanged += 1
    return {"total": total, "changed": len(changes), "unchanged": unchanged, "errors": errors,
            "ignored_columns": unknown_cols, "matched_by": "titel" if by_title else "tag", "new_folders": new_folders, "changes": changes}


def apply(store: Store, result: dict) -> int:
    """Gennemfører ændringerne fra plan()."""
    n = 0
    for ch in result["changes"]:
        upd = ch["_upd"]
        s = store.songs[ch["tag"]]
        if any(k in upd for k in ("title", "artist", "genre", "type", "tonic")):
            songs.update_song(store, ch["tag"], upd.get("title"), upd.get("artist"), upd.get("tonic"), upd.get("mode"), upd.get("genre"), upd.get("type"))
        if "folders" in upd:
            ids = []
            for name in upd["folders"]:
                f = next((f for f in store.folders() if f["name"].lower() == name.lower()), None)
                if not f:
                    f = {"id": new_id(), "name": name[:40], "owner": "admin", "created": now()}
                    with store.lock:
                        store.folders().append(f)
                        store.save_db()
                if f["id"] not in ids:
                    ids.append(f["id"])
            s = store.songs[ch["tag"]]
            s["folders"] = ids
            store.save_song(s)
        n += 1
    return n


def public(result: dict) -> dict:
    out = {k: v for k, v in result.items() if k != "changes"}
    out["changes"] = [{k: v for k, v in c.items() if k != "_upd"} for c in result["changes"]]
    return out
