/* Tillæg til app.js (v0.9): PIN, ikoner, favoritter, autosave, mikrofontest, album, sanggave, versioner, Om og nye admin-faner. */

/* ---------- ikoner (stregtegninger, ingen emoji) ---------- */
const ICONS = {
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z M6 11a6 6 0 0 0 12 0 M12 17v4 M9 21h6",
  beat: "M5 18V9 M9 18V5 M13 18v-7 M17 18V8 M21 18v-4",
  note: "M9 18V5l11-2v13 M9 18a3 3 0 1 1-3-3 3 3 0 0 1 3 3z M20 16a3 3 0 1 1-3-3 3 3 0 0 1 3 3z",
  heart: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  gift: "M4 10h16v10H4z M3 7h18v3H3z M12 7v13 M12 7c-2-4-6-3-5 0 M12 7c2-4 6-3 5 0",
};
function iconSvg(name) {
  const s = h("span", { class: "icon", "aria-hidden": "true" });
  s.innerHTML = `<svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter"><path d="${ICONS[name] || ""}"/></svg>`;
  return s;
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------- profilvalg med PIN ---------- */
function profileButton(p) {
  const tags = [];
  if (p.kind === "karaoke") tags.push("Karaoke");
  if (p.locked) tags.push("PIN");
  return h("button", { class: "profile", onclick: () => pickProfile(p) }, dot(p.color), p.name, tags.length ? h("span", { class: "tag", style: "margin-left:auto" }, tags.join(" · ")) : null);
}
async function pickProfile(p) {
  let pin = "";
  if (p.locked && !S.admin) { pin = await pinPad(p); if (pin === null) return; }
  try { await api(`/profiles/${p.id}/select`, { method: "POST", json: { pin } }); }
  catch (e) { toast(friendly(e), true); if (e.status === 403) return pickProfile(p); return; }
  S.profile = p; LS.set("profile", p.id); renderTop();
  location.hash = p.kind === "karaoke" ? "#/songs/sing" : "#/home";
}
function pinPad(p) {
  return new Promise((res) => {
    let v = "";
    const shown = h("div", { class: "pindots", "aria-live": "polite" });
    const draw = () => { shown.textContent = v ? "●".repeat(v.length) : "Skriv din PIN"; };
    const done = (val) => { d.close(); res(val); };
    const key = (t, fn, cls) => h("button", { type: "button", class: "pinkey " + (cls || ""), onclick: fn }, t);
    const keys = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => key(String(n), () => { if (v.length < 6) { v += n; draw(); } }));
    keys.push(key("Ret", () => { v = v.slice(0, -1); draw(); }), key("0", () => { if (v.length < 6) { v += "0"; draw(); } }), key("OK", () => v.length >= 4 && done(v), "primary"));
    const d = h("dialog", { class: "pin" }, h("h2", { text: p.name }), shown, h("div", { class: "pinpad" }, keys), h("div", { class: "row end" }, h("button", { onclick: () => done(null) }, "Annullér")));
    d.addEventListener("close", () => { d.remove(); res(null); });
    document.body.append(d); draw(); d.showModal();
  });
}

