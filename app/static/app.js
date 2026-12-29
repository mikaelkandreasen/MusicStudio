/* Familiens musikstudie – brugerflade. Ingen eksterne kald. */
"use strict";
const $app = document.getElementById("app");
const LS = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
};
const S = { cfg: null, admin: false, profile: null, cleanup: [] };

/* ---------- hjælpere ---------- */
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "text") el.textContent = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(c));
  return el;
}
function toast(msg, err) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.className = err ? "err" : ""; t.style.display = "block";
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.style.display = "none"), err ? 7000 : 3500);
}
async function api(path, opt = {}) {
  const headers = { "X-Studio": "1", ...(opt.headers || {}) };
  if (S.profile) headers["X-Profile"] = S.profile.id;
  let body = opt.body;
  if (opt.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opt.json); }
  let r;
  try { r = await fetch("/api" + path, { method: opt.method || "GET", headers, body }); }
  catch (e) { throw new Error("Studiet svarer ikke. Tjek netværket og prøv igen"); }
  if (!r.ok) {
    let d = "Noget gik galt";
    try { const j = await r.json(); d = typeof j.detail === "string" ? j.detail : d; } catch (e) {}
    const err = new Error(d); err.status = r.status; throw err;
  }
  return r.status === 204 ? null : r.json();
}
const fmtTime = (s) => { s = Math.round(s); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
const fmtSize = (b) => (b > 1e9 ? (b / 1e9).toFixed(1) + " GB" : (b / 1e6).toFixed(0) + " MB");
const fmtDate = (t) => new Date(t * 1000).toLocaleString("da-DK", { dateStyle: "short", timeStyle: "short" });
function dot(color) { return h("span", { class: "dot c-" + (color || "muted") }); }
function confirmBox(text, yes = "Ja, slet", danger = true, no = "Nej, behold") {
  return new Promise((res) => {
    const d = h("dialog", {}, h("p", { text }), h("div", { class: "row end" },
      h("button", { onclick: () => { d.close(); res(false); } }, no),
      h("button", { class: danger ? "danger" : "primary", onclick: () => { d.close(); res(true); } }, yes)));
    d.addEventListener("close", () => { d.remove(); res(false); });
    document.body.append(d); d.showModal();
  });
}
function onLeave(fn) { S.cleanup.push(fn); }
function setPage(...nodes) { $app.replaceChildren(...nodes.filter((x) => x != null && x !== false)); window.scrollTo(0, 0); }
function back(href, text = "Tilbage") { return h("p", { class: "backlink" }, h("a", { href }, "← " + text)); }
async function pollJob(id, onProgress) {
  for (;;) {
    const j = await api("/jobs/" + id);
    if (onProgress) onProgress(j);
    if (j.status === "done") return j.result;
    if (j.status === "error") throw new Error(j.error || "Opgaven fejlede");
    await new Promise((r) => setTimeout(r, 600));
  }
}

function friendly(e) {
  const m = (e && e.message) || String(e || ""), n = e && e.name;
  if (typeof isLeg === "function" && isLeg() && !/Failed to fetch|NetworkError|Load failed/i.test(m) && !n && !(e && [401, 413, 429].includes(e.status))) return "Det lykkedes ikke. Prøv igen.";
  if (n === "NotAllowedError") return "Browseren fik ikke lov til at bruge mikrofonen. Tryk på hængelåsen ved adressen, og vælg Tillad.";
  if (n === "NotFoundError") return "Der er ingen mikrofon. Tjek, at den sidder i, og prøv igen.";
  if (n === "NotReadableError") return "Mikrofonen bruges af et andet program. Luk det, og prøv igen.";
  if (n === "OverconstrainedError") return "Den valgte mikrofon findes ikke mere. Bed en admin vælge en anden under Admin, Mikrofon.";
  if (n === "SecurityError") return "Browseren vil kun optage på en sikker adresse (https).";
  if (e && e.status === 401) return "Vælg din profil igen. Tryk på Skift profil.";
  if (e && e.status === 413) return "Filen er for stor.";
  if (e && e.status === 429) return "Prøv igen om et par minutter.";
  if (/Failed to fetch|NetworkError|Load failed/i.test(m)) return "Studiet svarer ikke. Tjek netværket og prøv igen.";
  return m || "Noget gik galt. Prøv igen.";
}

/* ---------- start ---------- */
async function loadConfig() {
  S.cfg = await api("/config");
  S.admin = S.cfg.admin;
  const id = LS.get("profile", null);
  S.profile = S.cfg.profiles.find((p) => p.id === id) || null;
  if (S.profile) {
    // Lyd og download kan ikke sende headere, så enheden bærer profilen i en signeret cookie
    const me = await api("/me").catch(() => null);
    if (!me || !me.profile || me.profile.id !== S.profile.id) {
      if (S.profile.locked && !S.admin) { S.profile = null; LS.set("profile", null); }
      else await api(`/profiles/${S.profile.id}/select`, { method: "POST", json: {} }).catch(() => {});
    }
  }
  renderTop();
}
function renderTop() {
  const who = document.getElementById("who");
  who.replaceChildren(...(S.profile ? [dot(S.profile.color), S.profile.name] : []));
  document.getElementById("switch").hidden = !S.profile;
  document.getElementById("adminlink").textContent = S.admin ? "Admin (logget ind)" : "Admin";
  document.getElementById("logout").hidden = !S.admin;
  const foot = document.getElementById("foot");
  if (typeof applyStyleUi === "function") applyStyleUi();
  if (foot && S.cfg) foot.replaceChildren("Familiens musikstudie · version " + S.cfg.version, " · ", h("a", { href: "#/om" }, "Om Music Studio"), ...(S.admin ? [" · ", h("a", { href: "#/admin/om" }, "Ændringslog")] : []));
}
async function adminLogout() { await api("/admin/logout", { method: "POST" }); S.cfg = null; location.hash = "#/home"; await loadConfig(); renderTop(); toast("Du er logget ud af admin"); }
document.getElementById("logout").addEventListener("click", adminLogout);
document.getElementById("switch").addEventListener("click", async () => { await api("/profiles/leave", { method: "POST" }).catch(() => {}); S.profile = null; LS.set("profile", null); renderTop(); location.hash = "#/"; });

const routes = [];
function route(re, fn) { routes.push([re, fn]); }
async function router() {
  S.cleanup.splice(0).forEach((f) => { try { f(); } catch (e) {} });
  const path = location.hash.replace(/^#/, "") || "/";
  try {
    if (!S.cfg) await loadConfig();
    const needProfile = !/^\/(admin|om)/.test(path);
    if (needProfile && !S.profile && path !== "/") { location.hash = "#/"; return; }
    // karaokeprofil: kun sangvalg og syng med
    const kind = S.profile && S.profile.kind;
    if (kind === "karaoke" && !/^\/(songs\/sing|sing\/[\w-]+|om|admin.*)?$/.test(path)) { location.hash = "#/songs/sing"; return; }
    if (kind === "let" && !/^\/(home|songs\/record|record\/[\w-]+|beat|beat\/[\w-]+|pads|pads\/[\w-]+|mine\/play|project\/[\w-]+|album|om|admin.*)?$/.test(path)) { location.hash = "#/home"; return; }
    for (const [re, fn] of routes) {
      const m = path.match(re);
      if (m) { await fn(...m.slice(1).map(decodeURIComponent)); $app.focus({ preventScroll: true }); return; }
    }
    location.hash = "#/";
  } catch (e) {
    setPage(h("h1", { text: "Det gik ikke helt som det skulle" }), h("p", { class: "lead", text: friendly(e) }), h("p", {}, h("a", { class: "btn primary", href: "#/" }, "Til forsiden")));
  }
}
window.addEventListener("hashchange", router);
// Hold skærmen tændt, mens man optager, synger eller laver beats (touch-enheder slukker ellers skærmen)
let wakeLock = null;
async function keepAwake() {
  const need = /^#\/(record|sing|beat|pads|songs\/(record|sing)|projects?)/.test(location.hash) || /\/(record|sing|beat)/.test(location.hash);
  try {
    if (need && !wakeLock && navigator.wakeLock) { wakeLock = await navigator.wakeLock.request("screen"); wakeLock.addEventListener("release", () => { wakeLock = null; }); }
    else if (!need && wakeLock) { await wakeLock.release(); wakeLock = null; }
  } catch (e) { /* ikke understøttet eller afvist */ }
}
window.addEventListener("hashchange", keepAwake);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") keepAwake(); });
setTimeout(keepAwake, 600);

/* ---------- profilvalg og forside ---------- */
route(/^\/$/, async () => {
  await loadConfig();
  if (!S.profile) {
    const ps = S.cfg.profiles;
    setPage(
      h("p", { class: "eyebrow" }, "Familiens musikstudie"),
      h("h1", { text: "Hvem synger i dag?" }),
      ps.length
        ? h("div", { class: "profiles" }, ps.map((p) => profileButton(p)))
        : h("div", { class: "hint" }, "Der er ingen profiler endnu. En admin opretter dem under ", h("a", { href: "#/admin" }, "Admin"), "."),
    );
    return;
  }
  location.hash = S.profile.kind === "karaoke" ? "#/songs/sing" : "#/home";
});

route(/^\/home$/, async () => {
  const kind = S.profile.kind || "studio";
  const tile = (n, title, text, href) => h("a", { class: "tile", href }, h("div", { class: "n" }, n), h("h2", { text: title }), h("p", { text }));
  const big = (icon, title, text, href) => h("a", { class: "tile bigtile", href }, iconSvg(icon), h("h2", { text: title }), h("p", { text }));
  const extra = h("div", { class: "stack", style: "margin-top:28px" });
  const tiles = kind === "let"
    ? [big("mic", "Optag", "Vælg en sang og syng.", "#/songs/record"),
       big("pad", "Lav et beat", "Tryk på pads og lav musik.", "#/pads"),
       big("note", "Mine sange", "Lyt til dem, du har lavet.", "#/mine/play")]
    : [tile("1", "Optag en sang", "Vælg en sang og syng. Bagefter vælger du en stemme.", "#/songs/record"),
       tile("2", "Auto-Tune", "Gør en optagelse til robot, popstjerne eller alien.", "#/mine/tune"),
       tile("3", "Syng med", "Syng med på sangen og se teksten. Uden optagelse.", "#/songs/sing"),
       tile("4", "Mine sange", "Lyt til det, du har lavet, og gem det.", "#/mine/play"),
       tile("5", "Lav et beat", "Syng først. Bagefter får du forslag til beats, der passer til din stemme.", "#/beat"),
       tile("6", "Pads og loops", "Spil på pads, optag egne lyde, og byg beats og loops.", "#/pads"),
       tile("7", "Familiealbum", "Alle de gemte sange i familien, med store afspilningsknapper.", "#/album")];
  setPage(h("p", { class: "eyebrow" }, "Hej " + S.profile.name), h("h1", { text: t({ leg: "Lad os lave musik", studio: "Skab dit eget lydbillede.", pro: "Lav noget, der er dit.", d: "Hvad vil du lave?" }) }), h("div", { class: "tiles" }, tiles), extra);
  homeExtras(extra);
});

/* ---------- sangvalg ---------- */
route(/^\/songs\/(record|sing)$/, async (mode) => {
  const st = { q: "", letter: "", sort: LS.get("sort", "title"), genre: LS.get("genre", ""), folder: LS.get("folder", ""), type: LS.get("type", ""), view: "" };
  const kind = S.profile.kind || "studio";
  let my = { favs: [], recent: [] };
  try { my = await api("/my/songs"); } catch (e) { /* uden profil */ }
  const list = h("div", { class: "list" });
  const letters = h("div", { class: "letters" });
  const count = h("p", { class: "muted" });
  const folderBar = h("div", { class: "letters" });
  const folderTools = h("div", { class: "folderbar" });
  const input = h("input", { type: "search", placeholder: "Søg på titel, kunstner eller genre", "aria-label": "Søg", autocomplete: "off" });
  const sortSel = h("select", { "aria-label": "Sortér efter" }, [["title", "Titel"], ["artist", "Kunstner"], ["genre", "Genre"], ["type", "Type"], ["new", "Nyeste"]].map(([v, t]) => h("option", { value: v, selected: st.sort === v }, t)));
  const genreSel = h("select", { "aria-label": "Genre" });
  const typeSel = h("select", { "aria-label": "Type" });
  let data = null, openId = null;
  const save = () => { LS.set("sort", st.sort); LS.set("genre", st.genre); LS.set("folder", st.folder); LS.set("type", st.type); };

  async function newFolder(name, song) {
    try {
      const f = await api("/folders", { method: "POST", json: { name } });
      if (song) await api(`/songs/${song.id}/folders`, { method: "PUT", json: { folders: [...song.folders, f.id] } });
      toast("Mappen er lavet"); await load();
    } catch (e) { toast(e.message, true); }
  }
  function panelFor(s) {
    const checks = data.folders.map((f) => {
      const cb = h("input", { type: "checkbox", checked: s.folders.includes(f.id) });
      cb.addEventListener("change", async () => {
        const next = cb.checked ? [...s.folders, f.id] : s.folders.filter((x) => x !== f.id);
        try { const r = await api(`/songs/${s.id}/folders`, { method: "PUT", json: { folders: next } }); s.folders = r.folders; await load(); } catch (e) { toast(e.message, true); cb.checked = !cb.checked; }
      });
      return h("label", { class: "chk" }, cb, f.name);
    });
    const nm = h("input", { type: "text", placeholder: "Ny mappe, fx Fødselsdag", maxlength: 40, "aria-label": "Navn på ny mappe" });
    return h("div", { class: "folderpanel" }, h("b", { text: "Læg i mapper" }),
      ...(checks.length ? checks : [h("p", { class: "muted", text: "Der er ingen mapper endnu. Lav den første herunder." })]),
      h("div", { class: "row" }, nm, h("button", { onclick: () => nm.value.trim() && newFolder(nm.value.trim(), s) }, "Lav mappe og læg sangen i den")));
  }
  function row(s) {
    const wrap = h("div", { class: "songrow" });
    const names = (s.folders || []).map((id) => (data.folders.find((f) => f.id === id) || {}).name).filter(Boolean);
    const main = h("button", { class: "item", onclick: () => (location.hash = `#/${mode}/${s.id}`) },
      h("div", { class: "t" }, h("b", { text: s.title }), h("span", { text: [s.artist, s.genre, fmtTime(s.duration), s.key.label, names.length ? "Mappe: " + names.join(", ") : ""].filter(Boolean).join(" · ") })),
      s.type && kind !== "let" ? h("span", { class: "tag" }, s.type) : null, s.has_video && kind !== "let" ? h("span", { class: "tag" }, "Video") : null);
    main.prepend(h("img", { class: "cov", src: `/api/songs/${s.id}/cover.svg`, alt: "", width: 48, height: 48, loading: "lazy" }));
    const fav = h("button", { class: "favbtn" + (my.favs.includes(s.id) ? " on" : ""), "aria-pressed": String(my.favs.includes(s.id)), "aria-label": my.favs.includes(s.id) ? "Fjern fra favoritter" : "Gør til favorit",
      onclick: async () => { try { const r = await api(`/my/fav/${s.id}`, { method: "POST" }); my.favs = r.favs; await load(); } catch (e) { toast(friendly(e), true); } } }, iconSvg("heart"));
    const mapBtn = S.admin ? h("button", { "aria-expanded": String(openId === s.id), onclick: () => { openId = openId === s.id ? null : s.id; load(); } }, "Mapper") : null;
    wrap.append(h("div", { style: "display:flex;align-items:center" }, main, h("div", { class: "side" }, fav, mapBtn)));
    if (S.admin && openId === s.id) wrap.append(panelFor(s));
    return wrap;
  }
  async function load() {
    const q = { q: st.q, letter: st.letter, sort: st.sort, genre: st.genre, folder: st.folder, type: st.type };
    const r = data = await api("/songs?" + new URLSearchParams(q));
    if (st.view === "fav") r.songs = r.songs.filter((s) => my.favs.includes(s.id));
    if (st.view === "recent") { r.songs = r.songs.filter((s) => my.recent.includes(s.id)); r.songs.sort((x, y) => my.recent.indexOf(x.id) - my.recent.indexOf(y.id)); }
    if (st.folder && !r.folders.some((f) => f.id === st.folder)) { st.folder = ""; save(); return load(); }
    const kids = [];
    let last = null;
    for (const s of r.songs) {
      const g = st.sort === "artist" ? (s.artist || "Uden kunstner") : st.sort === "genre" ? (s.genre || "Uden genre") : st.sort === "type" ? (s.type || "Uden type") : null;
      if (g !== null && g !== last) { kids.push(h("h3", { class: "grp", text: g })); last = g; }
      kids.push(row(s));
    }
    list.replaceChildren(...(kids.length ? kids : [h("p", { class: "muted", style: "padding:20px 8px" }, r.total ? (st.folder ? "Mappen har ingen sange, der matcher." + (S.admin ? " Brug knappen Mapper ved en sang for at lægge den i mappen." : "") : "Ingen sange matcher. Prøv et andet ord.") : "Der er ingen sange endnu. Bed en admin om at tilføje nogle.")]));
    folderBar.replaceChildren(h("button", { class: !st.folder && !st.view ? "on" : "", onclick: () => { st.folder = ""; st.view = ""; save(); load(); } }, "Alle sange"),
      h("button", { class: st.view === "fav" ? "on" : "", onclick: () => { st.view = "fav"; st.folder = ""; load(); } }, `Favoritter (${my.favs.length})`),
      h("button", { class: st.view === "recent" ? "on" : "", onclick: () => { st.view = "recent"; st.folder = ""; load(); } }, "Seneste"),
      ...r.folders.map((f) => h("button", { class: st.folder === f.id ? "on" : "", onclick: () => { st.folder = f.id; st.view = ""; save(); load(); } }, `${f.name} (${f.count})`)),
      ...(!S.admin ? [] : [h("button", { onclick: () => { const nm = h("input", { type: "text", placeholder: "Navn på mappen", maxlength: 40, "aria-label": "Navn på ny mappe" }); const ok = h("button", { class: "primary", onclick: () => nm.value.trim() && newFolder(nm.value.trim()) }, "Lav mappe"); folderTools.replaceChildren(nm, ok, h("button", { onclick: () => folderTools.replaceChildren() }, "Fortryd")); nm.focus(); } }, "Ny mappe")]));
    const cur = r.folders.find((f) => f.id === st.folder);
    if (S.admin && cur && !folderTools.querySelector("input")) {
      folderTools.replaceChildren(h("span", { class: "muted", text: "Mappen " + cur.name + ":" }),
        h("button", { onclick: () => { const nm = h("input", { type: "text", value: cur.name, maxlength: 40, "aria-label": "Nyt navn" }); folderTools.replaceChildren(nm, h("button", { class: "primary", onclick: async () => { try { await api("/folders/" + cur.id, { method: "PATCH", json: { name: nm.value } }); folderTools.replaceChildren(); load(); } catch (e) { toast(e.message, true); } } }, "Gem navn"), h("button", { onclick: () => load() }, "Fortryd")); nm.focus(); } }, "Omdøb"),
        h("button", { class: "danger", onclick: async () => { if (await confirmBox(`Slet mappen “${cur.name}”? Sangene bliver i studiet.`)) { try { await api("/folders/" + cur.id, { method: "DELETE" }); st.folder = ""; save(); folderTools.replaceChildren(); load(); } catch (e) { toast(e.message, true); } } } }, "Slet mappen"));
    } else if (!cur && !folderTools.querySelector("input")) folderTools.replaceChildren();
    genreSel.replaceChildren(h("option", { value: "" }, "Alle genrer"), ...r.genres.map((g) => h("option", { value: g.name === "-" ? "-" : g.name, selected: st.genre === g.name, disabled: g.count === 0 && st.genre !== g.name }, `${g.name === "-" ? "Uden genre" : g.name} (${g.count})`)));
    genreSel.value = st.genre;
    typeSel.replaceChildren(h("option", { value: "" }, "Alle typer"), ...r.types.map((g) => h("option", { value: g.name, selected: st.type === g.name, disabled: g.count === 0 && st.type !== g.name }, `${g.name === "-" ? "Uden type" : g.name} (${g.count})`)));
    typeSel.value = st.type;
    const all = [["", "Alle"], ...r.letters.map((l) => [l, l])];
    letters.replaceChildren(...all.map(([v, t]) => h("button", { class: st.letter === v ? "on" : "", onclick: () => { st.letter = v; load(); } }, t)));
    if (st.view && !r.songs.length) list.replaceChildren(h("p", { class: "muted", style: "padding:20px 8px" }, st.view === "fav" ? "Du har ingen favoritter endnu. Tryk på hjertet ved en sang." : "Du har ikke brugt nogen sange endnu."));
    count.textContent = r.songs.length + " af " + r.total + " sange" + (st.sort === "artist" ? ". Bogstaverne er kunstnerens første bogstav." : "");
  }
  sortSel.addEventListener("change", () => { st.sort = sortSel.value; st.letter = ""; save(); load(); });
  genreSel.addEventListener("change", () => { st.genre = genreSel.value; save(); load(); });
  typeSel.addEventListener("change", () => { st.type = typeSel.value; save(); load(); });
  let tm; input.addEventListener("input", () => { clearTimeout(tm); tm = setTimeout(() => { st.q = input.value; load(); }, 200); });
  setPage(...(S.profile.karaoke ? [] : [back("#/home")]), h("p", { class: "eyebrow" }, mode === "record" ? "Optag en sang" : S.profile.karaoke ? "Karaoke" : "Syng med"), h("h1", { text: "Vælg en sang" }),
    h("div", { class: "search" }, input), folderBar, folderTools,
    ...(kind === "let" ? [count] : [h("div", { class: "filters" }, h("div", {}, h("label", {}, "Sortér efter"), sortSel), h("div", {}, h("label", {}, "Genre"), genreSel), h("div", {}, h("label", {}, "Type"), typeSel)), letters, count]),
    list);
  await load(); input.focus();
});

/* ---------- fuld skærm ---------- */
(function () {
  const b = document.getElementById("fs");
  if (!b || !document.fullscreenEnabled) return;
  b.hidden = false;
  const sync = () => { const t = document.fullscreenElement ? "Luk fuld skærm" : "Fuld skærm"; b.setAttribute("aria-label", t); b.title = t; };
  b.addEventListener("click", async () => { try { if (document.fullscreenElement) await document.exitFullscreen(); else await document.documentElement.requestFullscreen(); } catch (e) { toast("Browseren tillod ikke fuld skærm", true); } });
  document.addEventListener("fullscreenchange", sync); sync();
})();

/* ---------- indstillinger til mikrofon (på denne computer) ---------- */
const mic = {
  get id() { return LS.get("micId", ""); }, get id2() { return LS.get("micId2", ""); },
  get duet() { return LS.get("duet", false) && !!this.id2; }, get adjust() { return LS.get("latAdjust", 0); },
};
function audioConstraints(deviceId) {
  const c = { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 };
  if (deviceId) c.deviceId = { exact: deviceId };
  return { audio: c };
}

/* ---------- optager ---------- */
class Capture {
  constructor(deviceId) { this.deviceId = deviceId; this.chunks = []; this.n = 0; this.marks = {}; this.onlevel = null; }
  async open() {
    try { this.stream = await navigator.mediaDevices.getUserMedia(audioConstraints(this.deviceId)); }
    catch (e) {
      if (this.deviceId && e.name === "OverconstrainedError") { this.stream = await navigator.mediaDevices.getUserMedia(audioConstraints("")); }
      else throw e;
    }
    this.ctx = new AudioContext({ latencyHint: "interactive" });
    await this.ctx.audioWorklet.addModule("/recorder-worklet.js");
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "rec-worklet", { numberOfInputs: 1, numberOfOutputs: 0 });
    this.node.port.onmessage = (e) => {
      const d = e.data;
      if (d.pcm) { this.chunks.push(d.pcm); this.n += d.pcm.length; if (this.onchunk) this.onchunk(d.pcm); }
      else if (d.level !== undefined) { if (this.onlevel) this.onlevel(d.level); }
      else if (d.mark && this.marks[d.mark]) this.marks[d.mark](d.at);
      else if (d.done && this.doneRes) this.doneRes(d.total);
    };
    src.connect(this.node);
    const t = this.stream.getAudioTracks()[0];
    this.label = t.label; this.settings = t.getSettings();
    return this;
  }
  get sampleRate() { return this.ctx.sampleRate; }
  autoLatencyMs() { return ((this.ctx.baseLatency || 0) + (this.ctx.outputLatency || 0) + (this.settings.latency || 0)) * 1000; }
  mark() { return new Promise((res) => { const k = String(Math.random()); this.marks[k] = res; this.node.port.postMessage({ mark: k }); }); }
  async stop() {
    const total = await new Promise((res) => { this.doneRes = res; this.node.port.postMessage({ stop: true }); });
    this.stream.getTracks().forEach((t) => t.stop());
    await this.ctx.close().catch(() => {});
    const out = new Float32Array(this.n); let o = 0;
    for (const c of this.chunks) { out.set(c, o); o += c.length; }
    return out;
  }
  abort() { try { this.stream.getTracks().forEach((t) => t.stop()); this.ctx.close(); } catch (e) {} }
}
function wavBlob(f32, sr) {
  const n = f32.length, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
  const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, n * 2, true);
  for (let i = 0, o = 44; i < n; i++, o += 2) { const s = Math.max(-1, Math.min(1, f32[i])); v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true); }
  return new Blob([buf], { type: "audio/wav" });
}
function peakOf(f) { let p = 0; for (let i = 0; i < f.length; i += 3) { const a = Math.abs(f[i]); if (a > p) p = a; } return p; }

