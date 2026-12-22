/* KB// wake word audio tap (AudioWorklet): mic -> 16 kHz, int16-scale, 1280-sample chunks. Loaded by wake_local.js. */
class KBWakeTap extends AudioWorkletProcessor {
  constructor(o) {
    super();
    this.ratio = sampleRate / 16000; this.acc = []; this.pos = 0;
    this.buf = new Float32Array(1280); this.n = 0;
    // DC blocker: after a call a browser can hand back a stream with a large DC offset (read as a
    // near-full-scale "pegged" mic, unusable for detection). Remove the offset before scaling.
    this.dcX = 0; this.dcY = 0; this.dcR = 0.995;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    // Box-filter downsample to 16 kHz, scaled to int16 range as openWakeWord expects.
    for (let i = 0; i < ch.length; i++) {
      const x = ch[i];
      const y = x - this.dcX + this.dcR * this.dcY;
      this.dcX = x; this.dcY = y;
      this.acc.push(y);
      this.pos += 1;
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio;
        let s = 0; for (const v of this.acc) s += v;
        this.buf[this.n++] = Math.max(-1, Math.min(1, s / this.acc.length)) * 32767;
        this.acc = [];
        if (this.n === 1280) { this.port.postMessage(this.buf); this.buf = new Float32Array(1280); this.n = 0; }
      }
    }
    return true;
  }
}
registerProcessor("kb-wake-tap", KBWakeTap);