/* ---------- forside: favoritter, seneste, gaver ---------- */
function songMini(s, kind) {
  return h("div", { class: "item" },
    h("img", { class: "cov", src: `/api/songs/${s.id}/cover.svg`, alt: "", width: 48, height: 48, loading: "lazy" }),
    h("div", { class: "t" }, h("b", { text: s.title }), h("span", { text: s.artist || "" })),
    kind === "karaoke" ? h("a", { class: "btn", href: "#/sing/" + s.id }, "Syng med") : h("a", { class: "btn primary", href: "#/record/" + s.id }, "Optag"),
    kind === "studio" ? h("a", { class: "btn", href: "#/sing/" + s.id }, "Syng med") : null);
}
async function homeExtras(box) {
  const kind = S.profile.kind || "studio";
  const drafts = h("div", { class: "stack" }); draftBanner(drafts); box.append(drafts);
  try {
    const [my, ps, all] = await Promise.all([api("/my/songs"), api("/projects"), api("/songs")]);
    const byId = Object.fromEntries(all.songs.map((s) => [s.id, s]));
    const gifts = ps.projects.filter((p) => p.gift && p.gift.to === S.profile.id && p.status === "ready");
    if (gifts.length) box.append(h("h2", { text: "Sanggaver til dig" }), h("div", { class: "list" }, (isLeg() ? gifts.slice(0, 1) : gifts).map(giftRow)));
    if (isLeg()) return;
    const mineCount = ps.projects.filter((p) => (p.owner === S.profile.id || p.owner_id === S.profile.id) && p.status !== "draft").length;
    const goal = goalNode(mineCount); if (goal) box.append(goal);
    const sec = (title, ids) => { const rows = ids.map((i) => byId[i]).filter(Boolean).slice(0, 6); if (rows.length) box.append(h("h2", { text: title }), h("div", { class: "list" }, rows.map((s) => songMini(s, kind)))); };
    sec("Dine favoritter", my.favs);
    sec("Senest brugt", my.recent.filter((i) => !my.favs.includes(i)));
  } catch (e) { /* forsiden virker også uden */ }
}
function giftRow(p) {
  return h("a", { class: "item", href: "#/project/" + p.id }, iconSvg("gift"),
    h("div", { class: "t" }, h("b", { text: p.title }), h("span", { text: `Fra ${p.owner_name}` + (p.gift.note ? ": " + p.gift.note : "") })), h("span", { class: "tag" }, "Gave"));
}
async function giftsFor(box) {
  try {
    const ps = (await api("/projects")).projects.filter((p) => p.gift && p.gift.to === S.profile.id && p.status === "ready");
    if (ps.length) box.replaceChildren(h("h2", { text: "Sanggaver til dig" }), h("div", { class: "list" }, ps.map(giftRow)));
  } catch (e) { /* ingen gaver */ }
}

/* ---------- mikrofontest ---------- */
async function micCheck(status, meterBar, force) {
  const key = "micOk:" + (mic.id || "std");
  if (!force && LS.get(key, false)) return;
  const c = new Capture(mic.id);
  try {
    await c.open();
    status.className = "lead"; status.textContent = "Mikrofontest. Sig noget højt, fx dit navn.";
    let peak = 0;
    c.onlevel = (l) => { peak = Math.max(peak, l); meterBar.style.width = Math.min(100, l * 130) + "%"; };
    const t0 = performance.now();
    while (performance.now() - t0 < 7000 && peak < 0.08) await sleep(100);
    if (peak < 0.08) throw new Error("Vi hører ikke noget fra mikrofonen. Tjek, at den sidder i og ikke er slået fra, og prøv igen. Hjælper det ikke, kan en admin vælge en anden mikrofon under Admin, Mikrofon.");
    LS.set(key, true); status.textContent = "Mikrofonen virker.";
  } finally { c.abort(); meterBar.style.width = "0%"; }
}
function micTestButton(status, meterBar) {
  const b = h("button", { type: "button" }, "Test mikrofonen");
  b.addEventListener("click", async () => {
    b.disabled = true;
    try { await micCheck(status, meterBar, true); toast("Mikrofonen virker"); } catch (e) { status.textContent = friendly(e); status.className = "lead hint warn"; }
    b.disabled = false;
  });
  return b;
}