route(/^\/record\/([\w-]+)$/, async (sid) => {
  const song = await api("/songs/" + sid);
  let cap = null, cap2 = null, recording = false, project = null, stopAuto = () => {};
  const video = h("video", { playsinline: true, preload: "auto", src: `/api/songs/${sid}/media` });
  const overlay = h("div", { class: "overlay", hidden: true });
  const cover = song.has_video ? null : h("div", { class: "cover" }, song.title);
  const meterBar = h("i"); const meter = h("div", { class: "meter", "aria-hidden": "true" }, meterBar);
  const status = h("p", { class: "lead" }, "Sæt høretelefonerne på, og tryk så på knappen.");
  const rec = recIndicator();
  const startBtn = h("button", { class: "primary big" }, "Start optagelse");
  const stopBtn = h("button", { class: "big", hidden: true }, "Stop");
  const hints = h("div", { class: "stack" });
  let quiet = false;
  const track = new Audio(); track.preload = "auto";
  const optWith = h("button", { class: "on" }, h("b", { text: "Med original" }), h("span", { text: "Du hører sangeren og synger med" }));
  const optQuiet = h("button", {}, h("b", { text: "Kun musik" }), h("span", { text: "Sangstemmen dæmpes. Passer ikke til lydfiler, der allerede er uden stemme" }));
  const pickOrig = (q) => { quiet = q; optWith.className = q ? "" : "on"; optQuiet.className = q ? "on" : ""; };
  optWith.onclick = () => pickOrig(false); optQuiet.onclick = () => pickOrig(true);
  const origBox = h("div", {}, h("h3", { text: "Originalens sangstemme" }), h("div", { class: "fx" }, optWith, optQuiet));
  hints.append(h("div", { class: "hint" }, "Brug høretelefoner. Ellers hører mikrofonen sangen fra højttaleren, og stemmen bliver rodet."));
  const dev = mic.id ? "" : "Mikrofon: computerens standard. En admin kan vælge en anden under Admin, Mikrofon.";
  if (dev) hints.append(h("p", { class: "muted", text: dev }));
  onLeave(() => { try { video.pause(); track.pause(); } catch (e) {} if (cap) cap.abort(); if (cap2) cap2.abort(); });

  async function begin() {
    startBtn.disabled = true;
    try {
      status.textContent = "Åbner mikrofonen. Svar ja, hvis browseren spørger.";
      if (!navigator.mediaDevices || !window.AudioWorklet) throw new Error("Browseren kan ikke optage her. Brug Chrome og adressen med https.");
      await micCheck(status, meterBar);
      status.textContent = "Åbner mikrofonen. Svar ja, hvis browseren spørger.";
      cap = new Capture(mic.id); await cap.open();
      cap.onlevel = (l) => { meterBar.style.width = Math.min(100, l * 130) + "%"; meterBar.className = l > 0.95 ? "hot" : ""; };
      if (mic.duet) { cap2 = new Capture(mic.id2); await cap2.open(); }
      if (quiet) {
        track.src = `/api/songs/${sid}/audio?vocal=off`;
        await new Promise((res, rej) => { track.oncanplaythrough = res; track.onerror = () => rej(new Error("Sangstemmen kan ikke dæmpes på den her sang. Vælg Med original.")); track.load(); });
      }
      video.muted = quiet; video.currentTime = 0; track.currentTime = 0;
      for (let i = 3; i >= 1; i--) { overlay.hidden = false; overlay.textContent = i; status.textContent = "Gør dig klar"; await new Promise((r) => setTimeout(r, 1000)); }
      overlay.hidden = true;
      const t0 = performance.now();
      const [m1, m2] = await Promise.all([cap.mark().then((a) => a), cap2 ? cap2.mark() : null]);
      await Promise.all([video.play(), quiet ? track.play() : null]);
      const pre1 = (m1 / cap.sampleRate) * 1000, pre2 = m2 != null ? (m2 / cap2.sampleRate) * 1000 : 0;
      recording = true; startBtn.hidden = true; stopBtn.hidden = false; status.textContent = "Du synger nu"; recOn(rec);
      cap.pre = pre1; if (cap2) cap2.pre = pre2;
      stopAuto = autosaveStart(cap, { sid, title: song.title, quiet, profile: S.profile.id, pre: pre1, lat: Math.max(0, Math.round(cap.autoLatencyMs() + mic.adjust)), mic: (cap.label || "").slice(0, 80) });
      await new Promise((res) => { video.onended = res; track.onended = res; stopBtn.onclick = res; });
      await finish();
    } catch (e) {
      if (cap) cap.abort(); if (cap2) cap2.abort(); cap = cap2 = null;
      startBtn.disabled = false; startBtn.hidden = false; stopBtn.hidden = true; overlay.hidden = true; video.pause(); track.pause();
      stopAuto();
      status.textContent = friendly(e);
      status.className = "lead hint warn";
    }
  }
  async function finish() {
    video.pause(); track.pause(); recording = false; recOff(rec); stopBtn.disabled = true; status.className = "lead"; status.textContent = "Gemmer optagelsen";
    const caps = [cap, cap2].filter(Boolean);
    const data = await Promise.all(caps.map((c) => c.stop()));
    const adjust = mic.adjust;
    if (!project) project = await api("/projects", { method: "POST", json: { song_id: sid, original: quiet ? "daempet" : "med" } });
    let kept = 0;
    for (let i = 0; i < caps.length; i++) {
      const c = caps[i];
      if (peakOf(data[i]) < 0.01) { toast(i === 0 ? "Optagelsen er næsten helt stille. Tjek mikrofonen" : "Mikrofon 2 gav ingen lyd", true); if (i === 0) continue; else continue; }
      const fd = new FormData();
      fd.append("file", wavBlob(data[i], c.sampleRate), "take.wav");
      fd.append("track", String(i + 1)); fd.append("label", i === 0 ? "Stemme" : "Stemme 2");
      fd.append("pre_roll_ms", String(Math.round(c.pre))); fd.append("latency_ms", String(Math.max(0, Math.round(c.autoLatencyMs() + adjust))));
      fd.append("mic", (c.label || "").slice(0, 80));
      await api(`/projects/${project.id}/takes`, { method: "POST", body: fd }); kept++;
    }
    cap = cap2 = null;
    if (!kept) { status.textContent = "Der blev ikke optaget noget. Prøv igen."; status.className = "lead hint warn"; startBtn.hidden = false; startBtn.disabled = false; stopBtn.hidden = true; stopBtn.disabled = false; return; }
    stopAuto(); await draftClear();
    location.hash = "#/project/" + project.id;
  }
  startBtn.addEventListener("click", begin);
  const draftBox = h("div", { class: "stack" }); draftBanner(draftBox);
  setPage(back("#/songs/record", "Vælg en anden sang"), h("p", { class: "eyebrow" }, song.artist || "Optag en sang"), h("h1", { text: song.title }),
    draftBox, micNote(), h("div", { class: "stage" }, video, cover, overlay), meter, rec, status, h("div", { class: "row" }, startBtn, stopBtn, micTestButton(status, meterBar)), origBox, hints);
  if (!song.has_video) video.style.display = "none";
});

