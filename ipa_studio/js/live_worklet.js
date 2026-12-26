/**
 * Gerçek zamanlı etkileşimli ses yolu ve IPA formant sentezi için AudioWorkletProcessor.
 * Pink Trombone tarzı canlı larenks/farenks/dil/dudak/velum sürükleme desteği sağlar.
 */

class LiveResonator {
  constructor(sr) {
    this.sr = sr;
    this.a = 1;
    this.b = 0;
    this.c = 0;
    this.y1 = 0;
    this.y2 = 0;
  }
  set(freq, bw) {
    const f = Math.max(40, Math.min(this.sr * 0.45, freq));
    const w = Math.max(25, Math.min(3500, bw));
    const r = Math.exp((-Math.PI * w) / this.sr);
    this.c = -(r * r);
    this.b = 2 * r * Math.cos((2 * Math.PI * f) / this.sr);
    this.a = 1 - this.b - this.c;
  }
  process(x) {
    const y = this.a * x + this.b * this.y1 + this.c * this.y2;
    this.y2 = this.y1;
    this.y1 = y;
    return y;
  }
}

class LiveVocalProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.active = false;
    this.env = 0;
    this.phase = 0;
    this.prevGlot = 0;
    this.tiltState = 0;
    this.dcX = 0;
    this.dcY = 0;
    this.rng = 135792468;

    this.target = {
      f0: 215,
      f: [500, 1500, 2500, 3500, 4400],
      b: [80, 115, 175, 240, 320],
      velum: 0,
      breathiness: 0.14,
      tenseness: 0.52,
      tilt: 0.35,
      voicingGain: 1.0,
      frication: 0,
      fricFreq: 2500,
      fricBw: 1500,
    };
    this.curF = [...this.target.f];
    this.curB = [...this.target.b];
    this.curF0 = this.target.f0;

    this.res = [0, 1, 2, 3, 4].map(() => new LiveResonator(sampleRate));
    this.nasal = new LiveResonator(sampleRate);
    this.fricRes = new LiveResonator(sampleRate);

    this.port.onmessage = (e) => {
      const d = e.data || {};
      if (typeof d.active === "boolean") this.active = d.active;
      if (typeof d.f0 === "number") this.target.f0 = d.f0;
      if (Array.isArray(d.f) && d.f.length === 5) this.target.f = d.f;
      if (Array.isArray(d.b) && d.b.length === 5) this.target.b = d.b;
      if (typeof d.velum === "number") this.target.velum = d.velum;
      if (typeof d.breathiness === "number") this.target.breathiness = d.breathiness;
      if (typeof d.tenseness === "number") this.target.tenseness = d.tenseness;
      if (typeof d.tilt === "number") this.target.tilt = d.tilt;
      if (typeof d.voicingGain === "number") this.target.voicingGain = d.voicingGain;
      if (typeof d.frication === "number") this.target.frication = d.frication;
      if (typeof d.fricFreq === "number") this.target.fricFreq = d.fricFreq;
      if (typeof d.fricBw === "number") this.target.fricBw = d.fricBw;
    };
  }

  _noise() {
    this.rng ^= this.rng << 13;
    this.rng ^= this.rng >>> 17;
    this.rng ^= this.rng << 5;
    return ((this.rng >>> 0) / 2147483648.0) - 1.0;
  }

  process(_inputs, outputs) {
    const out = outputs[0][0];
    if (!out) return true;

    const tg = this.target;
    const oq = Math.max(0.32, Math.min(0.78, 0.76 - 0.36 * tg.tenseness));
    const tc = Math.max(0.05, Math.min(0.85, 0.15 + 0.65 * tg.tilt));

    this.curF0 += (tg.f0 - this.curF0) * 0.25;
    for (let k = 0; k < 5; k++) {
      this.curF[k] += (tg.f[k] - this.curF[k]) * 0.25;
      this.curB[k] += (tg.b[k] - this.curB[k]) * 0.25;
      this.res[k].set(this.curF[k], this.curB[k]);
    }
    this.nasal.set(275, 110);
    this.fricRes.set(tg.fricFreq, tg.fricBw);

    const envTarget = this.active ? 1.0 : 0.0;
    const envStep = this.active ? 0.004 : 0.0025;

    for (let i = 0; i < out.length; i++) {
      this.env += (envTarget - this.env) * envStep;
      if (this.env < 1e-4 && !this.active) {
        out[i] = 0;
        continue;
      }

      this.phase += this.curF0 / sampleRate;
      if (this.phase >= 1) this.phase -= 1;

      let pulse = 0;
      if (this.phase < oq) {
        pulse = 0.5 * (1 - Math.cos(Math.PI * (this.phase / oq)));
      } else if (this.phase < oq + 0.16) {
        pulse = Math.cos(0.5 * Math.PI * ((this.phase - oq) / 0.16));
      }

      const deriv = pulse - this.prevGlot;
      this.prevGlot = pulse;
      this.tiltState = tc * this.tiltState + (1 - tc) * (deriv * 2.1 + pulse * 0.65);

      const n = this._noise();
      let x = (this.tiltState * tg.voicingGain + n * tg.breathiness * 0.45) * this.env;
      if (tg.velum > 0.04) {
        x = x * (1 - tg.velum * 0.5) + this.nasal.process(x) * tg.velum * 0.85;
      }
      for (let k = 0; k < 5; k++) x = this.res[k].process(x);
      if (tg.frication > 0.02) {
        x += this.fricRes.process(n * tg.frication * 0.42 * this.env);
      }

      const dc = x - this.dcX + 0.995 * this.dcY;
      this.dcX = x;
      this.dcY = dc;
      out[i] = Math.tanh(dc * 1.1) * 0.58;
    }
    return true;
  }
}

registerProcessor("live-vocal-processor", LiveVocalProcessor);