/* ---------- autosave af optagelse (IndexedDB) ---------- */
const Draft = {
  _db: null, inflight: Promise.resolve(),
  open() {
    return new Promise((res, rej) => {
      if (this._db) return res(this._db);
      if (!window.indexedDB) return rej(new Error("Ingen lagring i browseren"));
      const r = indexedDB.open("studio-draft", 1);
      r.onupgradeneeded = () => { r.result.createObjectStore("meta"); r.result.createObjectStore("chunks", { autoIncrement: true }); };
      r.onsuccess = () => res((this._db = r.result)); r.onerror = () => rej(r.error);
    });
  },
  async run(mode, fn) {
    const db = await this.open();
    return new Promise((res, rej) => { const t = db.transaction(["meta", "chunks"], mode); const out = fn(t); t.oncomplete = () => res(out && out.result !== undefined ? out.result : undefined); t.onerror = () => rej(t.error); t.onabort = () => rej(t.error); });
  },
};
function autosaveStart(cap, meta) {
  const first = cap.chunks.slice(); const pending = [];
  const ready = Draft.run("readwrite", (t) => { t.objectStore("chunks").clear(); t.objectStore("meta").put({ ...meta, sr: cap.sampleRate, started: Date.now() }, "m"); first.forEach((c) => t.objectStore("chunks").add(c)); }).catch(() => {});
  cap.onchunk = (c) => pending.push(c);
  const flush = () => {
    const p = pending.splice(0);
    if (!p.length) return;
    Draft.inflight = Draft.inflight.then(() => ready).then(() => Draft.run("readwrite", (t) => p.forEach((c) => t.objectStore("chunks").add(c)))).catch(() => {});
  };
  const iv = setInterval(flush, 2000);
  onLeave(() => clearInterval(iv));
  return () => { clearInterval(iv); cap.onchunk = null; };
}
async function draftClear() {
  await Draft.inflight;
  try { await Draft.run("readwrite", (t) => { t.objectStore("chunks").clear(); t.objectStore("meta").clear(); }); } catch (e) { /* ingenting at rydde */ }
}
async function draftLoad() {
  try {
    const out = {};
    await Draft.run("readonly", (t) => { const m = t.objectStore("meta").get("m"); const c = t.objectStore("chunks").getAll(); m.onsuccess = () => (out.meta = m.result); c.onsuccess = () => (out.chunks = c.result); });
    if (!out.meta || !out.chunks || !out.chunks.length) return null;
    let n = 0; out.chunks.forEach((c) => (n += c.length));
    const pcm = new Float32Array(n); let o = 0; out.chunks.forEach((c) => { pcm.set(c, o); o += c.length; });
    return { meta: out.meta, pcm };
  } catch (e) { return null; }
}
async function draftBanner(box) {
  const d = await draftLoad();
  if (!d || d.meta.profile !== S.profile.id) return;
  if (d.pcm.length < d.meta.sr * 2) { await draftClear(); return; }
  const secs = Math.round(d.pcm.length / d.meta.sr);
  const keep = h("button", { class: "primary" }, "Gem optagelsen"), drop = h("button", {}, "Slet den");
  keep.onclick = async () => {
    keep.disabled = drop.disabled = true;
    try {
      const m = d.meta; let pr;
      pr = m.kind === "beat" ? await api("/beats", { method: "POST", json: { bpm: m.bpm } }) : await api("/projects", { method: "POST", json: { song_id: m.sid, original: m.quiet ? "daempet" : "med" } });
      const fd = new FormData();
      fd.append("file", wavBlob(d.pcm, m.sr), "take.wav"); fd.append("track", "1"); fd.append("label", "Stemme");
      fd.append("pre_roll_ms", String(Math.round(m.pre || 0))); fd.append("latency_ms", String(m.lat || 0)); fd.append("mic", m.mic || "");
      await api(`/projects/${pr.id}/takes`, { method: "POST", body: fd });
      if (m.kind === "beat") { const job = await api(`/projects/${pr.id}/beat/analyze`, { method: "POST" }); await pollJob(job.id); await draftClear(); location.hash = "#/beat/" + pr.id; }
      else { await draftClear(); location.hash = "#/project/" + pr.id; }
    } catch (e) { toast(friendly(e), true); keep.disabled = drop.disabled = false; }
  };
  drop.onclick = async () => { if (await confirmBox("Slet den gemte optagelse for altid?")) { await draftClear(); box.replaceChildren(); } };
  box.replaceChildren(h("div", { class: "hint" }, h("b", { text: "En optagelse blev ikke gemt. " }), `Den varer ${fmtTime(secs)} (${d.meta.title || "sang"}). Vil du gemme den?`, h("div", { class: "row", style: "margin-top:12px" }, keep, drop)));
}