/* ---------- beat til en stemme ---------- */
route(/^\/beat$/, async () => {
  await loadConfig();
  let bpm = 95, cap = null, recording = false, stopAuto = () => {};
  const track = new Audio(); track.preload = "auto";
  const meterBar = h("i"); const meter = h("div", { class: "meter", "aria-hidden": "true" }, meterBar);
  const status = h("p", { class: "lead" }, "Sæt høretelefonerne på. Du hører fire klik, og så synger du i takt med klikket.");
  const rec = recIndicator();
  const startBtn = h("button", { class: "primary big" }, "Start optagelse");
  const stopBtn = h("button", { class: "big", hidden: true }, "Stop");
  const tempos = [[80, "Rolig", "80 slag i minuttet"], [95, "Mellem", "95 slag i minuttet"], [110, "Frisk", "110 slag i minuttet"], [125, "Hurtig", "125 slag i minuttet"]];
  const tbox = h("div", { class: "fx" });
  function drawT() { tbox.replaceChildren(...tempos.map(([v, t, s]) => h("button", { class: v === bpm ? "on" : "", disabled: recording, onclick: () => { bpm = v; drawT(); } }, h("b", { text: t }), h("span", { text: s })))); }
  drawT();
  onLeave(() => { try { track.pause(); } catch (e) {} if (cap) cap.abort(); });
  async function begin() {
    startBtn.disabled = true; recording = true; drawT();
    try {
      status.textContent = "Åbner mikrofonen. Svar ja, hvis browseren spørger.";
      if (!navigator.mediaDevices || !window.AudioWorklet) throw new Error("Browseren kan ikke optage her. Brug Chrome og adressen med https.");
      await micCheck(status, meterBar);
      status.textContent = "Åbner mikrofonen. Svar ja, hvis browseren spørger.";
      cap = new Capture(mic.id); await cap.open();
      cap.onlevel = (l) => { meterBar.style.width = Math.min(100, l * 130) + "%"; meterBar.className = l > 0.95 ? "hot" : ""; };
      track.src = `/api/beat/click.wav?bpm=${bpm}`;
      await new Promise((res, rej) => { track.oncanplaythrough = res; track.onerror = () => rej(new Error("Klikket kunne ikke hentes")); track.load(); });
      track.currentTime = 0;
      const m1 = await cap.mark();
      await track.play();
      cap.pre = (m1 / cap.sampleRate) * 1000;
      stopAuto = autosaveStart(cap, { kind: "beat", bpm, title: "Beat til din stemme", profile: S.profile.id, pre: cap.pre, lat: Math.max(0, Math.round(cap.autoLatencyMs() + mic.adjust)), mic: (cap.label || "").slice(0, 80) });
      startBtn.hidden = true; stopBtn.hidden = false; recOn(rec); status.textContent = "Fire klik, og så synger du. Tryk på Stop, når du er færdig.";
      await new Promise((res) => { track.onended = res; stopBtn.onclick = res; });
      await finish();
    } catch (e) {
      if (cap) cap.abort(); cap = null; track.pause(); recording = false; recOff(rec); drawT(); stopAuto();
      startBtn.disabled = false; startBtn.hidden = false; stopBtn.hidden = true;
      status.textContent = friendly(e);
      status.className = "lead hint warn";
    }
  }
  async function finish() {
    track.pause(); recOff(rec); stopBtn.disabled = true; status.className = "lead"; status.textContent = "Gemmer stemmen";
    const c = cap; const data = await c.stop(); cap = null;
    if (peakOf(data) < 0.01) { toast("Optagelsen er næsten helt stille. Tjek mikrofonen", true); location.reload(); return; }
    const pr = await api("/beats", { method: "POST", json: { bpm } });
    const fd = new FormData();
    fd.append("file", wavBlob(data, c.sampleRate), "take.wav"); fd.append("track", "1"); fd.append("label", "Stemme");
    fd.append("pre_roll_ms", String(Math.round(c.pre))); fd.append("latency_ms", String(Math.max(0, Math.round(c.autoLatencyMs() + mic.adjust))));
    fd.append("mic", (c.label || "").slice(0, 80));
    await api(`/projects/${pr.id}/takes`, { method: "POST", body: fd });
    stopAuto(); await draftClear();
    status.textContent = "Lytter til stemmen og finder en toneart";
    const job = await api(`/projects/${pr.id}/beat/analyze`, { method: "POST" });
    try { await pollJob(job.id, (x) => { status.textContent = x.message || "Arbejder"; }); } catch (e) { status.textContent = e.message; status.className = "lead hint warn"; stopBtn.hidden = true; startBtn.hidden = false; startBtn.disabled = false; recording = false; drawT(); return; }
    location.hash = "#/beat/" + pr.id;
  }
  startBtn.addEventListener("click", begin);
  setPage(back("#/home", "Tilbage"), h("p", { class: "eyebrow" }, "Beat til din stemme"), h("h1", { text: "Syng først, vælg beat bagefter" }),
    h("p", { class: "muted", text: "Vælg et tempo. Du synger til klikket, og bagefter laver studiet forslag til beats i samme toneart og tempo som din stemme." }),
    (() => { const b = h("div", { class: "stack" }); draftBanner(b); return b; })(),
    micNote(), h("h3", { text: "Tempo" }), tbox, meter, rec, status, h("div", { class: "row" }, startBtn, stopBtn, micTestButton(status, meterBar)),
    h("div", { class: "hint", style: "margin-top:14px" }, "Brug høretelefoner. Ellers hører mikrofonen klikket fra højttaleren."));
});

