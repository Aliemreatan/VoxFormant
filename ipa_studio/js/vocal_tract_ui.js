/**
 * 3 Etkileşimli HTML5 Canvas Bileşeni:
 * 1) Sagittal Ses Yolu (Pink Trombone + BioniChaos tarzı) — larenks, farenks, dil, dudak, velum
 * 2) Ters Eksenli F2 × F1 Ünlü Dörtgeni (react-klatt tarzı)
 * 3) Canlı Klatt Transfer Fonksiyonu + Harmonik Spektrum (F1–F5 tepe etiketli)
 */

import { PHONEMES } from "./turkish_ipa.js";

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function getColors() {
  const cs = getComputedStyle(document.documentElement);
  return {
    bg: cs.getPropertyValue("--surface-2").trim() || "#1a2433",
    border: cs.getPropertyValue("--border").trim() || "#273449",
    text: cs.getPropertyValue("--text").trim() || "#e8eef6",
    muted: cs.getPropertyValue("--muted").trim() || "#93a4bd",
    accent: cs.getPropertyValue("--accent").trim() || "#2dd4bf",
    accent2: cs.getPropertyValue("--accent-2").trim() || "#38bdf8",
  };
}

export class VocalTractUI {
  constructor({ tractCanvas, vowelCanvas, spectrumCanvas, onAnatomyDrag, onVowelDrag }) {
    this.tractCanvas = tractCanvas;
    this.vowelCanvas = vowelCanvas;
    this.spectrumCanvas = spectrumCanvas;
    this.onAnatomyDrag = onAnatomyDrag;
    this.onVowelDrag = onVowelDrag;
    this.activeDrag = null;
    this.vowelDrag = false;
    this.lastState = null;

    this._bindEvents();
  }

  _bindEvents() {
    const tc = this.tractCanvas;
    const toLocal = (canvas, ev) => {
      const r = canvas.getBoundingClientRect();
      return {
        x: ((ev.clientX - r.left) / r.width) * canvas.width,
        y: ((ev.clientY - r.top) / r.height) * canvas.height,
      };
    };

    tc.addEventListener("pointerdown", (ev) => {
      tc.setPointerCapture(ev.pointerId);
      const p = toLocal(tc, ev);
      if (p.x > 370 && p.y < 165) this.activeDrag = "velum";
      else if (p.y > 275 && p.x > 250 && p.x < 430) this.activeDrag = "larynx";
      else if (p.x < 145 && p.y > 140 && p.y < 290) this.activeDrag = "lips";
      else this.activeDrag = "tongue";
      this._handleTractPoint(p, true);
    });
    tc.addEventListener("pointermove", (ev) => {
      if (!this.activeDrag) return;
      this._handleTractPoint(toLocal(tc, ev), true);
    });
    const endTract = () => {
      if (!this.activeDrag) return;
      this.activeDrag = null;
      if (this.onAnatomyDrag) this.onAnatomyDrag({ dragging: false });
    };
    tc.addEventListener("pointerup", endTract);
    tc.addEventListener("pointercancel", endTract);

    const vc = this.vowelCanvas;
    vc.addEventListener("pointerdown", (ev) => {
      vc.setPointerCapture(ev.pointerId);
      this.vowelDrag = true;
      this._handleVowelPoint(toLocal(vc, ev), true);
    });
    vc.addEventListener("pointermove", (ev) => {
      if (!this.vowelDrag) return;
      this._handleVowelPoint(toLocal(vc, ev), true);
    });
    const endVowel = () => {
      if (!this.vowelDrag) return;
      this.vowelDrag = false;
      if (this.onVowelDrag) this.onVowelDrag({ dragging: false });
    };
    vc.addEventListener("pointerup", endVowel);
    vc.addEventListener("pointercancel", endVowel);
  }