/* ---------- sange: gave, versioner, kopi ---------- */
function projectExtras(pr, ctx) {
  const wrap = h("div", { class: "stack" });
  const kind = S.profile.kind || "studio";
  if (!ctx.mine) {
    wrap.append(h("div", { class: "row" }, h("button", { class: "primary", onclick: async () => {
      try { const f = await api(`/projects/${pr.id}/fork`, { method: "POST" }); toast("Du har fået din egen kopi"); location.hash = "#/project/" + f.id; } catch (e) { toast(friendly(e), true); }
    } }, "Fortsæt på den her sang"), h("span", { class: "muted", text: "Du får en kopi. Originalen ændres ikke." })));
    return wrap;
  }
  if (pr.render) {
    const others = S.cfg.profiles.filter((p) => p.id !== pr.owner);
    const to = h("select", { "aria-label": "Modtager" }, h("option", { value: "" }, "Ingen modtager"), ...others.map((p) => h("option", { value: p.id, selected: pr.gift && pr.gift.to === p.id }, p.name)));
    const note = h("input", { type: "text", maxlength: 200, placeholder: "Hilsen, fx Tillykke med dagen", value: pr.gift ? pr.gift.note : "", "aria-label": "Hilsen" });
    wrap.append(h("details", { open: !!pr.gift }, h("summary", {}, "Send som sanggave"),
      h("div", { class: "row", style: "margin-top:12px" }, h("div", {}, to), h("div", { style: "flex:1;min-width:200px" }, note),
        h("button", { class: "primary", onclick: async () => { try { await api(`/projects/${pr.id}/gift`, { method: "POST", json: { to: to.value, note: note.value } }); toast(to.value ? "Gaven er sendt" : "Gaven er fjernet"); ctx.reload(); } catch (e) { toast(friendly(e), true); } } }, "Send gaven"))));
    if (kind !== "let") {
      const label = h("input", { type: "text", maxlength: 60, placeholder: "Navn på versionen (valgfrit)", "aria-label": "Navn på versionen" });
      const list = h("div", { class: "list" });
      const draw = (vs) => list.replaceChildren(...vs.slice().reverse().map((v) => h("div", { class: "item", style: "flex-wrap:wrap" },
        h("div", { class: "t" }, h("b", { text: v.label }), h("span", { text: `${fmtDate(v.at)} · effekt ${v.preset} · musik ${v.music} · app ${v.app_version}` })),
        h("audio", { controls: true, preload: "none", src: `/api/projects/${pr.id}/versions/${v.n}.mp3`, style: "width:100%;max-width:360px" }),
        h("button", { onclick: async () => { if (!(await confirmBox("Gendan indstillingerne fra den her version? Tryk bagefter på en stemme for at høre dem.", "Ja, gendan", false))) return; try { await api(`/projects/${pr.id}/versions/${v.n}/restore`, { method: "POST" }); toast("Indstillingerne er gendannet"); location.reload(); } catch (e) { toast(friendly(e), true); } } }, "Gendan indstillinger"))));
      api(`/projects/${pr.id}/versions`).then((r) => draw(r.versions)).catch(() => {});
      wrap.append(h("details", {}, h("summary", {}, "Versioner"),
        h("p", { class: "muted", style: "margin-top:12px", text: "Gem den nuværende lyd som en version, så du kan prøve noget nyt og komme tilbage." }),
        h("div", { class: "row" }, h("div", { style: "flex:1;min-width:200px" }, label), h("button", { onclick: async () => { try { const r = await api(`/projects/${pr.id}/versions`, { method: "POST", json: { label: label.value } }); label.value = ""; draw(r.versions); toast("Versionen er gemt"); } catch (e) { toast(friendly(e), true); } } }, "Gem som ny version")), list));
    }
  }
  return wrap;
}

