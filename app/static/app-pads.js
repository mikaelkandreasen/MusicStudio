/* © SAEM – design: se LICENSE-DESIGN.md. Pad-studiet: pads, optagelse, sekvenser, loops og live-spil.
   Lyden afspilles, behandles og mixes ned i browseren (Web Audio). Serveren gemmer lyde og beats. */
Object.assign(ICONS, { pad: "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z", menu: "M4 7h16M4 12h16M4 17h16", play: "M7 5v14l12-7z", headphones: "M4 14v-2a8 8 0 0116 0v2M4 14h3v6H4zM17 14h3v6h-3z", up: "M6 15l6-6 6 6", copy: "M8 8h12v12H8zM4 4h12v3M4 4v12h3" });

const PADS = { KEYS: "1234qwerasdfzxcv", BANKS: ["A", "B", "C", "D"], MAXREC: 20 };
const Eng = { ac: null, master: null, an: null, bufs: new Map(), peaks: new Map(), voices: new Map(), loading: new Map() };

/* ---------- lydmotor ---------- */
function acx() {
  if (!Eng.ac) {
    const C = window.AudioContext || window.webkitAudioContext;
    Eng.ac = new C({ latencyHint: "interactive" });
    Eng.master = Eng.ac.createGain();
    const comp = Eng.ac.createDynamicsCompressor();
    comp.threshold.value = -10; comp.ratio.value = 5; comp.attack.value = 0.003; comp.release.value = 0.15;
    Eng.master.connect(comp); comp.connect(Eng.ac.destination);
    Eng.an = Eng.ac.createAnalyser(); Eng.an.fftSize = 1024; comp.connect(Eng.an);
  }
  if (Eng.ac.state === "suspended") Eng.ac.resume();
  return Eng.ac;
}
async function soundBuf(id) {
  if (!id) return null;
  if (Eng.bufs.has(id)) return Eng.bufs.get(id);
  if (Eng.loading.has(id)) return Eng.loading.get(id);
  const p = (async () => {
    const r = await fetch(`/api/pads/sound/${id}.wav`, { headers: { "X-Studio": "1", "X-Profile": S.profile ? S.profile.id : "" }, credentials: "same-origin" });
    if (!r.ok) throw new Error("Lyden kunne ikke hentes");
    const b = await acx().decodeAudioData(await r.arrayBuffer());
    Eng.bufs.set(id, b);
    return b;
  })();
  Eng.loading.set(id, p);
  try { return await p; } finally { Eng.loading.delete(id); }
}
function bufPeaks(id, buf) {
  if (!Eng.peaks.has(id)) Eng.peaks.set(id, PadsFx.peaks(buf.getChannelData(0), 48));
  return Eng.peaks.get(id);
}
/* starter én lyd. ctx kan være en OfflineAudioContext. Returnerer {src, g}. */
function startVoice(ctx, dest, cfg, buf, when, soundBpm, projBpm, loop) {
  const src = ctx.createBufferSource(); src.buffer = buf;
  let rate = Math.pow(2, (cfg.pitch || 0) / 12);
  if (cfg.sync && soundBpm) rate *= projBpm / soundBpm;
  src.playbackRate.value = rate;
  src.loop = !!loop;
  const g = ctx.createGain(); g.gain.value = Math.max(0, cfg.vol == null ? 1 : cfg.vol);
  const pan = ctx.createStereoPanner ? ctx.createStereoPanner() : null;
  src.connect(g);
  if (pan) { pan.pan.value = cfg.pan || 0; g.connect(pan); pan.connect(dest); } else g.connect(dest);
  src.start(when);
  return { src, g };
}
function chokeVoice(key, when) {
  const v = Eng.voices.get(key);
  if (!v) return;
  try { v.g.gain.cancelScheduledValues(when); v.g.gain.setValueAtTime(v.g.gain.value, when); v.g.gain.linearRampToValueAtTime(0, when + 0.012); v.src.stop(when + 0.02); } catch (e) { /* allerede stoppet */ }
  Eng.voices.delete(key);
}
function levelNow() {
  if (!Eng.an) return 0;
  const a = new Float32Array(Eng.an.fftSize); Eng.an.getFloatTimeDomainData(a);
  let m = 0; for (let i = 0; i < a.length; i++) { const v = Math.abs(a[i]); if (v > m) m = v; }
  return m;
}

const soundMeta = (P, id) => (P.lib.sounds.find((s) => s.id === id) || {});
const padName = (cfg, lib) => cfg.name || ((lib.builtin.find((b) => b.id === cfg.sound) || lib.sounds.find((s) => s.id === cfg.sound) || {}).name || "");

/* ---------- beat-liste ---------- */
route(/^\/pads$/, async () => {
  const leg = isLeg(), simple = S.profile.kind === "let";
  const list = h("div", { class: "list" });
  const nameInput = h("input", { type: "text", maxlength: "40", value: "Mit beat", "aria-label": "Navn på beatet" });
  async function make() {
    try { const p = await api("/pads/projects", { method: "POST", json: { name: nameInput.value.trim() || "Mit beat" } }); location.hash = "#/pads/" + p.id; }
    catch (e) { toast(friendly(e), true); }
  }
  async function load() {
    const { projects } = await api("/pads/projects");
    list.replaceChildren(...(projects.length ? projects.map((p) => h("div", { class: "item" },
      h("div", { class: "grow" }, h("b", { text: p.name }), h("div", { class: "muted", text: `${p.bpm} bpm · ${p.mine ? "dit beat" : "af " + p.owner_name}` })),
      h("a", { class: "btn primary", href: "#/pads/" + p.id }, p.mine ? "Åbn" : "Lyt"),
      p.mine ? null : h("button", { onclick: async () => { try { const c = await api(`/pads/projects/${p.id}/copy`, { method: "POST" }); location.hash = "#/pads/" + c.id; } catch (e) { toast(friendly(e), true); } } }, "Lav en kopi"))) :
      [h("p", { class: "lead", text: leg ? "Her er ingen beats endnu. Tryk på Nyt beat." : "Der er ingen beats endnu. Tryk på Nyt beat for at starte." })]));
  }
  setPage(h("p", { class: "eyebrow" }, "Pads og loops"), h("h1", { text: t({ leg: "Lav et beat", d: "Pad-studiet" }) }),
    h("p", { class: "lead", text: t({ leg: "Tryk på pads og lav musik.", d: "Spil på pads, optag egne lyde, byg mønstre og lav loops." }) }),
    h("div", { class: "row" }, nameInput, h("button", { class: "primary big", onclick: make }, "Nyt beat")),
    h("h2", { text: t({ leg: "Dine beats", d: "Beats i familien" }) }), list,
    h("p", {}, h("a", { class: "btn", href: "#/beat" }, simple ? "Beat til min stemme" : "Beat til din stemme")));
  await load();
});