route(/^\/beat\/([\w-]+)$/, async (pid) => {
  await loadConfig();
  const pr = await api("/projects/" + pid);
  const b = pr.beat;
  if (!b || !b.options.length) { setPage(back("#/beat", "Optag igen"), h("h1", { text: "Der er ikke lavet beat-forslag endnu" })); return; }
  let cur = b.chosen || null, busy = false;
  const player = h("audio", { controls: true, style: "width:100%;margin:12px 0" });
  const pickBtn = h("button", { class: "primary big", disabled: true }, "Brug det her beat");
  const note = h("p", { class: "muted", text: "Tryk på et beat for at høre det sammen med din stemme." });
  const box = h("div", { class: "fx" });
  const sel = new Set(b.inst || S.cfg.default_instruments);
  const instQ = () => "?inst=" + encodeURIComponent([...sel].sort().join(","));
  const instRow = h("div", { class: "fx", role: "group", "aria-label": "Instrumenter", style: "grid-template-columns:repeat(auto-fill,minmax(150px,1fr))" });
  function preview() { if (!cur) return; note.textContent = "Laver forslaget med de valgte instrumenter. Første gang tager det et øjeblik."; player.src = `/api/projects/${pid}/beat/${cur}/preview.wav${instQ()}`; player.play().catch(() => {}); }
  function drawInst() {
    instRow.replaceChildren(...S.cfg.instruments.map((x) => h("button", { class: sel.has(x.id) ? "on" : "", "aria-pressed": String(sel.has(x.id)), disabled: busy, style: "min-height:64px", onclick: () => {
      if (sel.has(x.id)) { if (sel.size === 1) { toast("Vælg mindst ét instrument", true); return; } sel.delete(x.id); }
      else {
        sel.add(x.id);
        const bassSet = ["bas", "elbas", "dakkebas"];  // kun én bas ad gangen
        if (bassSet.includes(x.id)) bassSet.filter((y) => y !== x.id).forEach((y) => sel.delete(y));
      }
      drawInst(); preview();
    } }, h("b", { text: x.label }), h("span", { text: sel.has(x.id) ? "Med" : "Fra" }))));
  }
  onLeave(() => player.pause());
  function draw() {
    box.replaceChildren(...b.options.map((o, i) => h("button", { class: o.id === cur ? "on" : "", disabled: busy, onclick: () => { cur = o.id; preview(); pickBtn.disabled = false; note.textContent = o.label + ": " + o.hint + ". Akkorder: " + o.chords + "."; draw(); } },
      h("b", { text: o.label }), h("span", { text: o.chords + (i < 3 ? " · passer bedst" : "") }))));
  }
  draw(); drawInst();
  pickBtn.onclick = async () => {
    busy = true; pickBtn.disabled = true; draw(); drawInst(); note.textContent = "Gemmer beatet";
    try { await api(`/projects/${pid}/beat/${cur}/choose${instQ()}`, { method: "POST" }); location.hash = "#/project/" + pid; }
    catch (e) { busy = false; pickBtn.disabled = false; draw(); drawInst(); toast(e.message, true); }
  };
  setPage(back("#/beat", "Optag en ny stemme"), h("p", { class: "eyebrow" }, `${b.key_label} · ${b.bpm} slag i minuttet`), h("h1", { text: "Vælg et beat til din stemme" }),
    h("p", { class: "muted", text: "Studiet har fundet toneart og tempo ud fra din stemme og valgt akkorder, der passer til det, du sang. Beatsene er lavet af computeren, så de lyder som en demo." }),
    h("h3", { text: "Stil" }), box, h("h3", { style: "margin-top:24px", text: "Instrumenter" }),
    h("p", { class: "muted", text: "Slå instrumenter til og fra, og hør forskellen med det samme. Tryk på en stil først." }), instRow, player, note, h("div", { class: "row" }, pickBtn));
});