/* ---------- familiealbum ---------- */
route(/^\/album$/, async () => {
  const r = await api("/projects");
  const ps = r.projects.filter((p) => p.saved && p.status === "ready");
  const cards = ps.map((p) => h("div", { class: "albumcard" },
    h("div", { class: "row" }, dot(p.owner_color), h("div", { class: "t", style: "flex:1;min-width:0" }, h("b", { text: p.title }), h("span", { class: "muted", text: ` ${p.owner_name} · ${fmtDate(p.updated)}` })), h("a", { class: "btn", href: "#/project/" + p.id }, "Åbn")),
    h("audio", { controls: true, preload: "none", src: `/api/projects/${p.id}/mix.mp3`, style: "width:100%" })));
  setPage(back("#/home"), h("p", { class: "eyebrow" }, "Familiealbum"), h("h1", { text: "Det, vi har gemt sammen" }),
    ps.length ? h("div", { class: "album" }, cards) : h("div", {}, h("p", { class: "lead", text: "Der er ingen gemte sange endnu. Gem en sang, så dukker den op her." }), h("a", { class: "btn primary", href: "#/mine/play" }, "Til mine sange")));
});

/* ---------- om ---------- */
route(/^\/om$/, async () => {
  const a = await api("/about");
  setPage(back(S.profile ? "#/home" : "#/", "Tilbage"), h("p", { class: "eyebrow" }, "Om"), h("h1", { text: "Om Music Studio" }),
    h("div", { style: "max-width:42em" },
      h("p", { class: "lead", text: "Familiens musikstudie er et lille studie til at synge, lave beats og lege med stemmen. Det kører på familiens egen server derhjemme, så sange og optagelser bliver i huset." }),
      h("h3", { text: "Hvem har lavet det" }),
      h("p", {}, `Udviklet af ${a.developer} (${a.company}), bygget sammen med ${a.built_with}.`),
      h("h3", { text: "Om projektet" }),
      h("p", {}, "Studiet findes til familiens private brug. Det er lavet til at være nemt for børn: store knapper, få valg og ingen konti. Optagelser og sange ligger på serveren hjemme og sendes ikke videre."),
      h("div", { class: "kv" }, h("b", { text: "Version" }), h("span", { text: a.version }), h("b", { text: "Kode" }), h("span", { text: a.licenses.code + "-licens" }), h("b", { text: "Design" }), h("span", { text: a.licenses.design })),
      h("p", { class: "muted", style: "margin-top:20px", text: "Musik og videoer i studiet er til privat brug i hjemmet. Den, der lægger dem ind, har ansvaret for, at det er i orden." })));
});