/* ---------- editor ---------- */
route(/^\/pads\/([\w-]+)$/, async (pid) => {
  const simple = S.profile.kind === "let";
  const [cat, proj] = await Promise.all([api("/pads/catalog"), api("/pads/projects/" + pid)]);
  const P = proj.data, lib = cat;
  P.lib = lib; // kun til brug her, sendes ikke
  const own = proj.mine || S.admin;
  const st = { tab: "sample", bank: "A", sel: 0, pat: 0, rec: false, song: false, fx: "", fxOn: false, saving: "", dirty: false, lastTap: 0, timer: null };
  let alive = true, saveT = null, raf = 0, stream = null, mrec = null, chunks = [], draft = null, micLevel = 0, micTimer = null, libraryDlg = null;
  const cleanups = [];
  const body = h("div", { class: "padapp" });
  const savedNote = h("span", { class: "muted", role: "status", "aria-live": "polite" });

  const cfgOf = (b, i) => P.banks[b][i];
  const keyOf = (b, i) => b + i;
  const curPat = () => P.patterns[st.pat];
  const stepDur = () => 60 / P.bpm / 4;

  /* --- gem --- */
  function plain() { const { lib: _l, ...rest } = P; return rest; }
  function changed() {
    if (!own) return;
    st.dirty = true; savedNote.textContent = "Gemmer";
    clearTimeout(saveT); saveT = setTimeout(save, 1200);
  }
  async function save() {
    clearTimeout(saveT);
    if (!own || !st.dirty) return;
    st.dirty = false;
    try { await api("/pads/projects/" + pid, { method: "PUT", json: plain() }); savedNote.textContent = "Gemt"; }
    catch (e) { st.dirty = true; savedNote.textContent = "Kunne ikke gemme"; toast(friendly(e), true); }
  }

  /* --- indlæs alle lyde i beatet --- */
  async function preload() {
    const ids = new Set();
    for (const b of PADS.BANKS) for (const c of P.banks[b]) if (c.sound) ids.add(c.sound);
    await Promise.all([...ids].map((id) => soundBuf(id).catch(() => null)));
  }

  /* --- spil en pad live --- */
  const padEls = new Map();
  function flash(el, on) { if (el) el.classList.toggle("hit", on); }
  async function hit(b, i, down = true) {
    const c = cfgOf(b, i), key = keyOf(b, i), el = padEls.get(key);
    if (!c.sound) { if (down) { st.sel = i; if (st.bank !== b) st.bank = b; draw(); openLibrary(); } return; }
    const buf = await soundBuf(c.sound).catch(() => null);
    if (!buf) { toast("Lyden kunne ikke hentes", true); return; }
    const ctx = acx();
    if (c.mode === "hold" && !down) { chokeVoice(key, ctx.currentTime); flash(el, false); return; }
    if (!down) return;
    if (c.mode === "loop" && Eng.voices.has(key)) { chokeVoice(key, ctx.currentTime); el && el.classList.remove("on"); return; }
    chokeVoice(key, ctx.currentTime);
    const v = startVoice(ctx, Eng.master, c, buf, ctx.currentTime, soundMeta(P, c.sound).bpm, P.bpm, c.mode === "loop" || c.mode === "hold");
    Eng.voices.set(key, v);
    if (c.mode === "one") { v.src.onended = () => { if (Eng.voices.get(key) === v) Eng.voices.delete(key); }; }
    flash(el, true); setTimeout(() => flash(el, false), c.mode === "one" ? 130 : 0);
    if (c.mode === "loop") el && el.classList.add("on");
    if (Seq.playing && st.rec) recordHit(key);
  }
  function recordHit(key) {
    const ctx = acx(), now = ctx.currentTime;
    let best = null;
    for (const q of Seq.queue) if (best === null || Math.abs(q.time - now) < Math.abs(best.time - now)) best = q;
    if (!best || Math.abs(best.time - now) > stepDur() * 1.5) return;
    const pat = P.patterns[best.pat]; if (!pat) return;
    const arr = (pat.grid[key] = pat.grid[key] || []);
    if (!arr.includes(best.step)) arr.push(best.step);
    changed(); if (st.tab === "sequence") drawGrid();
  }

  /* ---------- sekvenser ---------- */
  const Seq = { playing: false, pat: 0, step: 0, next: 0, timer: null, queue: [], chainPos: 0, queued: null, cur: -1 };
  function scheduleStep(patIdx, step, time) {
    const pat = P.patterns[patIdx]; if (!pat) return;
    Seq.queue.push({ time, step, pat: patIdx });
    if (Seq.queue.length > 64) Seq.queue.shift();
    const ctx = Eng.ac, sw = step % 2 ? P.swing * stepDur() : 0;
    for (const [key, steps] of Object.entries(pat.grid)) {
      if (!steps.includes(step)) continue;
      const c = cfgOf(key[0], +key.slice(1)); if (!c || !c.sound) continue;
      const buf = Eng.bufs.get(c.sound); if (!buf) { soundBuf(c.sound).catch(() => null); continue; }
      chokeVoice(key, time + sw);
      const v = startVoice(ctx, Eng.master, c, buf, time + sw, soundMeta(P, c.sound).bpm, P.bpm, false);
      Eng.voices.set(key, v);
    }
  }
  function seqTick() {
    const ctx = Eng.ac;
    while (Seq.next < ctx.currentTime + 0.14) {
      const pat = P.patterns[Seq.pat] || P.patterns[0];
      scheduleStep(Seq.pat, Seq.step, Seq.next);
      Seq.next += stepDur();
      Seq.step++;
      if (Seq.step >= pat.steps) {
        Seq.step = 0;
        if (Seq.queued !== null) { Seq.pat = Seq.queued; Seq.queued = null; st.pat = Seq.pat; if (st.tab === "perform") drawPerformScenes(); }
        else if (st.song && P.chain.length) { Seq.chainPos = (Seq.chainPos + 1) % P.chain.length; Seq.pat = P.chain[Seq.chainPos]; st.pat = Seq.pat; if (st.tab === "sequence") draw(); }
      }
    }
  }
  async function seqStart() {
    await preload();
    const ctx = acx();
    if (Seq.playing) return;
    Seq.playing = true; Seq.step = 0; Seq.queue = [];
    if (st.song && P.chain.length) { Seq.chainPos = 0; Seq.pat = P.chain[0]; st.pat = Seq.pat; } else Seq.pat = st.pat;
    Seq.next = ctx.currentTime + 0.08;
    Seq.timer = setInterval(seqTick, 25); seqTick();
    cursorLoop(); syncTransport();
  }
  function seqStop() {
    if (!Seq.playing) return;
    clearInterval(Seq.timer); Seq.playing = false; cancelAnimationFrame(raf);
    for (const k of [...Eng.voices.keys()]) { const el = padEls.get(k); if (!(el && el.classList.contains("on"))) chokeVoice(k, Eng.ac.currentTime); }
    setCursor(-1); syncTransport();
  }
  function cursorLoop() {
    const ctx = Eng.ac;
    let cur = -1;
    for (const q of Seq.queue) if (q.time <= ctx.currentTime) cur = q.step;
    if (cur !== Seq.cur) setCursor(cur);
    meterTick();
    raf = requestAnimationFrame(cursorLoop);
  }
  const cells = []; // cells[step] = [td...]
  function setCursor(step) {
    for (const col of cells) if (col) for (const td of col) td.classList.remove("cur");
    if (step >= 0 && cells[step]) for (const td of cells[step]) td.classList.add("cur");
    Seq.cur = step;
  }
  function togglePlay() { Seq.playing ? seqStop() : seqStart(); }

  /* ---------- tegn ---------- */
  function tabs() {
    const tb = (id, label) => h("button", { type: "button", role: "tab", "aria-selected": String(st.tab === id), class: st.tab === id ? "on" : "", onclick: () => { st.tab = id; draw(); } }, label);
    return h("div", { class: "padtabs", role: "tablist" }, tb("sample", "Sample"), tb("sequence", "Sekvens"), tb("perform", "Perform"),
      h("button", { type: "button", "aria-label": "Menu", "aria-haspopup": "dialog", onclick: menu }, svgIcon("menu", 26)));
  }
  function bankBar() {
    return h("div", { class: "bankbar" },
      h("div", { class: "banks", role: "group", "aria-label": "Bank" }, PADS.BANKS.map((b) => h("button", { type: "button", class: st.bank === b ? "on" : "", "aria-pressed": String(st.bank === b), onclick: () => { st.bank = b; st.sel = Math.min(st.sel, 15); draw(); } }, b))),
      h("button", { type: "button", class: "libbtn", onclick: openLibrary }, svgIcon("up", 22), "Lyde"));
  }
  function padButton(b, i, big) {
    const c = cfgOf(b, i), key = keyOf(b, i);
    const cv = h("canvas", { width: "96", height: "64", "aria-hidden": "true" });
    const lbl = c.sound ? padName(c, lib) : "";
    const el = h("button", { type: "button", class: `pad${c.sound ? "" : " empty"}${st.tab === "sample" && st.sel === i ? " sel" : ""}${Eng.voices.has(key) && c.mode === "loop" ? " on" : ""}`, "aria-label": `Pad ${i + 1}${lbl ? ": " + lbl : ", tom"}` }, cv, lbl ? h("span", { class: "lab", text: lbl }) : h("span", { class: "lab muted", text: String(i + 1) }));
    padEls.set(key, el);
    if (c.sound) soundBuf(c.sound).then((buf) => { if (buf) drawWave(cv, bufPeaks(c.sound, buf)); }).catch(() => {});
    const ptr = (down) => (ev) => { ev.preventDefault(); if (down && st.tab === "sample") { st.sel = i; markSel(); syncKnobs(); } hit(b, i, down); };
    el.addEventListener("pointerdown", ptr(true));
    el.addEventListener("pointerup", ptr(false)); el.addEventListener("pointerleave", (ev) => { if (ev.buttons) hit(b, i, false); });
    el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); if (!ev.repeat) hit(b, i, true); } });
    el.addEventListener("keyup", (ev) => { if (ev.key === "Enter" || ev.key === " ") hit(b, i, false); });
    return el;
  }
  function drawWave(cv, pk) {
    const g = cv.getContext("2d"), w = cv.width, hgt = cv.height, mid = hgt / 2;
    g.clearRect(0, 0, w, hgt); g.fillStyle = getComputedStyle(cv).color || "#000";
    const bw = w / pk.length;
    for (let i = 0; i < pk.length; i++) { const hh = Math.max(2, pk[i] * hgt * 0.9); g.fillRect(i * bw, mid - hh / 2, Math.max(1, bw - 1), hh); }
  }
  function markSel() { for (let i = 0; i < 16; i++) { const e = padEls.get(keyOf(st.bank, i)); if (e) e.classList.toggle("sel", st.tab === "sample" && st.sel === i); } }
  function padGrid(big) {
    padEls.clear();
    return h("div", { class: "padgrid" + (big ? " big" : ""), role: "group", "aria-label": "Pads" }, Array.from({ length: 16 }, (_, i) => padButton(st.bank, i, big)));
  }

  /* --- sample-fanen --- */
  let knobs = {};
  function knob(id, label, min, max, step, fmt) {
    const out = h("output", { for: "k_" + id });
    const inp = h("input", { id: "k_" + id, type: "range", min, max, step, "aria-label": label });
    inp.addEventListener("input", () => { const c = cfgOf(st.bank, st.sel); c[id] = +inp.value; out.textContent = fmt(c[id]); changed(); });
    knobs[id] = { inp, out, fmt };
    return h("label", { class: "knob" }, h("span", { class: "kname", text: label }), inp, out);
  }
  function syncKnobs() {
    const c = cfgOf(st.bank, st.sel);
    for (const [id, k] of Object.entries(knobs)) { k.inp.value = c[id]; k.out.textContent = k.fmt(c[id]); k.inp.disabled = !c.sound; }
    if (knobs.mode) { /* ingen */ }
    const m = body.querySelector(".modes"); if (m) for (const b of m.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.m === c.mode));
    const sy = body.querySelector("#syncbox"); if (sy) { sy.checked = !!c.sync; sy.disabled = !c.sound; }
    const nm = body.querySelector("#padname"); if (nm) { nm.value = c.sound ? padName(c, lib) : ""; nm.disabled = !c.sound; }
  }
  function micSection() {
    const dots = h("div", { class: "dots", "aria-hidden": "true" }, Array.from({ length: 6 }, () => h("i")));
    st.dots = dots;
    const recBtn = h("button", { type: "button", class: "micbtn" + (mrec ? " on" : ""), id: "micbtn", "aria-pressed": String(!!mrec), onclick: toggleMic }, svgIcon("mic", 24), mrec ? "Stop" : "Mic");
    const fxBtns = PadsFx.FX.map((f) => h("button", { type: "button", class: "fxb" + (st.fx === f.id ? " on" : ""), "aria-pressed": String(st.fx === f.id), "aria-label": f.name, title: f.name, onclick: () => { st.fx = st.fx === f.id ? "" : f.id; if (st.fx) st.fxOn = true; if (draft) previewDraft(); else draw(); } },
      h("span", { class: "fxi", "aria-hidden": "true" }), h("span", { class: "fxn", text: f.name })));
    fxBtns.forEach((b, i) => { b.querySelector(".fxi").innerHTML = `<svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${PadsFx.FX[i].icon}"/></svg>`; });
    return h("section", { class: "micsec", "aria-label": "Optag og effekter" },
      h("div", { class: "microw" },
        h("div", { class: "micleft" }, dots, recBtn, simple ? null : h("button", { type: "button", class: "upbtn", onclick: pickFile }, svgIcon("up", 22), "Hent fil")),
        h("div", { class: "fxgrid" }, h("p", { class: "fxhead", text: "Mikrofoneffekter" }), h("div", { class: "fxbtns" }, fxBtns))),
      draft ? draftPanel() : (mrec ? h("p", { class: "recdot on", role: "status" }, "Optager") : micNote()));
  }
  function sampleTab() {
    knobs = {};
    const c = () => cfgOf(st.bank, st.sel);
    const modeBtn = (m, label) => h("button", { type: "button", "data-m": m, "aria-pressed": String(c().mode === m), onclick: () => { c().mode = m; changed(); syncKnobs(); } }, label);
    return h("div", {},
      micSection(),
      h("div", { class: "knobrow" },
        knob("vol", "Volumen", 0, 1.5, 0.01, (v) => Math.round(v * 100) + "%"), knob("pitch", "Tone", -12, 12, 1, (v) => (v > 0 ? "+" : "") + v), knob("pan", "Balance", -1, 1, 0.05, (v) => (Math.abs(v) < 0.05 ? "midt" : v < 0 ? "venstre" : "højre")),
        h("div", { class: "knobbtns" },
          simple ? null : h("button", { type: "button", onclick: editSound }, "Rediger"),
          h("button", { type: "button", class: "danger", onclick: () => { cfgOf(st.bank, st.sel).sound = ""; cfgOf(st.bank, st.sel).name = ""; changed(); draw(); } }, "Tøm pad"))),
      h("div", { class: "padopts" },
        h("label", { class: "nm" }, "Navn", h("input", { id: "padname", type: "text", maxlength: "16", oninput: (e) => { c().name = e.target.value; changed(); const el = padEls.get(keyOf(st.bank, st.sel)); if (el) el.querySelector(".lab").textContent = e.target.value || padName({ sound: c().sound }, lib); } })),
        h("div", { class: "modes", role: "group", "aria-label": "Afspilning" }, modeBtn("one", "Én gang"), modeBtn("loop", "Loop"), modeBtn("hold", "Hold")),
        h("label", { class: "chk" }, h("input", { id: "syncbox", type: "checkbox", onchange: (e) => { c().sync = e.target.checked; changed(); } }), "Følg tempoet")),
      padGrid(false), bankBar());
  }

  /* --- sekvens-fanen --- */
  const gridHost = h("div", { class: "seqwrap" });
  function transport(withRec) {
    return h("div", { class: "transport" },
      h("button", { type: "button", class: "primary tp", id: "playbtn", onclick: togglePlay, "aria-pressed": String(Seq.playing) }, Seq.playing ? "Stop" : "Spil"),
      withRec ? h("button", { type: "button", class: st.rec ? "on" : "", "aria-pressed": String(st.rec), onclick: () => { st.rec = !st.rec; draw(); if (st.rec && !Seq.playing) seqStart(); } }, h("span", { class: "rd" }), "Optag") : null,
      h("div", { class: "bpm" }, h("button", { type: "button", "aria-label": "Langsommere", onclick: () => setBpm(P.bpm - 2) }, "−"), h("output", { id: "bpmout", text: P.bpm + " bpm" }), h("button", { type: "button", "aria-label": "Hurtigere", onclick: () => setBpm(P.bpm + 2) }, "+")),
      h("label", { class: "slim" }, "Tempo", h("input", { type: "range", min: 50, max: 200, value: P.bpm, "aria-label": "Tempo", oninput: (e) => setBpm(+e.target.value, true) })));
  }
  function setBpm(v, noDraw) {
    P.bpm = Math.max(50, Math.min(200, Math.round(v))); changed();
    const o = body.querySelector("#bpmout"); if (o) o.textContent = P.bpm + " bpm";
    if (!noDraw) { const r = body.querySelector('input[type=range][aria-label="Tempo"]'); if (r) r.value = P.bpm; }
  }
  function syncTransport() { const b = body.querySelector("#playbtn"); if (b) { b.textContent = Seq.playing ? "Stop" : "Spil"; b.setAttribute("aria-pressed", String(Seq.playing)); } }
  function patternBar() {
    return h("div", { class: "patbar", role: "group", "aria-label": "Mønster" },
      P.patterns.map((p, i) => h("button", { type: "button", class: st.pat === i ? "on" : "", "aria-pressed": String(st.pat === i), onclick: () => { st.pat = i; if (Seq.playing) Seq.queued = i; draw(); } }, String(i + 1))));
  }
  function drawGrid() {
    const pat = curPat(), steps = pat.steps;
    cells.length = 0; for (let s = 0; s < steps; s++) cells[s] = [];
    const tbl = h("table", { class: "seq", role: "grid", "aria-label": "Trinsekvens" });
    for (let i = 0; i < 16; i++) {
      const key = keyOf(st.bank, i), c = cfgOf(st.bank, i), on = new Set(pat.grid[key] || []);
      const tr = h("tr", {}, h("th", { scope: "row", class: c.sound ? "" : "muted", text: c.sound ? padName(c, lib) : String(i + 1) }));
      for (let s = 0; s < steps; s++) {
        const td = h("td", { class: `${s % 4 === 0 ? "beat " : ""}${on.has(s) ? "on" : ""}`, role: "gridcell", "aria-selected": String(on.has(s)), "aria-label": `${c.sound ? padName(c, lib) : "Pad " + (i + 1)}, trin ${s + 1}`, tabindex: "-1" });
        td.addEventListener("pointerdown", (ev) => {
          ev.preventDefault();
          if (!c.sound) { st.sel = i; openLibrary(); return; }
          const arr = (pat.grid[key] = pat.grid[key] || []), k = arr.indexOf(s);
          if (k >= 0) arr.splice(k, 1); else { arr.push(s); preview(st.bank, i); }
          td.classList.toggle("on", k < 0); td.setAttribute("aria-selected", String(k < 0)); changed();
        });
        cells[s].push(td); tr.append(td);
      }
      tbl.append(tr);
    }
    gridHost.replaceChildren(tbl);
    if (Seq.playing && Seq.cur >= 0) setCursor(Seq.cur);
  }
  async function preview(b, i) {
    const c = cfgOf(b, i); const buf = await soundBuf(c.sound).catch(() => null); if (!buf) return;
    const ctx = acx(); startVoice(ctx, Eng.master, { ...c, vol: Math.min(c.vol, 1) * 0.8 }, buf, ctx.currentTime, 0, P.bpm, false);
  }
  function sequenceTab() {
    const pat = curPat();
    return h("div", {},
      transport(true), patternBar(),
      h("div", { class: "row seqtools" },
        simple ? null : h("button", { type: "button", onclick: () => { pat.steps = pat.steps === 16 ? 32 : 16; changed(); draw(); } }, pat.steps === 16 ? "Gør længere (32)" : "Gør kortere (16)"),
        simple ? null : h("label", { class: "slim" }, "Sving", h("input", { type: "range", min: 0, max: 0.5, step: 0.01, value: P.swing, "aria-label": "Sving", oninput: (e) => { P.swing = +e.target.value; changed(); } })),
        h("button", { type: "button", onclick: async () => { if (await confirmBox("Vil du rydde mønstret?", "Ryd", true, "Behold")) { pat.grid = {}; changed(); drawGrid(); } } }, "Ryd mønster"),
        simple ? null : h("button", { type: "button", onclick: copyPattern }, "Kopiér til næste")),
      gridHost, bankBar(),
      simple ? null : chainBox());
  }
  function copyPattern() {
    const n = (st.pat + 1) % P.patterns.length;
    P.patterns[n].grid = JSON.parse(JSON.stringify(curPat().grid)); P.patterns[n].steps = curPat().steps; changed(); toast(`Kopieret til mønster ${n + 1}`);
  }
  function chainBox() {
    return h("div", { class: "chain" }, h("h3", { text: "Rækkefølge" }),
      h("div", { class: "row" },
        h("div", { class: "chips", "aria-label": "Rækkefølge af mønstre" }, P.chain.length ? P.chain.map((p, i) => h("span", { class: "chip" + (Seq.playing && st.song && Seq.chainPos === i ? " on" : ""), text: String(p + 1) })) : [h("span", { class: "muted", text: "Tom" })]),
        h("button", { type: "button", onclick: () => { if (P.chain.length < 32) { P.chain.push(st.pat); changed(); draw(); } } }, `Tilføj mønster ${st.pat + 1}`),
        h("button", { type: "button", onclick: () => { P.chain.pop(); changed(); draw(); } }, "Fjern sidste"),
        h("label", { class: "chk" }, h("input", { type: "checkbox", checked: st.song, onchange: (e) => { st.song = e.target.checked; } }), "Spil hele rækken")));
  }

  /* --- perform-fanen --- */
  let sceneHost = null;
  function drawPerformScenes() {
    if (!sceneHost) return;
    sceneHost.replaceChildren(...P.patterns.map((p, i) => h("button", { type: "button", class: (Seq.playing ? Seq.pat === i : st.pat === i) ? "on" : (Seq.queued === i ? "queued" : ""), "aria-pressed": String(st.pat === i), onclick: () => { st.pat = i; if (Seq.playing) Seq.queued = i; drawPerformScenes(); } }, String(i + 1))));
  }
  function performTab() {
    sceneHost = h("div", { class: "scenes", role: "group", "aria-label": "Mønstre" });
    drawPerformScenes();
    return h("div", {}, transport(true), h("p", { class: "muted", text: "Tryk på et tal for at skifte mønster ved næste runde. Tryk på pads for at spille. Optag lægger dine tryk ind i mønstret." }), sceneHost, padGrid(true), bankBar());
  }

  /* --- optagelse, upload og effekter --- */
  async function toggleMic() {
    if (mrec) { mrec.stop(); return; }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
    } catch (e) { toast(friendly(e), true); return; }
    const ctx = acx(), src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
    chunks = [];
    mrec = new MediaRecorder(stream);
    mrec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
    mrec.onstop = async () => {
      clearInterval(micTimer); stream.getTracks().forEach((t) => t.stop()); const blob = new Blob(chunks, { type: mrec.mimeType }); mrec = null; micLevel = 0;
      try { await loadDraft(blob, "Optagelse"); } catch (e) { toast("Optagelsen kunne ikke læses. Prøv igen.", true); draw(); }
    };
    mrec.start();
    const a = new Float32Array(an.fftSize), t0 = Date.now();
    micTimer = setInterval(() => {
      an.getFloatTimeDomainData(a); let m = 0; for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i]));
      micLevel = m; dotsUpdate();
      if (Date.now() - t0 > PADS.MAXREC * 1000 && mrec) mrec.stop();
    }, 60);
    draw();
  }
  function dotsUpdate() { if (!st.dots) return; const n = Math.min(6, Math.round(micLevel * 14)); [...st.dots.children].forEach((d, i) => d.classList.toggle("lit", i < n)); }
  function meterTick() { /* reserveret til niveau under afspilning */ }
  function pickFile() {
    const f = h("input", { type: "file", accept: "audio/*,.wav,.mp3,.m4a,.ogg,.flac,.aac,.webm" });
    f.addEventListener("change", async () => { const file = f.files[0]; if (!file) return; try { await loadDraft(file, file.name.replace(/\.[^.]+$/, "")); } catch (e) { toast("Den fil kan jeg ikke åbne. Prøv en wav eller mp3.", true); } });
    f.click();
  }
  async function loadDraft(blob, name) {
    const ab = await blob.arrayBuffer(), buf = await acx().decodeAudioData(ab);
    const ch = [];
    for (let c = 0; c < Math.min(2, buf.numberOfChannels); c++) ch.push(buf.getChannelData(c).slice());
    const max = Math.round(buf.sampleRate * 60);
    if (ch[0].length > max) { ch.forEach((c, i) => (ch[i] = c.slice(0, max))); toast("Lyden er klippet til 60 sekunder"); }
    draft = { ch, sr: buf.sampleRate, name: name.slice(0, 30), kind: ch[0].length / buf.sampleRate > 8 ? "sample" : "lyd", bpm: 0, trimmed: false };
    if (name === "Optagelse") { draft.ch = draft.ch.map((c) => PadsFx.trimSilence(c, draft.sr)); draft.name = "Min lyd"; }
    previewDraft();
  }
  function processed() {
    if (!draft) return null;
    let ch = draft.ch;
    if (st.fx) { ch = ch.map((c) => PadsFx.apply(st.fx, c, draft.sr)); }
    else ch = ch.map((c) => PadsFx.normalize(c, 0.9));
    const lim = (draft.kind === "beat" ? 60 : 20) * draft.sr; return ch.map((c) => c.slice(0, lim));
  }
  let draftSrc = null;
  function playArrays(ch, sr) {
    const ctx = acx(), b = ctx.createBuffer(ch.length, ch[0].length, sr); ch.forEach((c, i) => b.copyToChannel(c, i));
    try { if (draftSrc) draftSrc.stop(); } catch (e) { /* */ }
    const s = ctx.createBufferSource(); s.buffer = b; s.connect(Eng.master); s.start(); draftSrc = s;
  }
  function previewDraft() { draw(); const ch = processed(); if (ch) playArrays(ch, draft.sr); }
  function draftPanel() {
    const nm = h("input", { type: "text", maxlength: "30", value: draft.name, "aria-label": "Navn på lyden", oninput: (e) => { draft.name = e.target.value; } });
    const kind = h("select", { "aria-label": "Slags lyd", onchange: (e) => { draft.kind = e.target.value; bpmL.hidden = draft.kind !== "beat"; } }, [["lyd", "Lyd"], ["sample", "Sample"], ["beat", "Beat eller loop"]].map(([v, l]) => h("option", { value: v, selected: v === draft.kind }, l)));
    const bpm = h("input", { type: "number", min: "0", max: "300", placeholder: "bpm", value: draft.bpm || "", "aria-label": "Tempo i bpm", oninput: (e) => { draft.bpm = +e.target.value || 0; } });
    const bpmL = h("label", { class: "slim", hidden: draft.kind !== "beat" }, "Tempo", bpm);
    const cv = h("canvas", { width: "600", height: "64", class: "draftwave", "aria-hidden": "true" });
    const ch = processed();
    setTimeout(() => drawWave(cv, PadsFx.peaks(ch[0], 120)), 0);
    return h("div", { class: "draft" }, cv,
      h("p", { class: "muted", text: `${(ch[0].length / draft.sr).toFixed(1)} sekunder${st.fx ? " · effekt: " + PadsFx.FX.find((f) => f.id === st.fx).name : ""}` }),
      h("div", { class: "row" }, nm, simple ? null : kind, simple ? null : bpmL),
      h("div", { class: "row" },
        h("button", { type: "button", onclick: previewDraft }, "Lyt"),
        h("button", { type: "button", class: "primary", onclick: () => saveDraft(true) }, `Læg på pad ${st.sel + 1}`),
        simple ? null : h("button", { type: "button", onclick: () => saveDraft(false) }, "Gem i biblioteket"),
        h("button", { type: "button", onclick: () => { draft = null; try { draftSrc && draftSrc.stop(); } catch (e) { /* */ } draw(); } }, "Prøv igen")));
  }
  async function uploadArrays(ch, sr, name, kind, bpm) {
    const fd = new FormData();
    fd.append("file", PadsFx.encodeWav(ch, sr), "lyd.wav"); fd.append("name", name || "Lyd"); fd.append("kind", kind); fd.append("bpm", String(bpm || 0));
    const s = await api("/pads/sounds", { method: "POST", body: fd });
    const b = acx().createBuffer(ch.length, ch[0].length, sr); ch.forEach((c, i) => b.copyToChannel(c, i));
    lib.sounds.unshift(s); Eng.bufs.set(s.id, b);
    return s;
  }
  async function saveDraft(toPad) {
    const ch = processed(), d = draft;
    try {
      const s = await uploadArrays(ch, d.sr, d.name, d.kind, d.bpm);
      if (toPad) assign(st.bank, st.sel, s);
      draft = null; toast(toPad ? "Lyden ligger på padden" : "Lyden er gemt i biblioteket"); draw();
    } catch (e) { toast(friendly(e), true); }
  }
  function assign(b, i, snd) {
    const kindBeat = snd.kind === "beat";
    P.banks[b][i] = { sound: snd.id, name: (snd.name || "").slice(0, 16), vol: 1, pitch: 0, pan: 0, mode: kindBeat ? "loop" : "one", sync: kindBeat && snd.bpm > 0 };
    changed();
  }

  /* --- rediger lyd --- */
  async function editSound() {
    const c = cfgOf(st.bank, st.sel); if (!c.sound) { toast("Vælg en pad med en lyd først"); return; }
    const buf = await soundBuf(c.sound).catch(() => null); if (!buf) return;
    let ch = [buf.getChannelData(0).slice()], sr = buf.sampleRate, hist = [];
    const cv = h("canvas", { width: "640", height: "120", class: "editwave", "aria-label": "Lydens bølgeform" });
    const a = h("input", { type: "range", min: 0, max: 1000, value: 0, "aria-label": "Start" }), z = h("input", { type: "range", min: 0, max: 1000, value: 1000, "aria-label": "Slut" });
    const info = h("p", { class: "muted" });
    const nameI = h("input", { type: "text", maxlength: "30", value: (padName(c, lib) || "Lyd") + " 2", "aria-label": "Navn på den nye lyd" });
    function paint() {
      const g = cv.getContext("2d"), pk = PadsFx.peaks(ch[0], 160); g.clearRect(0, 0, 640, 120);
      const cs = getComputedStyle(cv); g.fillStyle = cs.color; for (let i = 0; i < pk.length; i++) { const hh = Math.max(2, pk[i] * 110); g.fillRect(i * 4, 60 - hh / 2, 3, hh); }
      const s = +a.value / 1000 * 640, e = +z.value / 1000 * 640; g.fillStyle = cs.getPropertyValue("--accent") || cs.color; g.globalAlpha = 0.25; g.fillRect(0, 0, s, 120); g.fillRect(e, 0, 640 - e, 120); g.globalAlpha = 1;
      info.textContent = `${(ch[0].length / sr).toFixed(2)} sekunder`;
    }
    const op = (fn) => () => { hist.push(ch); ch = ch.map(fn); a.value = 0; z.value = 1000; paint(); };
    const tools = [
      ["Beskær", () => { hist.push(ch); const s = Math.round(+a.value / 1000 * ch[0].length), e = Math.round(+z.value / 1000 * ch[0].length); if (e - s < 200) { hist.pop(); toast("Der er for lidt tilbage"); return; } ch = ch.map((x) => PadsFx.trim(x, s, e)); a.value = 0; z.value = 1000; paint(); }],
      ["Vend", op((x) => PadsFx.reverse(x))], ["Normalisér", op((x) => PadsFx.normalize(x, 0.9))], ["Udton", op((x) => PadsFx.fadeOut(x, sr, 0.2))], ["Tone ind", op((x) => PadsFx.fadeIn(x, sr, 0.1))],
    ];
    const fxRow = PadsFx.FX.map((f) => h("button", { type: "button", onclick: op((x) => PadsFx.apply(f.id, x, sr)) }, f.name));
    const dlg = h("dialog", { class: "editdlg" }, h("h2", { text: "Rediger lyd" }), cv, h("div", { class: "trim" }, a, z), info,
      h("div", { class: "row" }, tools.map(([n, f]) => h("button", { type: "button", onclick: f }, n)), h("button", { type: "button", onclick: () => { if (hist.length) { ch = hist.pop(); paint(); } } }, "Fortryd")),
      h("p", { class: "muted", text: "Effekter" }), h("div", { class: "row" }, fxRow),
      h("label", { class: "nm" }, "Gem som", nameI),
      h("div", { class: "row end" }, h("button", { type: "button", onclick: () => playArrays(ch, sr) }, "Lyt"), h("button", { type: "button", onclick: () => dlg.close() }, "Annullér"),
        h("button", { type: "button", class: "primary", onclick: async () => { try { const s = await uploadArrays(ch, sr, nameI.value, "lyd", 0); const old = cfgOf(st.bank, st.sel); assign(st.bank, st.sel, s); P.banks[st.bank][st.sel].vol = old.vol; P.banks[st.bank][st.sel].pitch = old.pitch; P.banks[st.bank][st.sel].pan = old.pan; dlg.close(); toast("Gemt som en ny lyd. Den gamle ligger stadig i biblioteket."); draw(); } catch (e) { toast(friendly(e), true); } } }, "Gem som ny lyd")));
    a.addEventListener("input", paint); z.addEventListener("input", paint);
    dlg.addEventListener("close", () => dlg.remove()); document.body.append(dlg); dlg.showModal(); paint();
  }

  /* --- bibliotek --- */
  function openLibrary() {
    if (libraryDlg) return;
    let tab = "fælles", group = "Akustisk", q = "";
    const listHost = h("div", { class: "liblist" });
    const kindSel = h("select", { "aria-label": "Slags lyd" }, [["lyd", "Lyd"], ["sample", "Sample"], ["beat", "Beat eller loop"]].map(([v, l]) => h("option", { value: v }, l)));
    const bpmI = h("input", { type: "number", min: "0", max: "300", placeholder: "bpm", "aria-label": "Tempo i bpm" });
    const dlg = h("dialog", { class: "libdlg" });
    libraryDlg = dlg;
    const row = (s, builtin) => h("div", { class: "libitem" },
      h("div", { class: "grow" }, h("b", { text: s.name }), h("div", { class: "muted", text: builtin ? s.group : `${s.kind === "beat" ? "Beat" : s.kind === "sample" ? "Sample" : "Lyd"} · ${s.dur.toFixed(1)} s${s.bpm ? " · " + s.bpm + " bpm" : ""} · ${s.mine ? "din" : s.owner_name}` })),
      h("button", { type: "button", onclick: async () => { const b = await soundBuf(s.id).catch(() => null); if (b) { const ctx = acx(); startVoice(ctx, Eng.master, { vol: 1, pitch: 0, pan: 0 }, b, ctx.currentTime, 0, P.bpm, false); } } }, "Lyt"),
      h("button", { type: "button", class: "primary", onclick: () => { assign(st.bank, st.sel, builtin ? { id: s.id, name: s.name, kind: "lyd", bpm: 0 } : s); dlg.close(); draw(); } }, `Læg på pad ${st.sel + 1}`),
      !builtin && s.mine && !simple ? h("button", { type: "button", "aria-label": "Fjern " + s.name, onclick: async () => { if (!(await confirmBox(`Vil du fjerne "${s.name}" fra biblioteket? Den forsvinder for alle i familien.`, "Fjern", true, "Behold"))) return; try { await api("/pads/sounds/" + s.id.slice(2), { method: "DELETE" }); lib.sounds = lib.sounds.filter((x) => x.id !== s.id); fill(); } catch (e) { toast(friendly(e), true); } } }, "Fjern") : null);
    function fill() {
      const ql = q.toLowerCase();
      const items = tab === "fælles" ? lib.sounds.filter((s) => !ql || s.name.toLowerCase().includes(ql)).map((s) => row(s, false)) : lib.builtin.filter((b) => b.group === group && (!ql || b.name.toLowerCase().includes(ql))).map((b) => row(b, true));
      listHost.replaceChildren(...(items.length ? items : [h("p", { class: "muted", text: tab === "fælles" ? "Der er ingen fælles lyde endnu. Optag en lyd, eller hent en fil." : "Ingen lyde." })]));
    }
    const tabBtn = (id, label, g) => h("button", { type: "button", "aria-pressed": String(tab === id && (!g || group === g)), onclick: () => { tab = id; if (g) group = g; head.replaceChildren(...heads()); fill(); } }, label);
    const heads = () => [tabBtn("fælles", "Fælles"), ...["Akustisk", "Elektronisk", "Mund", "Toner"].map((g) => tabBtn("indbygget", g, g))];
    const head = h("div", { class: "libtabs", role: "group", "aria-label": "Grupper" }, heads());
    const search = h("input", { type: "search", placeholder: "Søg", "aria-label": "Søg i lyde", oninput: (e) => { q = e.target.value; fill(); } });
    const up = simple ? null : h("div", { class: "row libup" }, h("button", { type: "button", onclick: () => { dlg.close(); pickFile(); } }, svgIcon("up", 22), "Hent lyd fra en fil"));
    dlg.append(h("h2", { text: `Lyde til pad ${st.sel + 1} i bank ${st.bank}` }), h("p", { class: "muted", text: "De fælles lyde kan bruges af alle i familien." }), head, search, listHost, up,
      h("div", { class: "row end" }, h("button", { type: "button", class: "primary", onclick: () => dlg.close() }, "Luk")));
    dlg.addEventListener("close", () => { dlg.remove(); libraryDlg = null; });
    document.body.append(dlg); dlg.showModal(); fill();
  }

  /* --- mix-ned --- */
  async function renderMix(mode) {
    await preload();
    const sr = 44100, sd = stepDur();
    const seq = mode === "song" && P.chain.length ? P.chain : [st.pat];
    const loop = mode === "loop";
    const total = seq.reduce((n, p) => n + P.patterns[p].steps, 0) * sd;
    const length = Math.ceil((loop ? total * 2 : total + 2.0) * sr);
    const oc = new OfflineAudioContext(2, length, sr);
    const master = oc.createGain(); master.gain.value = P.master;
    const comp = oc.createDynamicsCompressor(); comp.threshold.value = -10; comp.ratio.value = 5; master.connect(comp); comp.connect(oc.destination);
    const passes = loop ? 2 : 1;
    let t = 0;
    for (let k = 0; k < passes; k++) for (const pi of seq) {
      const pat = P.patterns[pi];
      for (let s = 0; s < pat.steps; s++, t += sd) {
        const sw = s % 2 ? P.swing * sd : 0;
        for (const [key, steps] of Object.entries(pat.grid)) {
          if (!steps.includes(s)) continue;
          const c = cfgOf(key[0], +key.slice(1)); const buf = c && c.sound ? Eng.bufs.get(c.sound) : null; if (!buf) continue;
          const v = startVoice(oc, master, c, buf, t + sw, soundMeta(P, c.sound).bpm, P.bpm, false);
          void v;
        }
      }
    }
    const out = await oc.startRendering();
    let a = out.getChannelData(0), b = out.getChannelData(1);
    if (loop) { const L = Math.round(total * sr); a = a.slice(L, L + L); b = b.slice(L, L + L); }
    else { let e = a.length; while (e > 1000 && Math.abs(a[e - 1]) < 0.001 && Math.abs(b[e - 1]) < 0.001) e--; a = a.slice(0, e); b = b.slice(0, e); }
    const pk = Math.max(PadsFx.peak(a), PadsFx.peak(b)) || 1, g = pk > 0.95 ? 0.95 / pk : 1;
    if (g !== 1) { a = a.map((x) => x * g); b = b.map((x) => x * g); }
    return { ch: [a, b], sr, seconds: a.length / sr, peak: pk };
  }
  async function exportMix(mode, toLibrary) {
    try {
      toast("Laver lyden");
      const r = await renderMix(mode);
      if (toLibrary) { const s = await uploadArrays(r.ch, r.sr, `${P.name} (loop)`.slice(0, 30), "beat", P.bpm); toast("Loopet ligger nu i det fælles bibliotek"); return s; }
      const url = URL.createObjectURL(PadsFx.encodeWav(r.ch, r.sr)), a = h("a", { href: url, download: `${P.name.replace(/[^\p{L}\p{N} ._-]/gu, "").trim() || "beat"}.wav` });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000); toast("Lydfilen er hentet");
    } catch (e) { toast(friendly(e), true); }
  }
  window.__padsRender = renderMix; // bruges af testen i Chrome

  /* --- menu --- */
  function menu() {
    const nameI = h("input", { type: "text", maxlength: "40", value: P.name, "aria-label": "Navn på beatet", disabled: !own, oninput: (e) => { P.name = e.target.value.trim() || "Mit beat"; changed(); } });
    const dlg = h("dialog", { class: "menudlg" }, h("h2", { text: "Beat" }), h("label", { class: "nm" }, "Navn", nameI),
      own ? null : h("p", { class: "hint", text: "Det her beat tilhører " + proj.owner_name + ". Du kan lytte og lege med det, men ændringer bliver ikke gemt. Lav en kopi for at gemme dine egne." }),
      h("div", { class: "stack" },
        h("button", { type: "button", onclick: () => { dlg.close(); exportMix("loop", true); } }, "Gem loopet i biblioteket"),
        h("button", { type: "button", onclick: () => { dlg.close(); exportMix("loop", false); } }, "Hent loopet som lydfil"),
        simple ? null : h("button", { type: "button", onclick: () => { dlg.close(); exportMix("song", false); } }, "Hent hele rækken som lydfil"),
        h("button", { type: "button", onclick: async () => { dlg.close(); await save(); try { const c = await api(`/pads/projects/${pid}/copy`, { method: "POST" }); location.hash = "#/pads/" + c.id; } catch (e) { toast(friendly(e), true); } } }, "Lav en kopi"),
        own && !simple ? h("button", { type: "button", class: "danger", onclick: async () => { dlg.close(); if (!(await confirmBox("Vil du slette beatet? Det kan ikke fortrydes.", "Slet beatet", true, "Behold"))) return; try { await api("/pads/projects/" + pid, { method: "DELETE" }); st.dirty = false; location.hash = "#/pads"; } catch (e) { toast(friendly(e), true); } } }, "Slet beatet") : null,
        h("a", { class: "btn", href: "#/pads" }, "Alle beats")),
      h("div", { class: "row end" }, h("button", { type: "button", class: "primary", onclick: () => dlg.close() }, "Luk")));
    dlg.addEventListener("close", () => dlg.remove()); document.body.append(dlg); dlg.showModal();
  }

  /* --- tegn siden --- */
  function draw() {
    setCursor(-1);
    cells.length = 0;
    const view = st.tab === "sample" ? sampleTab() : st.tab === "sequence" ? sequenceTab() : performTab();
    body.replaceChildren(...[h("div", { class: "padhead" }, h("h1", { text: P.name }), savedNote), tabs(), !own ? h("p", { class: "hint" }, "Det her beat tilhører " + proj.owner_name + ". ", h("button", { type: "button", onclick: async () => { try { const c = await api(`/pads/projects/${pid}/copy`, { method: "POST" }); location.hash = "#/pads/" + c.id; } catch (e) { toast(friendly(e), true); } } }, "Lav en kopi")) : null, view].filter(Boolean));
    if (st.tab === "sequence") drawGrid();
    if (st.tab === "sample") syncKnobs();
    syncTransport();
  }
  function onKey(ev) {
    const tg = ev.target; if (tg && /^(INPUT|TEXTAREA|SELECT)$/.test(tg.tagName)) return;
    if (document.querySelector("dialog[open]")) return;
    if (ev.code === "Space" && st.tab !== "sample") { ev.preventDefault(); togglePlay(); return; }
    const i = PADS.KEYS.indexOf(ev.key.toLowerCase());
    if (i >= 0 && !ev.repeat && !ev.metaKey && !ev.ctrlKey) { if (st.tab === "sample") { st.sel = i; markSel(); syncKnobs(); } hit(st.bank, i, ev.type === "keydown"); }
  }
  document.addEventListener("keydown", onKey); document.addEventListener("keyup", onKey);
  onLeave(() => {
    alive = false; document.removeEventListener("keydown", onKey); document.removeEventListener("keyup", onKey);
    seqStop(); clearInterval(micTimer); try { if (mrec) mrec.stop(); stream && stream.getTracks().forEach((t) => t.stop()); } catch (e) { /* */ }
    for (const k of [...Eng.voices.keys()]) chokeVoice(k, Eng.ac ? Eng.ac.currentTime : 0);
    if (st.dirty && own) { clearTimeout(saveT); fetch("/api/pads/projects/" + pid, { method: "PUT", keepalive: true, headers: { "X-Studio": "1", "Content-Type": "application/json", "X-Profile": S.profile.id }, body: JSON.stringify(plain()) }); }
    document.querySelectorAll("dialog.libdlg, dialog.editdlg, dialog.menudlg").forEach((d) => d.remove());
  });
  setPage(body);
  window.__pads = { P, st, Seq, hit, seqStart, seqStop, draw, save, Eng };
  draw();
  preload().then(() => alive && st.tab === "sample" && !draft && !mrec && draw()).catch(() => {});
});