  _handleTractPoint(p, dragging) {
    if (!this.onAnatomyDrag) return;
    if (this.activeDrag === "tongue") {
      // Ağız bölgesi: x [165..405] -> ön/arka [+1..-1], y [125..275] -> yüksek/alçak [+1..-1]
      const tongueF = clamp(1 - ((p.x - 165) / 240) * 2, -1, 1);
      const tongueH = clamp(1 - ((p.y - 125) / 150) * 2, -1, 1);
      this.onAnatomyDrag({ dragging, zone: "tongue", tongueF, tongueH });
    } else if (this.activeDrag === "velum") {
      const velum = clamp((160 - p.y) / 90, 0, 1);
      this.onAnatomyDrag({ dragging, zone: "velum", velum });
    } else if (this.activeDrag === "larynx") {
      const larynxHeight = clamp(1 - ((p.y - 280) / 85) * 2, -1, 1);
      const pharynx = clamp(((p.x - 340) / 85), -1, 1);
      this.onAnatomyDrag({ dragging, zone: "larynx", larynxHeight, pharynx });
    } else if (this.activeDrag === "lips") {
      const lips = clamp((145 - p.x) / 90, -1, 1);
      const jaw = clamp((p.y - 170) / 110, -1, 1);
      this.onAnatomyDrag({ dragging, zone: "lips", lips, jaw });
    }
  }

  _handleVowelPoint(p, dragging) {
    if (!this.onVowelDrag) return;
    const padL = 44, padR = 14, padT = 18, padB = 30;
    const w = this.vowelCanvas.width - padL - padR;
    const h = this.vowelCanvas.height - padT - padB;
    const f2 = clamp(3250 - ((p.x - padL) / w) * (3250 - 500), 520, 3250);
    const f1 = clamp(150 + ((p.y - padT) / h) * (1100 - 150), 150, 1100);
    this.onVowelDrag({ dragging, f1, f2 });
  }

  render(state) {
    this.lastState = state;
    this._drawTract(state);
    this._drawVowelSpace(state);
    this._drawSpectrum(state);
  }