/* ---------- admin: profiler ---------- */
async function adminProfiles(body) {
  const name = h("input", { type: "text", maxlength: "24", placeholder: "Navn", "aria-label": "Navn" });
  const color = h("select", { "aria-label": "Farve" }, S.cfg.colors.map((c) => h("option", { value: c }, c)));
  const kindSel = (cur) => h("select", { "aria-label": "Profiltype" }, [["studio", "Studie (alt)"], ["let", "Let (få valg)"], ["karaoke", "Kun karaoke"]].map(([v, t]) => h("option", { value: v, selected: cur === v }, t)));
  const styleSel = (cur) => h("select", { "aria-label": "Udseende" }, [["", "Klassisk"], ["leg", "Leg"], ["studio", "Studio"], ["pro", "Pro"]].map(([v, t]) => h("option", { value: v, selected: v === cur }, "Udseende: " + t)));
  const newKind = kindSel("studio");
  const newStyle = styleSel("");
  const DEFAULT_STYLE = { let: "leg", karaoke: "studio", studio: "" };
  const syncStyle = () => { newStyle.value = DEFAULT_STYLE[newKind.value] || ""; };
  newKind.addEventListener("change", syncStyle); syncStyle();
  function renameDialog(p) {
    const inp = h("input", { type: "text", maxlength: "24", value: p.name, "aria-label": "Nyt navn" });
    const d = h("dialog", {}, h("h2", { text: "Omdøb profil" }), inp, h("div", { class: "row end", style: "margin-top:16px" }, h("button", { onclick: () => d.close() }, "Annullér"), h("button", { class: "primary", onclick: () => { const n = inp.value.trim(); d.close(); if (n) patch({ ...p, name: n }, {}); } }, "Gem")));
    d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal(); inp.focus();
  }
  const newPin = h("input", { type: "password", inputmode: "numeric", maxlength: 6, placeholder: "PIN (valgfri)", "aria-label": "PIN, 4 til 6 cifre", autocomplete: "off" });
  const list = h("div", { class: "list" });
  async function reload() { await loadConfig(); draw(); }
  const patch = async (p, extra) => { try { await api("/admin/profiles/" + p.id, { method: "PATCH", json: { name: p.name, color: p.color, ...extra } }); await reload(); } catch (e) { toast(friendly(e), true); } };
  function pinDialog(p) {
    const inp = h("input", { type: "password", inputmode: "numeric", maxlength: 6, "aria-label": "Ny PIN", autocomplete: "off" });
    const d = h("dialog", {}, h("h2", { text: "PIN til " + p.name }), h("p", { class: "muted", text: "4 til 6 cifre. Børn med PIN skal skrive den, første gang de vælger profilen på en enhed." }), inp,
      h("div", { class: "row end", style: "margin-top:16px" }, h("button", { onclick: () => d.close() }, "Annullér"), p.locked ? h("button", { class: "danger", onclick: () => { d.close(); patch(p, { pin: "" }); } }, "Fjern PIN") : null,
        h("button", { class: "primary", onclick: () => { const v = inp.value; d.close(); patch(p, { pin: v }); } }, "Gem PIN")));
    d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal(); inp.focus();
  }
  async function remove(p) {
    try { await api("/admin/profiles/" + p.id, { method: "DELETE" }); toast("Profilen er slettet"); reload(); return; }
    catch (e) {
      if (e.status !== 409) { toast(friendly(e), true); return; }
      if (!(await confirmBox(`${e.message}. Slet profilen ${p.name} og alle dens optagelser og gemte sange for altid? Det kan ikke fortrydes.`, "Ja, slet alt"))) return;
      try { const r = await api("/admin/profiles/" + p.id + "?purge=1", { method: "DELETE" }); toast(`Profilen og ${r.deleted_projects} sange er slettet`); reload(); } catch (e2) { toast(friendly(e2), true); }
    }
  }
  function draw() {
    list.replaceChildren(...S.cfg.profiles.map((p) => h("div", { class: "item", style: "flex-wrap:wrap" }, dot(p.color), h("div", { class: "t" }, h("b", { text: p.name })),
      p.locked ? h("span", { class: "tag" }, "PIN") : null,
      Object.assign(kindSel(p.kind), { onchange: (ev) => patch(p, { kind: ev.target.value }) }),
      Object.assign(styleSel(p.style), { onchange: (ev) => patch(p, { style: ev.target.value }) }),
      h("button", { onclick: () => pinDialog(p) }, p.locked ? "Skift PIN" : "Sæt PIN"),
      h("button", { onclick: () => renameDialog(p) }, "Omdøb"),
      h("button", { class: "danger", onclick: () => remove(p) }, "Slet"))));
    if (!S.cfg.profiles.length) list.append(h("p", { class: "muted", style: "padding:16px 8px" }, "Ingen profiler endnu."));
  }
  body.replaceChildren(h("div", { class: "row" }, h("div", { style: "flex:1;min-width:180px" }, name), h("div", {}, color), h("div", {}, newKind), h("div", {}, newStyle), h("div", {}, newPin),
    h("button", { class: "primary", onclick: async () => { if (!name.value.trim()) return; try { await api("/admin/profiles", { method: "POST", json: { name: name.value, color: color.value, kind: newKind.value, style: newStyle.value, pin: newPin.value || undefined } }); name.value = newPin.value = ""; reload(); } catch (e) { toast(friendly(e), true); } } }, "Opret profil")),
    h("p", { class: "muted" }, "Udseendet (Leg, Studio, Pro eller Klassisk) er en præference, som barnet selv kan skifte. Det ændrer ikke, hvad profilen må. Studie viser alt. Let viser kun Syng, Lav et beat og Mine sange, med få valg. Kun karaoke viser sangvalget og Syng med. En PIN gør, at profilen ikke kan bruges uden koden. Alle profiler kan lytte til alle sange, men kun ejeren og en admin kan ændre eller slette."), list);
  draw();
}