/* ---------- syng med (uden optagelse) ---------- */
route(/^\/sing\/([\w-]+)$/, async (sid) => {
  const song = await api("/songs/" + sid);
  api(`/my/recent/${sid}`, { method: "POST" }).catch(() => {});
  const video = h("video", { class: "player", controls: true, playsinline: true, src: `/api/songs/${sid}/media` });
  onLeave(() => video.pause());
  setPage(back("#/songs/sing", "Vælg en anden sang"), h("p", { class: "eyebrow" }, song.artist || "Syng med"), h("h1", { text: song.title }),
    song.has_video ? video : h("div", { class: "stage" }, h("div", { class: "cover" }, song.title), h("div", {}, video)), h("p", { class: "muted" }, "Her bliver du ikke optaget."));
  if (!song.has_video) video.style.cssText = "position:absolute;bottom:0;left:0;right:0;z-index:2;height:54px";
});

/* ---------- mine / familiens sange ---------- */
route(/^\/mine\/(play|tune)$/, async (mode) => {
  let all = false;
  const list = h("div", { class: "list" });
  const toggle = h("button", {}, "Vis familiens sange");
  async function load() {
    const r = await api("/projects" + (all ? "" : "?owner=" + S.profile.id));
    const ps = r.projects.filter((p) => p.status !== "draft");
    list.replaceChildren(...(ps.length ? ps.map((p) => h("button", { class: "item", onclick: () => (location.hash = "#/project/" + p.id) },
      dot(p.owner_color), h("div", { class: "t" }, h("b", { text: p.title }), h("span", { text: [p.owner_name, p.song_title !== p.title ? p.song_title : "", fmtDate(p.updated)].filter(Boolean).join(" · ") })),
      p.status === "ready" ? h("span", { class: "tag" }, p.saved ? "Gemt" : "Klar") : h("span", { class: "tag" }, "Mangler stemme"))) :
      [h("div", { style: "padding:24px 8px" }, h("p", { class: "lead" }, all ? "Ingen har lavet en sang endnu." : "Du har ikke lavet nogen sange endnu."), h("a", { class: "btn primary", href: "#/songs/record" }, "Optag en sang"))]));
    toggle.textContent = all ? "Vis kun mine sange" : "Vis familiens sange";
  }
  toggle.addEventListener("click", () => { all = !all; load(); });
  const giftBox = h("div", { class: "stack" }); giftsFor(giftBox);
  setPage(back("#/home"), h("p", { class: "eyebrow" }, mode === "tune" ? "Auto-Tune" : "Mine sange"),
    h("h1", { text: mode === "tune" ? "Vælg en optagelse" : "Det, vi har lavet" }), giftBox, h("div", { class: "row", style: "margin-bottom:16px" }, toggle, h("a", { class: "btn", href: "#/album" }, "Familiealbum")), list);
  await load();
});

