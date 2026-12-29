/* © SAEM – se LICENSE-DESIGN.md. Lydbehandling til Pad-studiet. Alt kører i browseren på Float32Array (mono).
   Effekterne er enkle og lavet til at lyde tydeligt på korte lyde: vibrato, robot, rum, bit-lyd, ekko, op, ned, sav. */
const PadsFx = (() => {
  const FX = [
    { id: "vibrato", name: "Vibrato", icon: "M2 12c3-8 6-8 9 0s6 8 9 0" },
    { id: "robot", name: "Robot", icon: "M2 12h3l1.5-4 3 8 3-8 3 8 1.5-4h5" },
    { id: "rum", name: "Rum", icon: "M12 2v6M12 16v6M2 12h6M16 12h6M5 5l4 4M15 15l4 4M19 5l-4 4M9 15l-4 4" },
    { id: "bit", name: "Bit-lyd", icon: "M2 18v-6h4V6h4v8h4V9h4v6h4" },
    { id: "ekko", name: "Ekko", icon: "M4 18c0-8 5-13 14-13M4 18c0-5 3-8 8-8M4 18c0-2 1-3 3-3" },
    { id: "op", name: "Op", icon: "M6 14l6-6 6 6M6 20l6-6 6 6" },
    { id: "ned", name: "Ned", icon: "M6 4l6 6 6-6M6 10l6 6 6-6" },
    { id: "sav", name: "Sav", icon: "M2 18L10 6v12L22 6" },
  ];

  const peak = (x) => { let p = 0; for (let i = 0; i < x.length; i++) { const a = Math.abs(x[i]); if (a > p) p = a; } return p; };
  function normalize(x, target = 0.9) { const p = peak(x); if (p < 1e-6) return x; const g = target / p, y = new Float32Array(x.length); for (let i = 0; i < x.length; i++) y[i] = x[i] * g; return y; }
  function reverse(x) { const y = new Float32Array(x.length); for (let i = 0; i < x.length; i++) y[i] = x[x.length - 1 - i]; return y; }
  function trim(x, a, b) { return x.slice(Math.max(0, a), Math.max(a, Math.min(x.length, b))); }
  function fadeOut(x, sr, sec = 0.15) { const y = x.slice(), n = Math.min(y.length, Math.round(sec * sr)); for (let i = 0; i < n; i++) y[y.length - 1 - i] *= i / n; return y; }
  function fadeIn(x, sr, sec = 0.1) { const y = x.slice(), n = Math.min(y.length, Math.round(sec * sr)); for (let i = 0; i < n; i++) y[i] *= i / n; return y; }
  /* fjern stilhed i starten, men behold et lille tryk før lyden */
  function trimSilence(x, sr, thr = 0.02) { let s = 0; while (s < x.length && Math.abs(x[s]) < thr) s++; s = Math.max(0, s - Math.round(0.01 * sr)); let e = x.length; while (e > s && Math.abs(x[e - 1]) < thr * 0.5) e--; return x.slice(s, Math.min(x.length, e + Math.round(0.05 * sr))); }

  function resample(x, ratio) { // ratio > 1: kortere og højere
    const n = Math.max(1, Math.floor(x.length / ratio)), y = new Float32Array(n);
    for (let i = 0; i < n; i++) { const p = i * ratio, k = Math.floor(p), f = p - k; y[i] = (x[k] || 0) * (1 - f) + (x[k + 1] || 0) * f; }
    return y;
  }
  function pad(x, extra) { const y = new Float32Array(x.length + extra); y.set(x); return y; }

  function vibrato(x, sr) {
    const y = new Float32Array(x.length), depth = 0.0035 * sr, base = depth + 1;
    for (let i = 0; i < x.length; i++) {
      const d = base + depth * Math.sin((2 * Math.PI * 6 * i) / sr), p = i - d, k = Math.floor(p), f = p - k;
      y[i] = p < 0 ? 0 : (x[k] || 0) * (1 - f) + (x[k + 1] || 0) * f;
    }
    return y;
  }
  function robot(x, sr) {
    const y = new Float32Array(x.length);
    for (let i = 0; i < x.length; i++) y[i] = x[i] * Math.sign(Math.sin((2 * Math.PI * 62 * i) / sr)) * 0.9 + x[i] * 0.15;
    return y;
  }
  function rum(x, sr) {
    const tail = Math.round(1.3 * sr), src = pad(x, tail), n = src.length, out = new Float32Array(n);
    for (const [ms, g] of [[29.7, 0.8], [37.1, 0.78], [41.1, 0.77], [43.7, 0.76]]) {
      const d = Math.round((ms / 1000) * sr), buf = new Float32Array(n);
      for (let i = 0; i < n; i++) { buf[i] = src[i] + (i >= d ? buf[i - d] * g : 0); out[i] += buf[i] * 0.25; }
    }
    for (const [ms, g] of [[5, 0.7], [1.7, 0.7]]) {
      const d = Math.round((ms / 1000) * sr), prev = out.slice();
      for (let i = 0; i < n; i++) out[i] = -g * prev[i] + (i >= d ? prev[i - d] + g * out[i - d] : 0);
    }
    const y = new Float32Array(n);
    for (let i = 0; i < n; i++) y[i] = src[i] * 0.7 + out[i] * 0.6;
    return y;
  }
  function bit(x, sr) {
    const y = new Float32Array(x.length), hold = 6, lv = 24;
    let last = 0;
    for (let i = 0; i < x.length; i++) { if (i % hold === 0) last = Math.round(x[i] * lv) / lv; y[i] = last; }
    return y;
  }
  function ekko(x, sr) {
    const d = Math.round(0.26 * sr), n = x.length + Math.round(1.6 * sr), y = new Float32Array(n);
    y.set(x);
    for (let i = d; i < n; i++) y[i] += y[i - d] * 0.45;
    return y;
  }
  const op = (x) => resample(x, Math.pow(2, 5 / 12));
  const ned = (x) => resample(x, Math.pow(2, -5 / 12));
  function sav(x) { const y = new Float32Array(x.length); for (let i = 0; i < x.length; i++) y[i] = Math.tanh(9 * x[i]) * 0.55; return y; }

  const FNS = { vibrato, robot, rum, bit, ekko, op, ned, sav };
  function apply(id, x, sr) {
    const f = FNS[id];
    if (!f) return x;
    return normalize(f(x, sr), 0.9);
  }

  function encodeWav(channels, sr) {
    const nch = channels.length, n = channels[0].length, buf = new ArrayBuffer(44 + n * nch * 2), v = new DataView(buf);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + n * nch * 2, true); w(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, nch, true);
    v.setUint32(24, sr, true); v.setUint32(28, sr * nch * 2, true); v.setUint16(32, nch * 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, n * nch * 2, true);
    let o = 44;
    for (let i = 0; i < n; i++) for (let c = 0; c < nch; c++) { const s = Math.max(-1, Math.min(1, channels[c][i])); v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true); o += 2; }
    return new Blob([buf], { type: "audio/wav" });
  }
  /* toppe til små billeder af lyden */
  function peaks(x, n = 64) {
    const out = new Float32Array(n), step = Math.max(1, Math.floor(x.length / n));
    for (let i = 0; i < n; i++) { let m = 0; for (let j = i * step; j < Math.min(x.length, (i + 1) * step); j++) { const a = Math.abs(x[j]); if (a > m) m = a; } out[i] = m; }
    return out;
  }
  return { FX, apply, normalize, reverse, trim, fadeIn, fadeOut, trimSilence, encodeWav, peaks, peak };
})();
if (typeof module !== "undefined") module.exports = PadsFx;