/* ---------- admin: lydtest ---------- */
async function adminLydtest(body) {
  const d = await api("/admin/lydtest");
  const sel = new Set(["trommer", "bas", "akkorder"]);
  let playing = null;
  onLeave(() => { if (playing) playing.pause(); });
  const instBox = h("div", { class: "letters" });
  const drawInst = () => instBox.replaceChildren(...d.instruments.map((i) => h("button", { class: sel.has(i.id) ? "on" : "", onclick: () => { sel.has(i.id) ? sel.delete(i.id) : sel.add(i.id); drawInst(); } }, i.label)));
  drawInst();
  const checks = d.checks.map((t, i) => h("label", { class: "chk" }, Object.assign(h("input", { type: "checkbox", checked: !!d.checked[String(i)] }), { onchange: (ev) => api("/admin/lydtest/" + i, { method: "PUT", json: { ok: ev.target.checked } }).catch((e) => toast(friendly(e), true)) }), t));
  const rows = d.styles.map((s) => {
    const ok = Object.assign(h("input", { type: "checkbox", checked: s.ok, "aria-label": "Lyder rigtigt: " + s.label }), {});
    const note = h("input", { type: "text", maxlength: 200, value: s.note || "", placeholder: "Note", "aria-label": "Note til " + s.label });
    const save = () => api("/admin/lydtest/" + s.id, { method: "PUT", json: { ok: ok.checked, note: note.value } }).catch((e) => toast(friendly(e), true));
    ok.addEventListener("change", save); note.addEventListener("change", save);
    const btn = h("button", {}, "Hør");
    btn.addEventListener("click", async () => {
      if (playing) playing.pause();
      btn.disabled = true; btn.textContent = "Laver";
      try { playing = new Audio(`/api/admin/lydtest/${s.id}.wav?inst=${[...sel].join(",")}`); await playing.play(); } catch (e) { toast("Kunne ikke afspille. Vælg mindst ét instrument.", true); }
      btn.disabled = false; btn.textContent = "Hør";
    });
    return h("div", { class: "item", style: "flex-wrap:wrap" }, h("div", { class: "t" }, h("b", { text: s.label })), btn, h("label", { class: "chk" }, ok, "Lyder rigtigt"), h("div", { style: "flex:1;min-width:180px" }, note));
  });
  body.replaceChildren(h("div", { style: "max-width:52em" },
    h("p", { class: "muted", text: `Lyttetest for version ${d.version}. Afkrydsningerne gælder kun den her version og starter forfra ved næste version. Automatiske målinger (klipning, tavshed, forskudt nulpunkt) kører i testene på GitHub, men de erstatter ikke at lytte.` }),
    h("h3", { text: "Tjekliste" }), h("div", { class: "stack" }, checks),
    h("h3", { style: "margin-top:24px", text: "Demobeat pr. stil" }), h("p", { class: "muted", text: "Vælg instrumenter, og tryk Hør. Beatet er 10 sekunder i C-dur." }), instBox, h("div", { class: "list", style: "margin-top:12px" }, rows)));
}