/* ---------- projekt: vælg stemme, lyt, gem ---------- */
route(/^\/project\/([\w-]+)$/, async (pid) => {
  let pr = await api("/projects/" + pid);
  const mine = S.admin || pr.owner === S.profile.id;
  let preset = pr.preset || S.cfg.default_preset;
  let busy = false;
  const stage = h("div", { class: "stack" });
  const fxBox = h("div", {});
  const musicBox = h("div", {});
  let music = pr.music || "original";
  const res = h("div", { class: "stack" });
  const adv = { strength: null, tau: null, wet: null };
  const bar = h("div", { class: "progress", hidden: true }, h("i")); const barTxt = h("p", { class: "muted", hidden: true });
  const kind = S.profile.kind || "studio";
  const player = new Audio(); onLeave(() => player.pause());
  let trying = null;
  async function tryFx(p) {
    if (trying) return;
    trying = p.id; drawFx();
    try {
      const j = await api(`/projects/${pid}/preview`, { method: "POST", json: { preset: p.id } });
      await pollJob(j.id);
      player.src = `/api/projects/${pid}/preview.wav?preset=${p.id}&v=${Date.now()}`; await player.play();
    } catch (e) { toast(friendly(e), true); }
    trying = null; drawFx();
  }
  const tryBtn = (p) => (mine && pr.takes.length ? h("button", { class: "tryit", disabled: busy || !!trying, "aria-label": "Hør lidt af " + p.label, onclick: () => tryFx(p) }, trying === p.id ? "Laver prøven" : "Hør lidt") : null);
  function tiles(list, cur, pick) {
    return h("div", { class: "fx" }, list.map((p) => h("div", { class: "fxwrap" },
      h("button", { class: p.id === cur ? "on" : "", disabled: !mine || busy, onclick: () => pick(p.id) }, h("b", { text: p.label }), h("span", { text: p.hint })), tryBtn(p))));
  }
  function drawFx() {
    const pick = (id) => { preset = id; drawFx(); run(); };
    const nice = h("p", { class: "hint" }, "Alle stemmerne er gode. Hør dem, og vælg den, du bedst kan lide.");
    if (kind === "let") {
      const three = [["none", "Min stemme", "Din egen stemme, helt som du sang."], ["pop", "Popstjerne", "Ren og blank som i radioen."], ["robot", "Robot", "Hård og sjov robotstemme."]];
      fxBox.replaceChildren(nice, h("div", { class: "three" }, three.map(([id, title, text]) => h("div", { class: "card3" + (id === preset && pr.render ? " on" : "") },
        h("h3", { text: title }), h("p", { text }),
        tryBtn({ id, label: title }),
        h("button", { class: "primary big", disabled: !mine || busy, onclick: () => { preset = id; drawFx(); run(); } }, id === preset && pr.render ? "Valgt" : "Vælg den")))));
      musicBox.replaceChildren();
      return;
    }
    const tune = S.cfg.presets.filter((p) => p.group === "tune"), fun = S.cfg.presets.filter((p) => p.group !== "tune");
    fxBox.replaceChildren(nice, h("h3", { text: "Auto-Tune" }), tiles(tune, preset, pick), h("h3", { text: "Flere stemmer" }), tiles(fun, preset, pick));
    musicBox.replaceChildren(h("h2", { text: "Musikken" }), tiles(S.cfg.music, music, (id) => { music = id; drawFx(); run(); }));
  }
  async function run() {
    if (busy) return; busy = true; drawFx(); window.scrollTo({ top: 0, behavior: "smooth" }); res.replaceChildren(); bar.hidden = barTxt.hidden = false;
    try {
      const body = { preset, music };
      if (adv.strength !== null) body.strength = adv.strength; if (adv.tau !== null) body.tau_ms = adv.tau; if (adv.wet !== null) body.reverb_wet = adv.wet;
      const j = await api(`/projects/${pid}/render`, { method: "POST", json: body });
      await pollJob(j.id, (s) => { bar.firstChild.style.width = Math.round((s.progress || 0) * 100) + "%"; barTxt.textContent = s.message || "Laver stemmen. Det tager et øjeblik."; });
      pr = await api("/projects/" + pid);
    } catch (e) { toast(e.message, true); }
    busy = false; bar.hidden = barTxt.hidden = true; drawFx(); drawResult();
  }
  const titleIn = h("input", { type: "text", maxlength: "120", value: pr.title, "aria-label": "Navn på sangen" });
  function drawResult() {
    if (!pr.render) {
      res.replaceChildren(h("p", { class: "lead" }, mine ? (kind === "let" ? "Hør de tre stemmer herunder, og vælg den, du kan lide. Så laver studiet sangen." : "Vælg en stemme herover. Så laver studiet sangen.") : "Der er ikke valgt en stemme endnu."));
      return;
    }
    const v = Date.now();
    const audio = h("audio", { controls: true, src: `/api/projects/${pid}/mix.wav?v=${v}`, preload: "auto" });
    onLeave(() => audio.pause());
    const dl = (ext, label) => h("a", { class: "btn", href: `/api/projects/${pid}/mix.${ext}?download=1` }, label);
    const R = (...n) => res.replaceChildren(...n.filter((x) => x != null && x !== false));
    R(
      h("h2", { text: "Lyt til sangen" }), audio,
      mine ? h("div", { class: "field" }, h("label", { for: "ttl" }, "Navn"), Object.assign(titleIn, { id: "ttl" })) : null,
      h("div", { class: "row" },
        mine ? h("button", { class: "primary", onclick: save }, pr.saved ? "Gem igen" : "Gem sangen") : null,
        dl("mp3", "Hent som mp3"), dl("wav", "Hent som wav"), h("a", { class: "btn", href: `/api/projects/${pid}/export.zip` }, "Hent alt (zip)")),
      mine ? h("div", { class: "row" }, h("a", { class: "btn", href: "#/record/" + pr.song_id }, isLeg() ? "Prøv igen" : "Syng den igen"), h("button", { class: "danger", onclick: del }, isLeg() ? "Fjern sangen" : "Slet sangen")) : null,
      mine && S.admin && kind !== "let" ? adminTuning() : null,
      projectExtras(pr, { mine, reload: async () => { pr = await api("/projects/" + pid); drawResult(); } }),
    );
  }
  function adminTuning() {
    const sl = (label, key, min, max, step, val, fmt) => {
      const out = h("span", { class: "muted", text: fmt(val) });
      const inp = h("input", { type: "range", min, max, step, value: val, "aria-label": label, oninput: () => { out.textContent = fmt(+inp.value); adv[key] = +inp.value; } });
      return h("div", { class: "field" }, h("label", {}, label + " ", out), inp);
    };
    const ov = pr.overrides || {};
    const cur = S.cfg.presets.find((p) => p.id === preset) || {};
    return h("details", {}, h("summary", {}, "Finjustering (admin)"),
      sl("Styrke (hvor hårdt tonen rettes)", "strength", 0, 1, 0.05, ov.strength ?? cur.strength ?? 0.8, (v) => Math.round(v * 100) + " %"),
      sl("Hastighed (0 = hård robotstemme)", "tau", 0, 300, 5, ov.tau_ms ?? cur.tau_ms ?? 40, (v) => v + " ms"),
      sl("Rum (efterklang)", "wet", 0, 0.6, 0.02, ov.reverb_wet ?? cur.reverb_wet ?? 0.15, (v) => Math.round(v * 100) + " %"),
      h("button", { onclick: run }, "Lav stemmen igen"));
  }
  async function save() {
    const fd = new FormData(); fd.append("title", titleIn.value);
    try { pr = await api(`/projects/${pid}/save`, { method: "POST", body: fd }); toast("Sangen er gemt"); drawResult(); const rw = rewardOnce("firstsong", "Din første sang. Den er gemt.", "Første sang gemt."); if (rw) $app.prepend(rw); } catch (e) { toast(e.message, true); }
  }
  async function del() {
    if (isLeg() ? !(await confirmBox("Vil du fjerne sangen? Så er den væk.", "Fjern", true, "Behold")) : !(await confirmBox("Vil du slette sangen for altid? Det kan ikke fortrydes."))) return;
    try { await api("/projects/" + pid, { method: "DELETE" }); toast("Sangen er slettet"); location.hash = "#/mine/play"; } catch (e) { toast(e.message, true); }
  }
  setPage(back("#/mine/play", "Mine sange"), h("p", { class: "eyebrow" }, pr.owner_name + " · " + pr.song_title + (pr.forked_from ? " · fortsat fra " + pr.forked_from.owner_name : "")), h("h1", { text: pr.title }),
    bar, barTxt, res, mine ? h("h2", { text: kind === "let" ? "Hør din stemme på tre måder" : "Vælg en stemme" }) : null, mine ? fxBox : null, mine ? musicBox : null);
  drawFx(); drawResult();
  if (mine && !pr.render && pr.takes.length && kind !== "let") run();
});

/* ---------- admin ---------- */
route(/^\/admin(?:\/(\w+))?$/, async (tab) => {
  await loadConfig();
  if (!S.admin) return adminLogin();
  tab = tab || "overblik";
  const tabs = [["overblik", "Overblik"], ["sange", "Sange"], ["profiler", "Profiler"], ["mikrofon", "Mikrofon"], ["lydtest", "Lydtest"], ["backlog", "Backlog"], ["data", "Data"], ["log", "Log"], ["om", "Version"], ["konto", "Konto"]];
  const body = h("div");
  setPage(back("#/home", "Til forsiden"), h("p", { class: "eyebrow" }, "Admin"), h("h1", { text: "Styring" }),
    h("div", { class: "tabs", role: "tablist" }, tabs.map(([k, t]) => h("button", { role: "tab", class: k === tab ? "on" : "", onclick: () => (location.hash = "#/admin/" + k) }, t))), body);
  const fn = { overblik: adminOverview, sange: adminSongs, profiler: adminProfiles, mikrofon: adminMic, lydtest: adminLydtest, backlog: adminBacklog, data: adminData, log: adminLog, om: adminAbout, konto: adminAccount }[tab] || adminOverview;
  await fn(body);
});

function adminLogin() {
  const u = h("input", { type: "text", autocomplete: "username", id: "u", value: LS.get("adminUser", "") }), p = h("input", { type: "password", autocomplete: "current-password", id: "p" });
  const msg = h("p", { class: "warn hint", hidden: true });
  async function go(e) {
    e.preventDefault(); msg.hidden = true;
    try { await api("/admin/login", { method: "POST", json: { username: u.value, password: p.value } }); LS.set("adminUser", u.value); S.cfg = null; await loadConfig(); router(); }
    catch (er) { msg.textContent = er.message; msg.hidden = false; }
  }
  setPage(back("#/home", "Til forsiden"), h("p", { class: "eyebrow" }, "Admin"), h("h1", { text: "Log ind" }),
    h("form", { style: "max-width:380px", onsubmit: go }, h("div", { class: "field" }, h("label", { for: "u" }, "Brugernavn"), u), h("div", { class: "field" }, h("label", { for: "p" }, "Adgangskode"), p), msg, h("button", { class: "primary", type: "submit" }, "Log ind")));
}

