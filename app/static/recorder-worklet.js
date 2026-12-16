/* Optager rå lyd (mono) uden effekter og sender den til siden i blokke. */
class Rec extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buf = new Float32Array(4096);
    this.n = 0;
    this.total = 0;
    this.lvl = 0;
    this.tick = 0;
    this.on = true;
    this.port.onmessage = (e) => {
      if (e.data.mark) this.port.postMessage({ mark: e.data.mark, at: this.total });
      if (e.data.stop) { this.flush(); this.on = false; this.port.postMessage({ done: true, total: this.total }); }
    };
  }
  flush() {
    if (this.n) {
      this.port.postMessage({ pcm: this.buf.slice(0, this.n) });
      this.n = 0;
    }
  }
  process(inputs) {
    if (!this.on) return false;
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    let peak = 0;
    for (let i = 0; i < ch.length; i++) {
      const v = ch[i];
      this.buf[this.n++] = v;
      const a = Math.abs(v);
      if (a > peak) peak = a;
      if (this.n === this.buf.length) this.flush();
    }
    this.total += ch.length;
    this.lvl = Math.max(peak, this.lvl * 0.9);
    if (++this.tick % 4 === 0) this.port.postMessage({ level: this.lvl });
    return true;
  }
}
registerProcessor("rec-worklet", Rec);