/* ---------- admin: backlog ---------- */
async function adminBacklog(body) {
  const list = h("div", { class: "list" });
  const title = h("input", { type: "text", maxlength: 120, placeholder: "Ny idé eller ønske", "aria-label": "Titel" });
  const note = h("input", { type: "text", maxlength: 600, placeholder: "Kort note (valgfri)", "aria-label": "Note" });
  async function draw() {
    const r = await api("/admin/backlog");
    list.replaceChildren(...r.items.map((it) => h("div", { class: "item", style: "flex-wrap:wrap" },
      Object.assign(h("input", { type: "checkbox", checked: it.done, "aria-label": "Færdig: " + it.title }), { onchange: async (ev) => { await api("/admin/backlog/" + it.id, { method: "PATCH", json: { title: it.title, note: it.note, done: ev.target.checked } }); draw(); } }),
      h("div", { class: "t" }, h("b", { text: it.title, style: it.done ? "text-decoration:line-through" : "" }), h("span", { text: it.note || "" })),
      h("button", { class: "danger", onclick: async () => { if (await confirmBox(`Slet “${it.title}” fra listen?`)) { await api("/admin/backlog/" + it.id, { method: "DELETE" }); draw(); } } }, "Slet"))));
    if (!r.items.length) list.append(h("p", { class: "muted", style: "padding:16px 8px" }, "Listen er tom."));
  }
  body.replaceChildren(h("div", { style: "max-width:52em" },
    h("p", { class: "muted", text: "Ting, vi ikke bygger lige nu. Skriv nye ønsker her. Hent listen som en fil, og giv den til Claude, når et punkt skal laves." }),
    h("div", { class: "row" }, h("div", { style: "flex:1;min-width:200px" }, title), h("div", { style: "flex:2;min-width:200px" }, note),
      h("button", { class: "primary", onclick: async () => { if (!title.value.trim()) return; try { await api("/admin/backlog", { method: "POST", json: { title: title.value, note: note.value } }); title.value = note.value = ""; draw(); } catch (e) { toast(friendly(e), true); } } }, "Tilføj")),
    h("div", { class: "row", style: "margin:16px 0" }, h("a", { class: "btn", href: "/api/admin/backlog.md", download: "music-studio-backlog.md" }, "Hent som fil (.md)")), list));
  await draw();
}

/* ---------- admin: data og privatliv ---------- */
async function adminData(body) {
  const d = await api("/admin/health");
  const rows = [
    ["Hvor ligger det", "Alt ligger på serveren hjemme i datamappen (DATA_DIR, i beholderen /data): sange i samples, optagelser i recordings, sangenes indstillinger i projects, gemte sange i exports, sikkerhedskopier i backups og profiler og log i state."],
    ["Hvem kan se det", "Alle på hjemmenetværket, der åbner studiet og vælger en profil, kan lytte til alle sange. Kun ejeren og en admin kan ændre eller slette. En profil med PIN kan ikke bruges uden koden. Kun admin kan se logge og indstillinger."],
    ["Hvad forlader huset", "Intet, medmindre du selv slår Jottacloud-backup til (BACKUP_REMOTE). Studiet har ingen statistik, reklamer eller eksterne skrifttyper. Der bruges kun to cookies: admin-login og valg af profil."],
    ["Slet en profil", "Under Admin, Profiler. Vælger du Slet på en profil med sange, kan du slette profilen sammen med alle dens optagelser og gemte sange."],
    ["Gamle kladder", d.drafts.days ? `Kladder, der ikke er gemt og ikke er rørt i ${d.drafts.days} dage, slettes automatisk. Gemte sange røres ikke.` : "Slået fra. Sæt DRAFT_CLEANUP_DAYS i Dockhand for at slette gamle kladder automatisk."],
    ["Sikkerhedskopier", "Der tages en kopi hver nat, og de nyeste gemmes. Slettede optagelser kan derfor findes i en gammel kopi, indtil den kopi bliver rodet ud."],
    ["Musik og rettigheder", "Musik og videoer er til privat brug i hjemmet. Den, der lægger dem ind, har ansvaret for, at det er i orden. Del ikke de færdige sange offentligt, hvis de bygger på andres musik."],
    ["MeTube", d.metube_url ? "MeTube er slået til og har ikke login. Hold den på hjemmenetværket. Læg den aldrig bag Cloudflare Tunnel, Tailscale Funnel eller en åben port uden login foran." : "MeTube er ikke slået til. Hvis du slår den til, har den ikke login: hold den på hjemmenetværket."],
  ];
  body.replaceChildren(h("div", { style: "max-width:52em" }, h("div", { class: "kv" }, rows.flatMap(([k, v]) => [h("b", { text: k }), h("span", { text: v })]))));
}