async function adminOverview(body) {
  const gb = (b) => (b / 1e9).toFixed(1) + " GB";
  const box = h("div");
  body.replaceChildren(box);
  async function draw() {
    const d = await api("/admin/health");
    const pct = Math.round((d.disk.used / d.disk.total) * 100);
    const st = (txt, cls) => h("span", { class: "tag" + (cls ? " " + cls : ""), text: txt });
    const diskTag = pct >= 95 ? st("Kritisk", "bad") : pct >= 85 ? st("Næsten fuld", "bad") : st("I orden");
    const bk = d.backup, old = bk && bk.age_hours > 36;
    const bkTag = !bk ? st("Ingen backup", "bad") : old ? st("For gammel", "bad") : st("I orden");
    const cl = d.cleanup;
    const rows = [
      ["Version", h("span", { text: d.version })], ["Kørt i", h("span", { text: Math.round(d.uptime_s / 3600) + " timer" })],
      ["Ledig plads", h("span", {}, `${gb(d.disk.free)} af ${gb(d.disk.total)} (${pct} % brugt) `, diskTag)],
      ["Sange", h("span", { text: String(d.counts.songs) })], ["Profiler", h("span", { text: String(d.counts.profiles) })], ["Optagelser", h("span", { text: String(d.counts.projects) })],
      ["ffmpeg", h("span", { text: d.ffmpeg || "mangler" })],
      ["Seneste backup", h("span", {}, bk ? `${fmtDate(bk.at)} (${bk.age_hours} timer siden, ${fmtSize(bk.size)}) ` : "Ingen endnu ", bkTag, d.backup_pending ? st("Bestilt") : null)],
      ["Filer i importmappen", h("span", { text: String(d.import_dir_files) })],
      ["Optagelser (seneste " + d.kpi.days + " dage)", h("span", { text: `${d.kpi.takes} optagelser i alt, ${d.kpi.saved} gemte sange. ${d.kpi.renders} stemmer lavet, ${d.kpi.failed_renders} fejlede` + (d.kpi.avg_render_s != null ? `, i snit ${d.kpi.avg_render_s} sek.` : "") })],
      ["Gamle kladder", h("span", { text: d.drafts.days ? `Slettes efter ${d.drafts.days} dage uden brug (${d.drafts.old} ligger over grænsen nu)` : "Slået fra (DRAFT_CLEANUP_DAYS)" })],
      ["Kontrol af backup", h("span", { text: d.backup_check ? `${fmtDate(d.backup_check.at)}: ` + (d.backup_check.ok ? `${d.backup_check.name} kan læses og har alle mapper` : d.backup_check.problem) : "Ikke kontrolleret endnu" })],
      ["Oprydning af MeTube-mappen", h("span", { text: cl.hours ? `Sletter importerede filer efter ${cl.hours} timer` + (cl.at ? `. Sidst: ${fmtDate(cl.at)}, ${cl.deleted} slettet` + (cl.errors ? `, ${cl.errors} fejlede (${cl.last_error})` : "") : "") : "Slået fra" })],
    ];
    const warn = [];
    if (pct >= 85) warn.push(`Disken er ${pct} % fuld. Slet gamle optagelser eller gør plads.`);
    if (!bk) warn.push("Der er ikke taget en backup endnu. Tryk Tag backup nu.");
    else if (old) warn.push("Seneste backup er mere end 36 timer gammel. Tjek backup-tjenesten.");
    if (d.metube_url) warn.push("MeTube har ikke login. Hold den på hjemmenetværket, og læg den aldrig bag Cloudflare Tunnel eller en åben port.");
    if (d.backup_check && !d.backup_check.ok) warn.push("Kontrollen af seneste backup fandt en fejl: " + d.backup_check.problem);
    if (cl.errors) warn.push("Oprydningen kunne ikke slette alle filer. Tjek, at mappen metube kan skrives til (se README).");
    box.replaceChildren(
      h("div", { class: "kv" }, rows.flatMap(([k, v]) => [h("b", { text: k }), v])),
      ...warn.map((w) => h("p", { class: "hint warn", style: "margin-top:16px", text: w })),
      h("div", { class: "row", style: "margin-top:20px" },
        h("button", { class: "primary", onclick: async () => { try { await api("/admin/backup/now", { method: "POST" }); toast("Backup er bestilt. Den tager et øjeblik."); draw(); } catch (e) { toast(e.message, true); } } }, "Tag backup nu"),
        h("button", { onclick: async (ev) => { ev.target.disabled = true; toast("Kontrollerer seneste backup. Det kan tage lidt."); try { const r = await api("/admin/backup/check", { method: "POST" }); toast(r.ok ? "Backuppen kan læses og er komplet" : r.problem, !r.ok); } catch (e) { toast(friendly(e), true); } draw(); } }, "Kontrollér seneste backup"),
        cl.hours ? h("button", { onclick: async () => { if (!(await confirmBox("Slet MeTube-filer, der allerede er hentet ind og er gamle nok?"))) return; try { const r = await api("/admin/import/cleanup", { method: "POST" }); toast(`${r.deleted} filer slettet`); draw(); } catch (e) { toast(e.message, true); } } }, "Ryd MeTube-mappen nu") : null),
      d.errors.length ? h("div", {}, h("h3", { style: "margin-top:28px", text: "Seneste fejl" }), h("div", { class: "kv" }, d.errors.flatMap((e) => [h("span", { text: fmtDate(e.t) }), h("span", { text: e.action })]))) : null,
      h("p", { class: "muted", style: "margin-top:20px", text: "Siden opdaterer sig selv hvert 30. sekund." }));
  }
  await draw();
  const iv = setInterval(() => { if (location.hash.startsWith("#/admin") && !/^#\/admin\/(sange|profiler|mikrofon|lydtest|backlog|data|log|om|konto)/.test(location.hash)) draw().catch(() => {}); }, 30000);
  onLeave(() => clearInterval(iv));
}

async function adminAbout(body) {
  const r = await api("/admin/changelog");
  const els = [h("p", {}, "Version ", h("b", { text: r.version }))];
  let ul = null;
  for (const line of r.text.split("\n")) {
    if (line.startsWith("## ")) { ul = null; els.push(h("h3", { style: "margin-top:26px", text: line.slice(3) })); }
    else if (line.startsWith("- ")) { if (!ul) { ul = h("ul"); els.push(ul); } ul.append(h("li", { text: line.slice(2) })); }
  }
  body.replaceChildren(h("div", { style: "max-width:46em" }, ...els));
}

async function adminSongs(body) {
  const q = h("input", { type: "search", placeholder: "Søg i alle sange" });
  const list = h("div", { class: "stack" });
  const prog = h("p", { class: "muted" });
  const fileIn = h("input", { type: "file", multiple: true, accept: ".mp4,.m4v,.mkv,.webm,.mov,.mp3,.m4a,.wav,.flac,.ogg,.aac", hidden: true });
  fileIn.addEventListener("change", async () => {
    const fs = [...fileIn.files]; let ok = 0;
    for (let i = 0; i < fs.length; i++) {
      prog.textContent = `Henter ${i + 1} af ${fs.length}: ${fs[i].name}`;
      const fd = new FormData(); fd.append("file", fs[i]);
      try { await api("/admin/songs", { method: "POST", body: fd }); ok++; } catch (e) { toast(fs[i].name + ": " + e.message, true); }
    }
    prog.textContent = `${ok} af ${fs.length} sange er lagt ind.`; fileIn.value = ""; load();
  });
  const scan = h("button", {}, "Hent fra importmappen");
  scan.addEventListener("click", async () => {
    scan.disabled = true; prog.textContent = "Kigger i importmappen";
    try {
      const j = await api("/admin/import/scan", { method: "POST" });
      const r = await pollJob(j.id, (s) => (prog.textContent = s.message || "Henter"));
      prog.textContent = `Fundet ${r.found} filer, ${r.added} nye, ${r.skipped} var hentet før` + (r.errors.length ? `, ${r.errors.length} fejlede: ${r.errors.map((e) => e.file).join(", ")}` : "");
    } catch (e) { toast(e.message, true); }
    scan.disabled = false; load();
  });
  const csvIn = h("input", { type: "file", accept: ".csv,text/csv", hidden: true });
  const csvBox = h("div", { class: "stack" });
  csvIn.addEventListener("change", async () => {
    const f = csvIn.files[0]; if (!f) return; csvIn.value = "";
    const send = async (apply) => { const fd = new FormData(); fd.append("file", f); return api("/admin/songs/csv?apply=" + apply, { method: "POST", body: fd }); };
    try {
      const r = await send(0);
      const lines = r.changes.slice(0, 60).map((c) => h("details", {}, h("summary", { text: `${c.title}: ${c.fields.map((x) => x.field).join(", ")}` }),
        h("ul", {}, c.fields.map((x) => h("li", { text: `${x.field}: ${x.old || "(tom)"} → ${x.new || "(tom)"}` })))));
      csvBox.replaceChildren(
        h("div", { class: "hint" }, `${r.total} rækker læst${r.matched_by === "titel" ? " (matchet på titel, fordi kolonnen tag mangler)" : ""}. ${r.changed} sange får ændringer, ${r.unchanged} er uændrede` + (r.errors.length ? `, ${r.errors.length} rækker har fejl` : "") + ". Intet er gemt endnu."),
        ...(r.new_folders.length ? [h("p", { class: "muted", text: "Nye mapper bliver lavet: " + r.new_folders.join(", ") })] : []),
        ...(r.ignored_columns.length ? [h("p", { class: "muted", text: "Kolonner, der ikke bruges: " + r.ignored_columns.join(", ") })] : []),
        ...(r.errors.length ? [h("div", { class: "hint warn" }, h("b", { text: "Fejl" }), h("ul", {}, r.errors.slice(0, 30).map((e) => h("li", { text: `Linje ${e.line}: ${e.msg}` }))))] : []),
        ...lines, ...(r.changes.length > 60 ? [h("p", { class: "muted", text: `og ${r.changes.length - 60} sange mere` })] : []),
        h("div", { class: "row" },
          h("button", { class: "primary", disabled: !r.changed, onclick: async () => { try { const d = await send(1); csvBox.replaceChildren(h("div", { class: "hint" }, `${d.updated} sange er opdateret.`)); load(); } catch (e) { toast(e.message, true); } } }, "Gem ændringerne"),
          h("button", { onclick: () => csvBox.replaceChildren() }, "Fortryd")));
    } catch (e) { csvBox.replaceChildren(h("div", { class: "hint warn", text: e.message })); }
  });
  async function load() {
    const r = await api("/admin/songs?q=" + encodeURIComponent(q.value));
    list.replaceChildren(h("p", { class: "muted", text: r.songs.length + " sange" }), ...r.songs.map(songEditor));
  }
  function songEditor(s) {
    const t = h("input", { type: "text", value: s.title, "aria-label": "Titel" }), a = h("input", { type: "text", value: s.artist, "aria-label": "Kunstner" });
    const tonic = h("select", { "aria-label": "Grundtone" }, S.cfg.note_names.map((n, i) => h("option", { value: i, selected: s.key.tonic === i }, n)));
    const genre = h("select", { "aria-label": "Genre" }, [h("option", { value: "" }, "Uden genre"), ...S.cfg.genres.map((g) => h("option", { value: g, selected: s.genre === g }, g))]);
    const typ = h("select", { "aria-label": "Type" }, [h("option", { value: "" }, "Uden type"), ...S.cfg.types.map((g) => h("option", { value: g, selected: s.type === g }, g))]);
    const mode = h("select", { "aria-label": "Dur eller mol" }, [["major", "dur"], ["minor", "mol"], ["chromatic", "alle toner"]].map(([v, l]) => h("option", { value: v, selected: s.key.mode === v }, l)));
    const act = async (fn, okMsg) => { try { await fn(); toast(okMsg); load(); } catch (e) { toast(e.message, true); } };
    return h("details", {}, h("summary", {}, `${s.artist ? s.artist + " – " : ""}${s.title}  (${s.type ? s.type + ", " : ""}${s.genre ? s.genre + ", " : ""}${fmtTime(s.duration)}, ${s.key.label}${s.demo ? ", øvesang" : ""})`),
      h("div", { class: "stack", style: "padding-top:14px" },
        h("div", { class: "field" }, h("label", {}, "Titel"), t), h("div", { class: "field" }, h("label", {}, "Kunstner"), a), h("div", { class: "field" }, h("label", {}, "Genre (pop, rock, metal, klassisk med mere)"), genre), h("div", { class: "field" }, h("label", {}, "Type (karaoke, original, cover eller lyrics)"), typ),
        h("div", { class: "row" }, h("div", {}, h("label", {}, "Toneart"), tonic), h("div", {}, h("label", {}, "Dur / mol"), mode)),
        h("p", { class: "muted", text: `Fil: ${s.file} · ${fmtSize(s.size)} · bruges af ${s.uses} optagelser` }),
        h("div", { class: "row" },
          h("button", { class: "primary", onclick: () => act(() => api("/admin/songs/" + s.id, { method: "PATCH", json: { title: t.value, artist: a.value, genre: genre.value, type: typ.value, tonic: +tonic.value, mode: mode.value } }), "Gemt. Filen er omdøbt.") }, "Gem"),
          h("button", { onclick: () => act(() => api(`/admin/songs/${s.id}/detect-key`, { method: "POST" }), "Toneart gættet igen") }, "Gæt toneart igen"),
          h("a", { class: "btn", href: `/#/sing/${s.id}` }, "Prøv sangen"),
          h("button", { class: "danger", onclick: async () => { if (await confirmBox(`Slet “${s.title}” fra studiet? Originalfilen andre steder røres ikke.`)) act(() => api("/admin/songs/" + s.id, { method: "DELETE" }), "Sangen er slettet"); } }, "Slet"))));
  }
  let tm; q.addEventListener("input", () => { clearTimeout(tm); tm = setTimeout(load, 200); });
  body.replaceChildren(h("div", { class: "row" }, h("button", { class: "primary", onclick: () => fileIn.click() }, "Læg sange ind"), scan, fileIn), prog,
    h("div", { class: "row", style: "margin-top:10px" }, h("a", { class: "btn", href: "/api/admin/songs.csv", download: "" }, "Hent alle sange som CSV"), h("button", { onclick: () => csvIn.click() }, "Opdatér fra CSV"), csvIn),
    h("p", { class: "muted", text: "CSV åbnes i Excel. Ret titel, kunstner, genre, type, mappe (flere skilles med |), toneart og dur_mol. Kolonnen tag er sangens id og må ikke ændres. Mangler tag, matches sangen på titlen. Du ser alle ændringer, før de gemmes." }), csvBox,
    h("div", { class: "hint", style: "margin:14px 0" }, "Videofiler (mp4) med tekst kan lægges direkte ind. Lyden bruges som musik, og videoen vises, når der synges.",
      S.cfg.metube_url ? [" Hent nye sange med ", h("a", { href: S.cfg.metube_url, target: "_blank", rel: "noopener" }, "MeTube"), ". De dukker op her af sig selv om få minutter."] : null),
    h("p", { class: "muted", text: "Musik og videoer er til privat brug i hjemmet. Du har ansvaret for, at det, du lægger ind, må bruges sådan, og de færdige sange må ikke deles offentligt, hvis de bygger på andres musik." }),
    S.cfg.metube_url ? h("p", { class: "hint warn", text: "MeTube har ikke login. Hold den på hjemmenetværket, og læg den aldrig bag Cloudflare Tunnel eller en åben port." }) : null, q, list);
  await load();
}

async function adminMic(body) {
  const sel1 = h("select", { "aria-label": "Mikrofon" }), sel2 = h("select", { "aria-label": "Mikrofon 2" });
  const duet = h("input", { type: "checkbox", id: "duet", checked: LS.get("duet", false) });
  const adjust = h("input", { type: "range", min: -200, max: 500, step: 5, value: mic.adjust, "aria-label": "Justering" });
  const adjOut = h("b", { text: mic.adjust + " ms" });
  const meterBar = h("i"); const msg = h("p", { class: "muted" });
  let test = null;
  onLeave(() => test && test.abort());
  async function fill() {
    try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach((t) => t.stop()); } catch (e) { msg.textContent = "Browseren må ikke bruge mikrofonen endnu. Tryk Tillad."; }
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "audioinput" && d.deviceId !== "default" && d.deviceId !== "communications");
    const opts = (cur) => [h("option", { value: "" }, "Standard i Windows"), ...devs.map((d) => h("option", { value: d.deviceId, selected: d.deviceId === cur }, d.label || "Mikrofon"))];
    sel1.replaceChildren(...opts(mic.id)); sel2.replaceChildren(...opts(mic.id2));
  }
  sel1.addEventListener("change", () => { LS.set("micId", sel1.value); startTest(); });
  sel2.addEventListener("change", () => LS.set("micId2", sel2.value));
  duet.addEventListener("change", () => LS.set("duet", duet.checked));
  adjust.addEventListener("input", () => { adjOut.textContent = adjust.value + " ms"; LS.set("latAdjust", +adjust.value); });
  async function startTest() {
    if (test) { test.abort(); test = null; }
    try { test = await new Capture(mic.id).open(); test.onlevel = (l) => { meterBar.style.width = Math.min(100, l * 130) + "%"; meterBar.className = l > 0.95 ? "hot" : ""; }; msg.textContent = "Siger du noget, skal søjlen bevæge sig. " + (test.label || ""); }
    catch (e) { msg.textContent = "Mikrofonen kunne ikke åbnes: " + e.message; }
  }
  body.replaceChildren(
    h("p", { class: "hint" }, "Indstillingerne gælder kun denne computer og denne browser. Bluetooth-headset virker, men giver dårligere lyd og mere forsinkelse. Kabel er bedst."),
    h("div", { class: "field", style: "margin-top:18px" }, h("label", {}, "Mikrofon"), sel1), h("div", { class: "meter" }, meterBar), msg,
    h("div", { class: "field" }, h("label", { for: "duet" }, h("input", { type: "checkbox", id: "x", hidden: true }), "To mikrofoner (duet, to spor)"), duet),
    h("div", { class: "field" }, h("label", {}, "Mikrofon 2"), sel2),
    h("div", { class: "field" }, h("label", {}, "Synk-justering: ", adjOut), adjust,
      h("p", { class: "muted" }, "Hvis stemmen kommer for sent i forhold til musikken, så skru op. Kommer den for tidligt, så skru ned. Optag en kort prøve, lyt og ret.")));
  await fill(); await startTest();
}

async function adminLog(body) {
  const r = await api("/admin/log");
  body.replaceChildren(h("table", {}, h("thead", {}, h("tr", {}, ["Tid", "Hvem", "Hvad", "Emne", "IP"].map((t) => h("th", { text: t })))),
    h("tbody", {}, r.log.map((l) => h("tr", {}, h("td", { text: fmtDate(l.t) }), h("td", { text: l.who }), h("td", { text: l.what }), h("td", { text: l.target || "" }), h("td", { text: l.ip || "" }))))));
}

async function adminAccount(body) {
  const o = h("input", { type: "password", autocomplete: "current-password", id: "o" }), n = h("input", { type: "password", autocomplete: "new-password", id: "n" });
  body.replaceChildren(h("div", { style: "max-width:380px" }, h("div", { class: "field" }, h("label", { for: "o" }, "Nuværende adgangskode"), o), h("div", { class: "field" }, h("label", { for: "n" }, "Ny adgangskode (mindst 8 tegn)"), n),
    h("div", { class: "row" }, h("button", { class: "primary", onclick: async () => { try { await api("/admin/password", { method: "POST", json: { old: o.value, new: n.value } }); toast("Adgangskoden er ændret"); o.value = n.value = ""; } catch (e) { toast(e.message, true); } } }, "Skift adgangskode"),
      h("button", { onclick: adminLogout }, "Log ud"))));
}

/* ---------- ruter for syng med / optag med id (efter alle andre) ---------- */
route(/^\/hjem$/, async () => (location.hash = "#/home"));