  _drawTract({ anatomy, params, eff, symbol }) {
    const c = this.tractCanvas;
    const ctx = c.getContext("2d");
    const col = getColors();
    ctx.clearRect(0, 0, c.width, c.height);

    // Arka plan ızgarası
    ctx.strokeStyle = col.border;
    ctx.lineWidth = 1;
    ctx.globalAlpha = 0.45;
    for (let x = 40; x < c.width; x += 40) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, c.height); ctx.stroke();
    }
    for (let y = 40; y < c.height; y += 40) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(c.width, y); ctx.stroke();
    }
    ctx.globalAlpha = 1;

    const larynxShift = -Number(params.larynxHeight || 0) * 24;
    const pharynxNarrow = Number(params.pharynx || 0) * 22;
    const jawDrop = Number(anatomy.jaw ?? 0.3) * 26 + Number(params.jaw || 0) * 14;
    const lipsRound = Number(anatomy.lips ?? 0) * 16 + Number(params.lips || 0) * 14;
    const velumOpen = clamp(eff.velum, 0, 1);

    // Burun boşluğu (Nasal cavity)
    ctx.save();
    ctx.fillStyle = `rgba(56, 189, 248, ${0.12 + velumOpen * 0.42})`;
    ctx.strokeStyle = velumOpen > 0.15 ? col.accent2 : col.border;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(118, 128);
    ctx.quadraticCurveTo(215, 36, 365, 58);
    ctx.quadraticCurveTo(445, 76, 455, 165);
    ctx.lineTo(400, 165);
    ctx.quadraticCurveTo(370, 118, 285, 118);
    ctx.quadraticCurveTo(190, 118, 126, 152);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Damak / üst çene konturu
    ctx.strokeStyle = col.text;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(118, 156);
    ctx.quadraticCurveTo(195, 112, 315, 118);
    ctx.quadraticCurveTo(368, 124, 398, 148 + velumOpen * 26); // Velum hareketli uç
    ctx.stroke();

    // Farenks arka duvarı (daralır / genişler)
    const phBackX = 456 - pharynxNarrow;
    ctx.beginPath();
    ctx.moveTo(455, 165);
    ctx.quadraticCurveTo(phBackX, 240, 428, 326 + larynxShift * 0.4);
    ctx.stroke();

    // Farenks ön duvarı & Larenks kutusu
    const larY = 308 + larynxShift;
    ctx.beginPath();
    ctx.moveTo(352, 260 + jawDrop * 0.3);
    ctx.quadraticCurveTo(360 + pharynxNarrow * 0.4, 285, 364, larY + 34);
    ctx.stroke();

    // Larenks vurgusu + ses telleri
    ctx.fillStyle = "rgba(45, 212, 191, 0.25)";
    ctx.strokeStyle = col.accent;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.roundRect(354, larY, 82, 36, 10);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = col.text;
    ctx.font = "600 11px monospace";
    ctx.textAlign = "center";
    ctx.fillText(`LARENKS (${Math.round(params.f0)} Hz)`, 395, larY + 22);

    // Alt çene & dudak
    const mouthOpen = clamp(24 + jawDrop, 8, 72);
    const lipOut = clamp(lipsRound, -14, 28);
    ctx.strokeStyle = col.text;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(118 - lipOut * 0.6, 156);
    ctx.lineTo(106 - lipOut, 162);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(106 - lipOut, 162 + mouthOpen);
    ctx.lineTo(128, 178 + mouthOpen);
    ctx.quadraticCurveTo(215, 282 + jawDrop * 0.3, 352, 266 + jawDrop * 0.3);
    ctx.stroke();

    // Dil gövdesi
    const tx = 285 - clamp(anatomy.tongueF + Number(params.tongueFront || 0), -1.1, 1.1) * 95;
    const ty = 205 - clamp(anatomy.tongueH + Number(params.tongueHeight || 0), -1.1, 1.1) * 62 + jawDrop * 0.2;
    ctx.fillStyle = "rgba(244, 114, 182, 0.38)";
    ctx.strokeStyle = "#f472b6";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(155, 224 + mouthOpen * 0.45);
    ctx.quadraticCurveTo(tx - 58, ty + 18, tx, ty);
    ctx.quadraticCurveTo(tx + 72, ty + 2, 362, 245 + jawDrop * 0.25);
    ctx.lineTo(352, 268 + jawDrop * 0.3);
    ctx.quadraticCurveTo(225, 282 + jawDrop * 0.3, 145, 242 + mouthOpen * 0.45);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Ağız boşluğuna bindirilmiş Türkçe ünlü çapaları (BioniChaos tarzı)
    const anchors = [
      ["i", 195, 146], ["y", 225, 166], ["e", 215, 200], ["œ", 248, 210],
      ["ɯ", 330, 152], ["u", 365, 166], ["o", 358, 208], ["a", 285, 250],
    ];
    ctx.font = "600 13px sans-serif";
    for (const [sym, ax, ay] of anchors) {
      ctx.fillStyle = sym === symbol ? col.accent : col.muted;
      ctx.fillText(sym, ax, ay);
    }

    // Sürüklenebilir dil tutamacı
    ctx.fillStyle = col.accent;
    ctx.beginPath();
    ctx.arc(tx, ty, 9, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#06131a";
    ctx.lineWidth = 2;
    ctx.stroke();

    // Bölge etiketleri
    ctx.fillStyle = col.muted;
    ctx.font = "600 11px monospace";
    ctx.textAlign = "left";
    ctx.fillText("DUDAK", 16, 178 + mouthOpen * 0.5);
    ctx.fillText(`VELUM ${Math.round(velumOpen * 100)}%`, 418, 92);
    ctx.fillText("FARENKS", 468, 232);
    ctx.fillText("BURUN", 240, 72);
    ctx.restore();
  }

  _drawVowelSpace({ eff, symbol }) {
    const c = this.vowelCanvas;
    const ctx = c.getContext("2d");
    const col = getColors();
    ctx.clearRect(0, 0, c.width, c.height);

    const padL = 44, padR = 14, padT = 18, padB = 30;
    const w = c.width - padL - padR;
    const h = c.height - padT - padB;
    const xOf = (f2) => padL + ((3250 - f2) / (3250 - 500)) * w;
    const yOf = (f1) => padT + ((f1 - 150) / (1100 - 150)) * h;

    // İmkansız bölge: F1 > F2
    ctx.fillStyle = "rgba(239, 68, 68, 0.12)";
    ctx.beginPath();
    ctx.moveTo(xOf(1100), yOf(1100));
    ctx.lineTo(xOf(500), yOf(1100));
    ctx.lineTo(xOf(500), yOf(500));
    ctx.closePath();
    ctx.fill();

    // Eksenler
    ctx.strokeStyle = col.border;
    ctx.lineWidth = 1;
    ctx.strokeRect(padL, padT, w, h);
    ctx.fillStyle = col.muted;
    ctx.font = "10px monospace";
    ctx.textAlign = "center";
    for (const f2 of [3000, 2200, 1400, 600]) {
      const x = xOf(f2);
      ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, padT + h); ctx.stroke();
      ctx.fillText(String(f2), x, padT + h + 13);
    }
    ctx.fillText("F2 (Hz) — ters eksen →", padL + w / 2, c.height - 4);
    ctx.textAlign = "right";
    for (const f1 of [250, 500, 750, 1000]) {
      const y = yOf(f1);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + w, y); ctx.stroke();
      ctx.fillText(String(f1), padL - 5, y + 3);
    }

    // Türkçe ünlü dörtgeni çapaları
    const trVowels = ["i", "y", "e", "œ", "ɯ", "u", "o", "a"];
    ctx.textAlign = "center";
    ctx.font = "600 12px sans-serif";
    for (const sym of trVowels) {
      const p = PHONEMES[sym];
      const vx = xOf(p.f[1]);
      const vy = yOf(p.f[0]);
      ctx.fillStyle = sym === symbol ? col.accent : "rgba(147,164,189,0.55)";
      ctx.beginPath(); ctx.arc(vx, vy, 3.5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = sym === symbol ? col.accent : col.muted;
      ctx.fillText(sym, vx, vy - 7);
    }

    // Aktif efektif nokta
    const px = clamp(xOf(eff.f[1]), padL, padL + w);
    const py = clamp(yOf(eff.f[0]), padT, padT + h);
    ctx.fillStyle = col.accent2;
    ctx.beginPath(); ctx.arc(px, py, 7, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  _drawSpectrum({ eff, params }) {
    const c = this.spectrumCanvas;
    const ctx = c.getContext("2d");
    const col = getColors();
    ctx.clearRect(0, 0, c.width, c.height);

    const padL = 12, padR = 12, padT = 18, padB = 26;
    const w = c.width - padL - padR;
    const h = c.height - padT - padB;
    const maxHz = 5200;

    // Harmonik çubuklar (F0 katları)
    const f0 = Math.max(60, Number(params.f0 || 215));
    const evalGainDb = (freq) => {
      let db = 0;
      for (let k = 0; k < 5; k++) {
        const fc = eff.f[k];
        const bw = eff.b[k];
        const d = (freq - fc) / Math.max(30, bw * 0.5);
        db += 10 * Math.log10(1 + 1 / (d * d + 0.06)) * (k < 3 ? 0.9 : 0.45);
      }
      // Spektral eğim
      db -= (freq / maxHz) * (6 + Number(params.spectralTilt || 0.35) * 14);
      return db;
    };

    const yOfDb = (db) => {
      const norm = clamp((db + 18) / 48, 0, 1);
      return padT + h - norm * h;
    };

    ctx.strokeStyle = "rgba(45, 212, 191, 0.32)";
    ctx.lineWidth = 1.5;
    for (let f = f0; f < maxHz; f += f0) {
      const x = padL + (f / maxHz) * w;
      const y = yOfDb(evalGainDb(f));
      ctx.beginPath(); ctx.moveTo(x, padT + h); ctx.lineTo(x, y); ctx.stroke();
    }

    // Formant zarf eğrisi
    ctx.strokeStyle = col.accent2;
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    for (let i = 0; i <= 140; i++) {
      const f = (i / 140) * maxHz;
      const x = padL + (f / maxHz) * w;
      const y = yOfDb(evalGainDb(f));
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // F1–F5 tepe işaretleri
    ctx.fillStyle = col.accent;
    ctx.font = "600 10px monospace";
    ctx.textAlign = "center";
    for (let k = 0; k < 5; k++) {
      const f = eff.f[k];
      if (f > maxHz) continue;
      const x = padL + (f / maxHz) * w;
      const y = yOfDb(evalGainDb(f));
      ctx.beginPath(); ctx.arc(x, y, 3.2, 0, Math.PI * 2); ctx.fill();
      ctx.fillText(`F${k + 1}`, x, Math.max(12, y - 7));
    }

    // Alt eksen
    ctx.strokeStyle = col.border;
    ctx.beginPath(); ctx.moveTo(padL, padT + h); ctx.lineTo(padL + w, padT + h); ctx.stroke();
    ctx.fillStyle = col.muted;
    for (const khz of [1, 2, 3, 4, 5]) {
      ctx.fillText(`${khz}k`, padL + ((khz * 1000) / maxHz) * w, c.height - 8);
    }
  }
}
