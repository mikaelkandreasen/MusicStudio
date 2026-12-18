/* © SAEM – design: se LICENSE-DESIGN.md. Stilene Leg, Studio og Pro (saem-design-kids).
   Stilen er en præference pr. profil og ændrer udseende og tone. Den ændrer aldrig, hvad profilen må. */
Object.assign(ICONS, {
  home: "M3 11l9-8 9 8 M5 10v10h5v-6h4v6h5V10",
  back: "M10 6l-6 6 6 6 M4 12h16",
  star: "M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.5 6.6 19.5l1.2-6L3.3 9.3l6.1-.7z",
  stop: "M7 7h10v10H7z",
});
const styleOf = () => (S.profile && S.profile.style) || "";
const isLeg = () => styleOf() === "leg";
/* tekst efter stil: t({leg:"…", studio:"…", pro:"…", d:"standard"}) */
const t = (m) => (m[styleOf()] !== undefined ? m[styleOf()] : m.d);
const svgIcon = (name, size = 28) => { const s = iconSvg(name); const v = s.querySelector("svg"); v.setAttribute("width", size); v.setAttribute("height", size); return s; };

/* ---------- stilen følger profilen ---------- */
function applyStyleUi() {
  const admin = /^#\/admin/.test(location.hash);
  /* voksenområdet har altid det almindelige udseende */
  if (S.profile && !admin) window.studioStyle.use(styleOf()); else if (admin) document.documentElement.removeAttribute("data-age"); else window.studioStyle.clear();
  const leg = isLeg() && !admin, on = !!S.profile;
  document.querySelectorAll("[data-palette-toggle],[data-theme-toggle],#fs").forEach((b) => { if (leg) b.hidden = true; else if (b.id !== "fs") b.hidden = false; });
  const sb = document.getElementById("stylebtn"); if (sb) sb.hidden = !on;
  const al = document.getElementById("adminlink");
  if (al) al.textContent = leg ? "Voksen? Se indstillinger" : (S.admin ? "Admin (logget ind)" : "Admin");
  kbarUpdate();
}
function kbarUpdate() {
  const bar = document.getElementById("kbar"); if (!bar) return;
  const path = location.hash.replace(/^#/, "") || "/";
  const show = isLeg() && S.profile && !/^\/(home)?$/.test(path) && !/^\/admin/.test(path);
  bar.hidden = !show;
  if (show && !bar.firstChild) {
    bar.append(
      h("button", { type: "button", class: "primary", onclick: () => { location.hash = "#/home"; } }, svgIcon("home"), "Hjem"),
      h("button", { type: "button", onclick: () => { if (history.length > 1) history.back(); else location.hash = "#/home"; } }, svgIcon("back"), "Tilbage"));
  }
}
window.addEventListener("hashchange", () => { applyStyleUi(); });

/* ---------- vælg stil, accent og Ro ---------- */
const ACCENTS = { studio: [["violet", "Violet"], ["mint", "Mynte"], ["pink", "Pink"], ["sun", "Sol"]],
  pro: [["gold", "Guld"], ["teal", "Turkis"], ["rose", "Rosa"], ["lime", "Lime"], ["blue", "Blå"], ["amber", "Rav"]] };
function styleDialog() {
  const cur = styleOf();
  const box = h("div");
  async function choose(s) {
    try { const p = await api("/my/style", { method: "POST", json: { style: s } }); S.profile = { ...S.profile, ...p }; window.studioStyle.accent(""); applyStyleUi(); renderTop(); toast(s ? "Udseendet er skiftet" : "Udseendet er sat tilbage"); draw(); }
    catch (e) { toast(friendly(e), true); }
  }
  const opt = (s, name, text) => h("button", { type: "button", "aria-pressed": String(styleOf() === s), onclick: () => choose(s) }, h("b", { text: name }), h("small", { text }));
  function draw() {
    const s = styleOf(), ac = ACCENTS[s];
    box.replaceChildren(
      h("div", { class: "stylepick" }, opt("leg", "Leg", "Stort og enkelt"), opt("studio", "Studio", "Mørkt, med din farve"), opt("pro", "Pro", "Rolig og med flere værktøjer"), opt("", "Klassisk", "Studiets eget udseende")),
      ac ? h("div", {}, h("p", { class: "muted", text: "Din farve" }), h("div", { class: "accents" }, ac.map(([id, nm]) => h("button", { type: "button", class: "sw-" + id, "aria-label": nm, "aria-pressed": String(window.studioStyle.accentOf() === id), onclick: () => { window.studioStyle.accent(id); draw(); } })))) : null,
      h("div", { class: "row", style: "margin-top:18px" }, h("button", { type: "button", "aria-pressed": String(window.studioStyle.isCalm()), onclick: () => { window.studioStyle.calm(!window.studioStyle.isCalm()); draw(); } }, window.studioStyle.isCalm() ? "Ro er slået til" : "Ro: ingen bevægelse")));
  }
  draw();
  const d = h("dialog", {}, h("h2", { text: "Udseende" }), h("p", { class: "muted", text: "Du kan skifte, når du vil. Det ændrer kun udseendet." }), box, h("div", { class: "row end", style: "margin-top:18px" }, h("button", { class: "primary", onclick: () => d.close() }, "Færdig")));
  d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
}
document.getElementById("stylebtn").addEventListener("click", styleDialog);

/* ---------- mikrofon forklaret, før browseren spørger ---------- */
function micNote() {
  return h("div", { class: "micnote", role: "note" }, svgIcon("mic", 32), h("p", { text: t({ leg: "Appen skal høre dig, når du optager. Den gemmer kun det, du vælger at gemme.", d: "Studiet skal bruge mikrofonen, når du optager. Det gemmer kun det, du selv vælger at gemme." }) }));
}
/* synlig optageindikator: rød prik og tekst */
function recIndicator() { return h("span", { class: "recdot", role: "status" }, ""); }
function recOn(el) { el.className = "recdot on"; el.textContent = "Optager"; }
function recOff(el) { el.className = "recdot"; el.textContent = ""; }

/* ---------- belønninger: for at gøre noget, aldrig for at vende tilbage ---------- */
function rewardOnce(key, legText, otherText) {
  if (!S.profile || styleOf() === "pro") return null;
  const k = `reward_${S.profile.id}_${key}`;
  if (LS.get(k, false)) return null;
  LS.set(k, true);
  return h("div", { class: "kreward", role: "status" }, svgIcon("star", 44), h("span", { text: isLeg() ? legText : otherText }));
}
/* Studio: et synligt mål. Leg og Pro viser ikke tal. */
function goalNode(count) {
  if (styleOf() !== "studio") return null;
  const goals = [1, 3, 5, 10, 20, 50], g = goals.find((x) => x > count) || count;
  return h("div", { class: "goal" }, h("p", { text: `Mål: ${g} ${g === 1 ? "sang" : "sange"}. Du har ${count}.` }), h("div", { class: "bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": g, "aria-valuenow": Math.min(count, g) }, h("i", { style: `width:${Math.min(100, Math.round((count / g) * 100))}%` })));
}
