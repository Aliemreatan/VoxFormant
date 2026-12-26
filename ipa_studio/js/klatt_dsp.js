/**
 * Saf JavaScript Klatt Kaskad+Paralel Formant Sentezleyici.
 * - Rosenberg-C glottal ses teli kaynağı (larenks)
 * - 5 kaskad rezonatör (F1–F5 / B1–B5)
 * - Ünlüye bağlı ünsüz lokus (koartikülasyon) & sınır geçişleri
 * - Yumuşak damak (velum) nazal kutup-sıfır çifti (ünsüz bazlı sıfır frekansı)
 * - Paralel sürtünme & patlayıcı gürültü dalı (ötümlü sürtünmede glottal modülasyon)
 * - Türkçe noktalama prozodisi (F0 declination, ? yükselme, ! vurgu)
 * - Chunked async sentez (uzun metinlerde tarayıcıyı kilitlemez)
 * - 16-bit PCM WAV kodlama + JSON / CSV akustik veri ihracı
 */

import { PHONEMES, tokenizeIpa } from "./turkish_ipa.js";

export const SAMPLE_RATE = 24000;
const FRAME_MS = 5;
const SAMPLES_PER_FRAME = Math.round((SAMPLE_RATE * FRAME_MS) / 1000);

export const DEFAULT_PRESETS = {
  kadin: {
    id: "kadin",
    name: "Kadın",
    desc: "Sıcak, net stüdyo kadın sesi",
    f0: 215,
    formantScale: 1.15,
    larynxHeight: 0.15,
    pharynx: 0.0,
    tongueHeight: 0.0,
    tongueFront: 0.0,
    jaw: 0.0,
    lips: 0.0,
    velum: 0.0,
    tenseness: 0.52,
    breathiness: 0.14,
    spectralTilt: 0.35,
    voicingGain: 1.0,
    vibrato: 0.14,
    rate: 1.0,
    bwScale: 1.0,
    f1Offset: 0,
    f2Offset: 0,
    f3Offset: 0,
    f4Offset: 0,
    f5Offset: 0,
  },
  erkek: {
    id: "erkek",
    name: "Erkek",
    desc: "Dengeli, doğal erkek sesi",
    f0: 112,
    formantScale: 0.96,
    larynxHeight: -0.15,
    pharynx: -0.10,
    tongueHeight: 0.0,
    tongueFront: 0.0,
    jaw: 0.0,
    lips: 0.0,
    velum: 0.0,
    tenseness: 0.65,
    breathiness: 0.07,
    spectralTilt: 0.22,
    voicingGain: 1.0,
    vibrato: 0.09,
    rate: 1.0,
    bwScale: 1.0,
    f1Offset: 0,
    f2Offset: 0,
    f3Offset: 0,
    f4Offset: 0,
    f5Offset: 0,
  },
  cocuk: {
    id: "cocuk",
    name: "Çocuk",
    desc: "Kısa ses yolu, tiz ve canlı çocuk sesi",
    f0: 315,
    formantScale: 1.38,
    larynxHeight: 0.35,
    pharynx: 0.15,
    tongueHeight: 0.0,
    tongueFront: 0.0,
    jaw: 0.0,
    lips: 0.0,
    velum: 0.0,
    tenseness: 0.48,
    breathiness: 0.16,
    spectralTilt: 0.40,
    voicingGain: 1.0,
    vibrato: 0.12,
    rate: 1.05,
    bwScale: 1.08,
    f1Offset: 0,
    f2Offset: 0,
    f3Offset: 0,
    f4Offset: 0,
    f5Offset: 0,
  },
  bas_erkek: {
    id: "bas_erkek",
    name: "Kalın Bas",
    desc: "Derin larenks, geniş farenks, kalın bas",
    f0: 84,
    formantScale: 0.88,
    larynxHeight: -0.35,
    pharynx: -0.25,
    tongueHeight: 0.0,
    tongueFront: 0.0,
    jaw: 0.0,
    lips: 0.0,
    velum: 0.0,
    tenseness: 0.72,
    breathiness: 0.05,
    spectralTilt: 0.18,
    voicingGain: 1.0,
    vibrato: 0.07,
    rate: 0.92,
    bwScale: 0.95,
    f1Offset: 0,
    f2Offset: 0,
    f3Offset: 0,
    f4Offset: 0,
    f5Offset: 0,
  },
  genc_kiz: {
    id: "genc_kiz",
    name: "Genç Kız",
    desc: "Aydınlık, ince ve enerjik genç kadın sesi",
    f0: 252,
    formantScale: 1.24,
    larynxHeight: 0.22,
    pharynx: 0.05,
    tongueHeight: 0.0,
    tongueFront: 0.0,
    jaw: 0.0,
    lips: 0.0,
    velum: 0.0,
    tenseness: 0.50,
    breathiness: 0.16,
    spectralTilt: 0.38,
    voicingGain: 1.0,
    vibrato: 0.14,
    rate: 1.04,
    bwScale: 1.02,
    f1Offset: 0,
    f2Offset: 0,
    f3Offset: 0,
    f4Offset: 0,
    f5Offset: 0,
  },
  fisilti: {
    id: "fisilti",
    name: "Fısıltı",
    desc: "Ses telsiz, bol nefesli fısıltı tonu",
    f0: 195,
    formantScale: 1.12,
    larynxHeight: 0.10,
    pharynx: 0.05,
    tongueHeight: 0.0,
    tongueFront: 0.0,
    jaw: 0.0,
    lips: 0.0,
    velum: 0.0,
    tenseness: 0.18,
    breathiness: 0.90,
    spectralTilt: 0.45,
    voicingGain: 0.06,
    vibrato: 0.0,
    rate: 0.90,
    bwScale: 1.25,
    f1Offset: 0,
    f2Offset: 0,
    f3Offset: 0,
    f4Offset: 0,
    f5Offset: 0,
  },
};

export const CONSONANT_META = {
  // Patlayıcılar (Plosives)
  p: { place: "labial", nasalZero: 1400, burstFreq: 1150, burstBw: 1400, votMs: 28 },
  b: { place: "labial", nasalZero: 1400, burstFreq: 1050, burstBw: 1200, votMs: 8 },
  t: { place: "alveolar", nasalZero: 1400, burstFreq: 3800, burstBw: 1700, votMs: 35 },
  d: { place: "alveolar", nasalZero: 1400, burstFreq: 3400, burstBw: 1500, votMs: 8 },
  k: { place: "velar", nasalZero: 1400, burstFreq: 1800, burstBw: 1200, votMs: 42 },
  ɡ: { place: "velar", nasalZero: 1400, burstFreq: 1700, burstBw: 1150, votMs: 8 },
  c: { place: "palatal", nasalZero: 1400, burstFreq: 2700, burstBw: 1450, votMs: 42 },
  ɟ: { place: "palatal", nasalZero: 1400, burstFreq: 2550, burstBw: 1350, votMs: 8 },
  q: { place: "uvular", nasalZero: 1400, burstFreq: 1350, burstBw: 1150, votMs: 38 },
  ʔ: { place: "glottal", nasalZero: 1400, burstFreq: 1200, burstBw: 1200, votMs: 8 },

  // Patlamalı-sürtünmeliler (Affricates)
  tʃ: { place: "palatal", nasalZero: 1400, burstFreq: 2900, burstBw: 1550, votMs: 30 },
  dʒ: { place: "palatal", nasalZero: 1400, burstFreq: 2700, burstBw: 1500, votMs: 10 },
  ts: { place: "alveolar", nasalZero: 1400, burstFreq: 5200, burstBw: 1800, votMs: 28 },
  dz: { place: "alveolar", nasalZero: 1400, burstFreq: 4900, burstBw: 1800, votMs: 10 },

  // Sürtünmeliler (Fricatives)
  f: { place: "labial", nasalZero: 1400, burstFreq: 4200, burstBw: 2600, votMs: 0 },
  v: { place: "labial", nasalZero: 1400, burstFreq: 3200, burstBw: 2200, votMs: 0 },
  s: { place: "alveolar", nasalZero: 1400, burstFreq: 5400, burstBw: 1900, votMs: 0 },
  z: { place: "alveolar", nasalZero: 1400, burstFreq: 5100, burstBw: 1900, votMs: 0 },
  ʃ: { place: "palatal", nasalZero: 1400, burstFreq: 2850, burstBw: 1500, votMs: 0 },
  ʒ: { place: "palatal", nasalZero: 1400, burstFreq: 2650, burstBw: 1450, votMs: 0 },
  h: { place: "glottal", nasalZero: 1400, burstFreq: 1650, burstBw: 2200, votMs: 0 },
  θ: { place: "alveolar", nasalZero: 1400, burstFreq: 4800, burstBw: 2500, votMs: 0 },
  ð: { place: "alveolar", nasalZero: 1400, burstFreq: 4100, burstBw: 2300, votMs: 0 },
  x: { place: "velar", nasalZero: 1400, burstFreq: 1850, burstBw: 1500, votMs: 0 },
  ç: { place: "palatal", nasalZero: 1400, burstFreq: 3350, burstBw: 1700, votMs: 0 },
  ʁ: { place: "uvular", nasalZero: 1400, burstFreq: 1450, burstBw: 1200, votMs: 0 },
  ɕ: { place: "palatal", nasalZero: 1400, burstFreq: 3550, burstBw: 1550, votMs: 0 },
  ʑ: { place: "palatal", nasalZero: 1400, burstFreq: 3350, burstBw: 1500, votMs: 0 },
  ʕ: { place: "pharyngeal", nasalZero: 1400, burstFreq: 1450, burstBw: 1300, votMs: 0 },
  ħ: { place: "pharyngeal", nasalZero: 1400, burstFreq: 1750, burstBw: 1800, votMs: 0 },

  // Genizliler (Nasals)
  m: { place: "labial", nasalZero: 950, burstFreq: 1000, burstBw: 800, votMs: 0 },
  n: { place: "alveolar", nasalZero: 1650, burstFreq: 1500, burstBw: 900, votMs: 0 },
  ŋ: { place: "velar", nasalZero: 2400, burstFreq: 1200, burstBw: 900, votMs: 0 },
  ɲ: { place: "palatal", nasalZero: 2100, burstFreq: 1900, burstBw: 900, votMs: 0 },

  // Akıcı & yarı ünlüler (Liquids / Glides)
  l: { place: "alveolar", nasalZero: 1400, burstFreq: 1800, burstBw: 1000, votMs: 0 },
  ɫ: { place: "velar", nasalZero: 1400, burstFreq: 1400, burstBw: 950, votMs: 0 },
  ɾ: { place: "alveolar", nasalZero: 1400, burstFreq: 2100, burstBw: 1200, votMs: 0 },
  r: { place: "alveolar", nasalZero: 1400, burstFreq: 2100, burstBw: 1200, votMs: 0 },
  j: { place: "palatal", nasalZero: 1400, burstFreq: 2500, burstBw: 1000, votMs: 0 },
  ɰ: { place: "velar", nasalZero: 1400, burstFreq: 1600, burstBw: 950, votMs: 0 },
  w: { place: "labial", nasalZero: 1400, burstFreq: 1200, burstBw: 800, votMs: 0 },
  ɹ: { place: "alveolar", nasalZero: 1400, burstFreq: 1600, burstBw: 950, votMs: 0 },
  ʎ: { place: "palatal", nasalZero: 1400, burstFreq: 2100, burstBw: 1000, votMs: 0 },
};

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function lerpArr(a, b, t) {
  return [
    lerp(a[0], b[0], t),
    lerp(a[1], b[1], t),
    lerp(a[2], b[2], t),
    lerp(a[3], b[3], t),
    lerp(a[4], b[4], t),
  ];
}

function normalizeFormants(f) {
  const f1 = clamp(f[0], 150, 1150);
  const f2 = clamp(Math.max(f[1], f1 + 120), 520, 3400);
  const f3 = clamp(Math.max(f[2], f2 + 180), 1400, 4600);
  const f4 = clamp(Math.max(f[3], f3 + 220), 2600, 5800);
  const f5 = clamp(Math.max(f[4], f4 + 250), 3400, 7200);
  return [f1, f2, f3, f4, f5];
}

export function computeEffectiveFormants(baseSpec, params) {
  const fScale = Number(params.formantScale ?? 1.0);
  const larynx = Number(params.larynxHeight ?? 0.0);
  const pharynx = Number(params.pharynx ?? 0.0);
  const tongueH = Number(params.tongueHeight ?? 0.0);
  const tongueF = Number(params.tongueFront ?? 0.0);
  const jaw = Number(params.jaw ?? 0.0);
  const lips = Number(params.lips ?? 0.0);
  const bwScale = Number(params.bwScale ?? 1.0);

  const vtl = fScale * (1 + 0.18 * larynx);

  const rawF = [
    baseSpec.f[0] * vtl + 120 * pharynx - 220 * tongueH + 160 * jaw + Number(params.f1Offset || 0),
    baseSpec.f[1] * vtl - 140 * pharynx + 420 * tongueF - 260 * lips + Number(params.f2Offset || 0),
    baseSpec.f[2] * vtl - 220 * lips + Number(params.f3Offset || 0),
    baseSpec.f[3] * vtl + Number(params.f4Offset || 0),
    baseSpec.f[4] * vtl + Number(params.f5Offset || 0),
  ];

  const f = normalizeFormants(rawF);
  const b = baseSpec.b.map((bw) => clamp(bw * bwScale * (1 + 0.08 * Math.abs(larynx)), 35, 900));
  const velum = clamp(Number(baseSpec.nasal || 0) * 0.85 + Number(params.velum || 0), 0, 1);

  return { f, b, velum };
}

/**
 * Ünsüzün eklemlenme yerine ve komşu ünlüye (anchorVowelEff) göre
 * dinamik formant lokusunu ve patlama (burst) frekansını hesaplar.
 */
export function computeCoarticulatedLocus(spec, anchorVowelEff, params) {
  const fScale = Number(params.formantScale ?? 1.0);
  const larynx = Number(params.larynxHeight ?? 0.0);
  const vtl = fScale * (1 + 0.18 * larynx);
  const meta = CONSONANT_META[spec.symbol] || {
    place: "alveolar",
    nasalZero: 1400,
    burstFreq: spec.fricFreq || 2400,
    burstBw: spec.fricBw || 1400,
    votMs: 20,
  };

  const aF = anchorVowelEff.f;
  let locusF;
  let burstFreq = meta.burstFreq;

  switch (meta.place) {
    case "glottal":
      // /h/ ve /ʔ/: komşu ünlünün birebir fısıltılı/gırtlaklı kopyası
      locusF = [...aF];
      break;
    case "labial":
      locusF = [
        Math.min(280 * vtl, aF[0] * 0.45),
        aF[1] * 0.52 + (720 * vtl) * 0.48,
        aF[2] * 0.88,
        aF[3],
        aF[4],
      ];
      break;
    case "alveolar":
      locusF = [
        Math.min(300 * vtl, aF[0] * 0.48),
        aF[1] * 0.35 + (1750 * vtl) * 0.65,
        aF[2] * 0.45 + (2650 * vtl) * 0.55,
        aF[3],
        aF[4],
      ];
      break;
    case "palatal":
      locusF = [
        Math.min(300 * vtl, aF[0] * 0.45),
        aF[1] * 0.28 + (2200 * vtl) * 0.72,
        aF[2] * 0.40 + (2900 * vtl) * 0.60,
        aF[3],
        aF[4],
      ];
      break;
    case "velar": {
      const frontness = clamp((aF[1] / Math.max(0.7, vtl) - 1100) / 1100, 0, 1);
      locusF = [
        Math.min(310 * vtl, aF[0] * 0.48),
        (1120 + 1080 * frontness) * vtl,
        (2250 + 480 * frontness) * vtl,
        aF[3],
        aF[4],
      ];
      burstFreq = 1500 + 1050 * frontness;
      break;
    }
    case "uvular":
    case "pharyngeal":
      locusF = [
        aF[0] * 0.65 + 240 * vtl,
        aF[1] * 0.50 + (1050 * vtl) * 0.50,
        aF[2] * 0.90,
        aF[3],
        aF[4],
      ];
      break;
    default:
      locusF = [aF[0] * 0.5, aF[1], aF[2], aF[3], aF[4]];
  }

  return {
    f: normalizeFormants(locusF),
    b: spec.b.map((bw) => clamp(bw * Number(params.bwScale ?? 1.0), 40, 900)),
    velum: clamp(Number(spec.nasal || 0) * 0.85 + Number(params.velum || 0), 0, 1),
    burstFreq,
    burstBw: meta.burstBw,
    nasalZero: meta.nasalZero,
    votMs: meta.votMs,
    place: meta.place,
  };
}

class Resonator {
  constructor(sr) {
    this.sr = sr;
    this.a = 1;
    this.b = 0;
    this.c = 0;
    this.y1 = 0;
    this.y2 = 0;
  }
  set(freq, bw) {
    const f = clamp(freq, 40, this.sr * 0.45);
    const w = clamp(bw, 25, 3500);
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

class AntiResonator {
  constructor(sr) {
    this.sr = sr;
    this.a = 1;
    this.b = 0;
    this.c = 0;
    this.x1 = 0;
    this.x2 = 0;
  }
  set(freq, bw) {
    const f = clamp(freq, 40, this.sr * 0.45);
    const w = clamp(bw, 30, 3500);
    const r = Math.exp((-Math.PI * w) / this.sr);
    const c = -(r * r);
    const b = 2 * r * Math.cos((2 * Math.PI * f) / this.sr);
    const a = 1 - b - c;
    const inv = Math.abs(a) > 1e-6 ? 1 / a : 1;
    this.a = inv;
    this.b = -b * inv;
    this.c = -c * inv;
  }
  process(x) {
    const y = this.a * x + this.b * this.x1 + this.c * this.x2;
    this.x2 = this.x1;
    this.x1 = x;
    return y;
  }
}

function rosenbergPulse(phase, oq) {
  if (phase < oq) {
    const t = phase / oq;
    return 0.5 * (1 - Math.cos(Math.PI * t));
  }
  if (phase < oq + 0.16) {
    const t = (phase - oq) / 0.16;
    return Math.cos(0.5 * Math.PI * t);
  }
  return 0;
}

/**
 * Verilen IPA dizgisini ünlü-ünsüz koartikülasyonu ile bloklamadan sentezler.
 */
export async function synthesizeIpaAsync(ipaText, params, onProgress = null) {
  const tokens = tokenizeIpa(ipaText);
  const phonemeTokens = tokens.filter((t) => t.type === "phoneme");
  if (!phonemeTokens.length) {
    throw new Error("Sentezlenecek geçerli IPA fonemi bulunamadı.");
  }

  const rate = clamp(Number(params.rate ?? 1.0), 0.5, 2.0);
  const baseF0 = clamp(Number(params.f0 ?? 215), 55, 520);
  const tenseness = clamp(Number(params.tenseness ?? 0.52), 0.05, 0.98);
  const breathiness = clamp(Number(params.breathiness ?? 0.14), 0.0, 1.0);
  const tilt = clamp(Number(params.spectralTilt ?? 0.35), 0.0, 1.0);
  const voicingGain = clamp(Number(params.voicingGain ?? 1.0), 0.0, 1.5);
  const vibratoAmt = clamp(Number(params.vibrato ?? 0.12), 0.0, 1.0);

  const carrierSpec =
    PHONEMES[params.carrierVowel] && PHONEMES[params.carrierVowel].group === "vowel"
      ? PHONEMES[params.carrierVowel]
      : PHONEMES.a;
  const fallbackVowelEff = computeEffectiveFormants(carrierSpec, params);

  // 1) Ön geçiş: ünlülerin etkin formantları ve her ünsüzün komşu ünlüye bağlı lokusu
  const vowelEffByIdx = new Array(tokens.length).fill(null);
  const locusByIdx = new Array(tokens.length).fill(null);
  const nextVowelByIdx = new Array(tokens.length).fill(null);
  const prevVowelByIdx = new Array(tokens.length).fill(null);

  for (let i = 0; i < tokens.length; i++) {
    const tok = tokens[i];
    if (tok.type === "phoneme" && tok.spec.group === "vowel") {
      vowelEffByIdx[i] = computeEffectiveFormants(tok.spec, params);
    }
  }

  for (let i = 0; i < tokens.length; i++) {
    const tok = tokens[i];
    if (tok.type !== "phoneme" || tok.spec.group === "vowel") continue;

    // İlerideki en yakın ünlü (en fazla 2 fonem mesafesi)
    let nextV = null;
    let nonPunct = 0;
    for (let j = i + 1; j < tokens.length && nonPunct < 2; j++) {
      if (tokens[j].type === "punct") break;
      if (tokens[j].type === "phoneme") {
        nonPunct++;
        if (tokens[j].spec.group === "vowel") {
          nextV = vowelEffByIdx[j];
          break;
        }
      }
    }

    // Gerideki en yakın ünlü (en fazla 2 fonem mesafesi)
    let prevV = null;
    nonPunct = 0;
    for (let j = i - 1; j >= 0 && nonPunct < 2; j--) {
      if (tokens[j].type === "punct") break;
      if (tokens[j].type === "phoneme") {
        nonPunct++;
        if (tokens[j].spec.group === "vowel") {
          prevV = vowelEffByIdx[j];
          break;
        }
      }
    }

    const anchor = nextV || prevV || fallbackVowelEff;
    nextVowelByIdx[i] = nextV || anchor;
    prevVowelByIdx[i] = prevV || anchor;
    locusByIdx[i] = computeCoarticulatedLocus(tok.spec, anchor, params);
  }

  // Cümle sonu noktalama bilgisiyle F0 konturu
  const nextPunctByIdx = new Array(tokens.length).fill(".");
  let upcoming = ".";
  for (let i = tokens.length - 1; i >= 0; i--) {
    if (tokens[i].type === "punct") upcoming = tokens[i].char;
    nextPunctByIdx[i] = upcoming;
  }

  let totalSentencePhones = 0;
  const countInSentence = new Array(tokens.length).fill(1);
  let runStart = 0;
  for (let i = 0; i < tokens.length; i++) {
    if (tokens[i].type === "phoneme") totalSentencePhones++;
    if (tokens[i].type === "punct" || i === tokens.length - 1) {
      for (let j = runStart; j <= i; j++) countInSentence[j] = Math.max(1, totalSentencePhones);
      totalSentencePhones = 0;
      runStart = i + 1;
    }
  }

  const frames = [];
  const timeline = [];
  let cursorMs = 0;
  let sentencePhonemeIdx = 0;

  const pushSilenceFrames = (durMs) => {
    const n = Math.max(1, Math.round(durMs / FRAME_MS));
    for (let k = 0; k < n; k++) {
      frames.push({
        f0: baseF0,
        f: [500, 1500, 2500, 3500, 4400],
        b: [120, 180, 240, 320, 400],
        voiced: 0,
        frication: 0,
        fricFreq: 2500,
        fricBw: 1200,
        fricMod: 0,
        asp: 0,
        velum: 0,
        nasalZeroFreq: 1400,
        amp: 0,
      });
    }
    cursorMs += n * FRAME_MS;
  };

  const findAdjConsonantLocus = (idx, dir) => {
    for (let j = idx + dir; j >= 0 && j < tokens.length; j += dir) {
      if (tokens[j].type === "space") continue;
      if (tokens[j].type === "punct") return null;
      if (tokens[j].type === "phoneme") {
        return tokens[j].spec.group !== "vowel" ? locusByIdx[j] : null;
      }
    }
    return null;
  };

  pushSilenceFrames(35);

  let pOrder = 0;
  for (let i = 0; i < tokens.length; i++) {
    const tok = tokens[i];
    if (tok.type === "space") {
      pushSilenceFrames(28 / rate);
      continue;
    }
    if (tok.type === "punct") {
      pushSilenceFrames(tok.pauseMs / rate);
      sentencePhonemeIdx = 0;
      continue;
    }

    pOrder++;
    const spec = tok.spec;
    let baseDurMs = spec.durMs;
    if (spec.symbol === "ɾ") baseDurMs = 36;
    const durMs = Math.max(25, (baseDurMs * tok.durScale) / rate);
    const nFrames = Math.max(3, Math.round(durMs / FRAME_MS));

    const pos = sentencePhonemeIdx / Math.max(1, countInSentence[i] - 1);
    sentencePhonemeIdx++;
    const punct = nextPunctByIdx[i];

    let f0Mult = 1.07 - 0.16 * pos;
    if (punct === "?" && pos > 0.68) f0Mult += 0.24 * ((pos - 0.68) / 0.32);
    if (punct === "!" && pos > 0.15 && pos < 0.7) f0Mult += 0.08;
    if (tok.stressed) f0Mult += 0.07;
    const f0 = clamp(baseF0 * f0Mult, 55, 560);

    const startMs = cursorMs;

    if (spec.group === "vowel") {
      const eff = vowelEffByIdx[i];
      const prevLocus = findAdjConsonantLocus(i, -1);
      const nextLocus = findAdjConsonantLocus(i, +1);
      const inFrames = prevLocus ? Math.min(Math.round(35 / FRAME_MS), Math.floor(nFrames * 0.4)) : 0;
      const outFrames = nextLocus ? Math.min(Math.round(25 / FRAME_MS), Math.floor(nFrames * 0.3)) : 0;

      for (let k = 0; k < nFrames; k++) {
        let fCur = eff.f;
        if (inFrames > 0 && k < inFrames) {
          const t = 1 - Math.pow(1 - k / inFrames, 2); // ease-out from consonant locus
          fCur = lerpArr(prevLocus.f, eff.f, t);
        } else if (outFrames > 0 && k >= nFrames - outFrames) {
          const t = Math.pow((k - (nFrames - outFrames)) / Math.max(1, outFrames - 1), 2); // ease-in to consonant locus
          fCur = lerpArr(eff.f, nextLocus.f, t);
        }

        const envIn = Math.min(1, k / 2 + 0.38);
        const envOut = Math.min(1, (nFrames - 1 - k) / 2 + 0.42);
        frames.push({
          f0,
          f: fCur,
          b: eff.b,
          voiced: 1.0,
          frication: 0.0,
          fricFreq: 2000,
          fricBw: 900,
          fricMod: 0,
          asp: 0.0,
          velum: eff.velum,
          nasalZeroFreq: 1400,
          amp: Math.min(envIn, envOut),
        });
      }

      const endMs = startMs + nFrames * FRAME_MS;
      timeline.push({
        index: pOrder,
        symbol: tok.symbol,
        type: spec.group,
        startMs,
        endMs,
        durMs: endMs - startMs,
        f0: Math.round(f0 * 10) / 10,
        f: eff.f.map((v) => Math.round(v)),
        b: eff.b.map((v) => Math.round(v)),
        velum: Math.round(eff.velum * 100) / 100,
        voiced: 1.0,
      });
      cursorMs = endMs;
    } else {
      const locus = locusByIdx[i];
      const prevV = prevVowelByIdx[i];
      const nextV = nextVowelByIdx[i];
      const isVoiced = spec.voiced > 0.3;

      for (let k = 0; k < nFrames; k++) {
        const frac = k / Math.max(1, nFrames - 1);
        let fCur = locus.f;
        let bCur = locus.b;
        let voiced = spec.voiced;
        let frication = 0.0;
        let fricFreq = locus.burstFreq || spec.fricFreq;
        let fricBw = locus.burstBw || spec.fricBw;
        let fricMod = 0;
        let asp = 0.0;
        let velum = locus.velum;
        let nasalZeroFreq = locus.nasalZero || 1400;
        let amp = 0.8;

        if (spec.group === "plosive") {
          if (frac < 0.52) {
            if (!isVoiced) {
              // Ötümsüz kapanış: gerçek sessizlik
              voiced = 0.0;
              frication = 0.0;
              asp = 0.0;
              amp = 0.0;
            } else {
              // Ötümlü kapanış: hafif low-pass voice bar
              fCur = [195, 700, 2100, 3200, 4100];
              bCur = [90, 260, 420, 520, 620];
              voiced = 0.75;
              frication = 0.0;
              asp = 0.0;
              amp = 0.14;
            }
          } else if (frac < 0.66) {
            // Patlama (release burst)
            voiced = 0.0;
            frication = 0.88;
            asp = 0.0;
            amp = 0.88;
          } else {
            // VOT ve komşu ünlüye kayma
            const t = (frac - 0.66) / 0.34;
            fCur = lerpArr(locus.f, nextV.f, t);
            if (!isVoiced) {
              voiced = lerp(0.0, 0.25, t);
              asp = lerp(0.58, 0.14, t);
              frication = lerp(0.15, 0.0, t);
              amp = lerp(0.75, 0.68, t);
            } else {
              voiced = lerp(0.82, 1.0, t);
              asp = 0.0;
              frication = lerp(0.06, 0.0, t);
              amp = lerp(0.72, 0.90, t);
            }
          }
        } else if (spec.group === "affricate") {
          if (frac < 0.34) {
            if (!isVoiced) {
              voiced = 0.0;
              amp = 0.0;
            } else {
              fCur = [200, 720, 2150, 3250, 4150];
              bCur = [95, 260, 420, 520, 620];
              voiced = 0.70;
              amp = 0.14;
            }
          } else if (frac < 0.84) {
            const t = (frac - 0.34) / 0.50;
            fCur = lerpArr(locus.f, nextV.f, t * 0.4);
            frication = spec.frication * (frac < 0.48 ? 1.0 : 0.88);
            if (!isVoiced) {
              voiced = 0.0;
              amp = 0.84;
            } else {
              voiced = 0.62;
              fricMod = 1;
              amp = 0.72;
            }
          } else {
            const t = (frac - 0.84) / 0.16;
            fCur = lerpArr(locus.f, nextV.f, 0.4 + 0.6 * t);
            frication = spec.frication * (1 - t) * 0.6;
            voiced = isVoiced ? lerp(0.68, 1.0, t) : lerp(0.0, 0.2, t);
            amp = lerp(0.72, 0.84, t);
          }
        } else if (spec.symbol === "h") {
          // /h/: komşu ünlünün fısıltılı nefesli kopyası
          fCur = lerpArr(prevV.f, nextV.f, frac);
          voiced = 0.0;
          frication = 0.0;
          asp = 0.75;
          amp = Math.sin(Math.PI * clamp(frac, 0.08, 0.92)) * 0.88;
        } else if (spec.group === "fricative") {
          const t = frac < 0.5 ? frac * 2 : (frac - 0.5) * 2;
          fCur = frac < 0.5 ? lerpArr(prevV.f, locus.f, t * 0.6) : lerpArr(locus.f, nextV.f, t * 0.8);
          const env = Math.min(1, Math.min(k + 0.5, nFrames - k) / 2.2);
          if (!isVoiced) {
            voiced = 0.0;
            asp = 0.06;
            frication = spec.frication;
            amp = 0.80 * env;
          } else {
            voiced = 0.68;
            frication = spec.frication;
            fricMod = 1;
            amp = 0.64 * env;
          }
        } else if (spec.group === "nasal") {
          if (frac < 0.28) fCur = lerpArr(prevV.f, locus.f, frac / 0.28);
          else if (frac > 0.72) fCur = lerpArr(locus.f, nextV.f, (frac - 0.72) / 0.28);
          else fCur = locus.f;
          voiced = 1.0;
          velum = Math.max(0.88, spec.nasal);
          nasalZeroFreq = locus.nasalZero || 1400;
          amp = 0.56;
        } else if (spec.symbol === "ɾ") {
          // Tek vuruşlu dişyuvası çarpmalı r
          fCur = frac < 0.5 ? lerpArr(prevV.f, locus.f, frac * 2) : lerpArr(locus.f, nextV.f, (frac - 0.5) * 2);
          voiced = 0.95;
          const midDip = frac >= 0.30 && frac <= 0.70 ? 0.24 : 0.78;
          amp = midDip;
        } else if (spec.symbol === "r") {
          // Titrek r: iki hızlı balistik çöküş
          fCur = frac < 0.5 ? lerpArr(prevV.f, locus.f, frac * 2) : lerpArr(locus.f, nextV.f, (frac - 0.5) * 2);
          voiced = 0.92;
          const trillEnv = (frac > 0.20 && frac < 0.36) || (frac > 0.60 && frac < 0.76) ? 0.26 : 0.80;
          amp = trillEnv;
        } else {
          // Akıcı / yarı ünlüler (l, ɫ, j, w, ɰ, ʎ, ɹ)
          if (frac < 0.30) fCur = lerpArr(prevV.f, locus.f, frac / 0.30);
          else if (frac > 0.70) fCur = lerpArr(locus.f, nextV.f, (frac - 0.70) / 0.30);
          else fCur = locus.f;
          voiced = 1.0;
          amp = 0.78;
        }

        frames.push({
          f0,
          f: fCur,
          b: bCur,
          voiced,
          frication,
          fricFreq,
          fricBw,
          fricMod,
          asp,
          velum,
          nasalZeroFreq,
          amp,
        });
      }

      const endMs = startMs + nFrames * FRAME_MS;
      timeline.push({
        index: pOrder,
        symbol: tok.symbol,
        type: spec.group,
        startMs,
        endMs,
        durMs: endMs - startMs,
        f0: Math.round(f0 * 10) / 10,
        f: locus.f.map((v) => Math.round(v)),
        b: locus.b.map((v) => Math.round(v)),
        velum: Math.round(locus.velum * 100) / 100,
        voiced: Math.round(spec.voiced * 100) / 100,
      });
      cursorMs = endMs;
    }

    if (onProgress && pOrder % 12 === 0) {
      onProgress(pOrder / phonemeTokens.length, tok.symbol);
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  pushSilenceFrames(85);

  // DSP sentez döngüsü
  const totalSamples = frames.length * SAMPLES_PER_FRAME;
  const out = new Float32Array(totalSamples);
  const res = [0, 1, 2, 3, 4].map(() => new Resonator(SAMPLE_RATE));
  const nasalPole = new Resonator(SAMPLE_RATE);
  const nasalZero = new AntiResonator(SAMPLE_RATE);
  const fricRes = new Resonator(SAMPLE_RATE);

  let phase = 0;
  let prevGlot = 0;
  let tiltState = 0;
  let dcX = 0;
  let dcY = 0;

  let rngState = 2463534242;
  const nextNoise = () => {
    rngState ^= rngState << 13;
    rngState ^= rngState >>> 17;
    rngState ^= rngState << 5;
    return ((rngState >>> 0) / 2147483648.0) - 1.0;
  };

  let smF = [...frames[0].f];
  let smB = [...frames[0].b];
  let smF0 = frames[0].f0;
  let smVoiced = frames[0].voiced;
  let smFric = frames[0].frication;
  let smAsp = frames[0].asp;
  let smVelum = frames[0].velum;
  let smNasalZero = frames[0].nasalZeroFreq;
  let smAmp = frames[0].amp;
  const oq = clamp(0.76 - 0.36 * tenseness, 0.32, 0.78);
  const tiltCoef = clamp(0.15 + 0.65 * tilt, 0.05, 0.85);

  const d1Len = Math.round(SAMPLE_RATE * 0.012);
  const d2Len = Math.round(SAMPLE_RATE * 0.019);
  const d1Buf = new Float32Array(d1Len);
  const d2Buf = new Float32Array(d2Len);
  let d1Idx = 0;
  let d2Idx = 0;

  for (let fi = 0; fi < frames.length; fi++) {
    const fr = frames[fi];
    const alpha = 0.42;
    for (let k = 0; k < 5; k++) {
      smF[k] += (fr.f[k] - smF[k]) * alpha;
      smB[k] += (fr.b[k] - smB[k]) * alpha;
      res[k].set(smF[k], smB[k]);
    }
    smF0 += (fr.f0 - smF0) * 0.45;
    smVoiced += (fr.voiced - smVoiced) * 0.75;
    smFric += (fr.frication - smFric) * 0.75;
    smAsp += (fr.asp - smAsp) * 0.72;
    smVelum += (fr.velum - smVelum) * 0.60;
    smNasalZero += (fr.nasalZeroFreq - smNasalZero) * 0.60;
    smAmp += (fr.amp - smAmp) * 0.78;

    nasalPole.set(265, 95);
    nasalZero.set(smNasalZero, 150);
    fricRes.set(fr.fricFreq, fr.fricBw);

    const baseSampleIdx = fi * SAMPLES_PER_FRAME;
    for (let s = 0; s < SAMPLES_PER_FRAME; s++) {
      const nIdx = baseSampleIdx + s;
      const tSec = nIdx / SAMPLE_RATE;
      const vib = 1 + 0.012 * vibratoAmt * Math.sin(2 * Math.PI * 5.2 * tSec);
      const flutter = 1 + 0.004 * Math.sin(2 * Math.PI * 1.9 * tSec + 0.7);
      const instF0 = smF0 * vib * flutter;

      phase += instF0 / SAMPLE_RATE;
      if (phase >= 1) phase -= 1;

      const rawPulse = rosenbergPulse(phase, oq);
      const deriv = rawPulse - prevGlot;
      prevGlot = rawPulse;
      tiltState = tiltCoef * tiltState + (1 - tiltCoef) * (deriv * 2.1 + rawPulse * 0.65);

      const noise = nextNoise();
      const voiceSrc = tiltState * smVoiced * voicingGain;
      const aspSrc = noise * (breathiness * (0.22 + 0.30 * smVoiced) + smAsp * 0.65);
      let tractIn = (voiceSrc + aspSrc) * smAmp;

      if (smVelum > 0.04) {
        const nz = nasalZero.process(tractIn);
        const np = nasalPole.process(nz);
        tractIn = tractIn * (1 - smVelum * 0.55) + np * (smVelum * 0.85);
      }

      let y = tractIn;
      for (let k = 0; k < 5; k++) {
        y = res[k].process(y);
      }

      if (smFric > 0.02) {
        const mod = fr.fricMod > 0 ? (0.62 + 0.38 * rawPulse) : 1.0;
        const fn = fricRes.process(noise * smFric * 0.48 * smAmp * mod);
        y += fn;
      }

      const dcOut = y - dcX + 0.995 * dcY;
      dcX = y;
      dcY = dcOut;
      const e1 = d1Buf[d1Idx];
      const e2 = d2Buf[d2Idx];
      d1Buf[d1Idx] = dcOut;
      d2Buf[d2Idx] = dcOut;
      d1Idx = (d1Idx + 1) % d1Len;
      d2Idx = (d2Idx + 1) % d2Len;
      const room = dcOut * 0.88 + e1 * 0.08 + e2 * 0.04;
      out[nIdx] = Math.tanh(room * 1.12) * 0.78;
    }
  }

  const vowelRows = timeline.filter((t) => t.type === "vowel");
  const statRows = vowelRows.length ? vowelRows : timeline;
  const avg = (fn) => Math.round(statRows.reduce((a, r) => a + fn(r), 0) / Math.max(1, statRows.length));
  const avgFormants = {
    f0: avg((r) => r.f0),
    F1: avg((r) => r.f[0]),
    F2: avg((r) => r.f[1]),
    F3: avg((r) => r.f[2]),
    F4: avg((r) => r.f[3]),
    F5: avg((r) => r.f[4]),
  };

  if (onProgress) onProgress(1, "");

  return {
    samples: out,
    sampleRate: SAMPLE_RATE,
    durationSec: out.length / SAMPLE_RATE,
    timeline,
    avgFormants,
  };
}

export async function synthesizeSinglePhoneme(symbol, params, carrierVowel = "a", frameMode = "vcv") {
  const spec = PHONEMES[symbol];
  if (!spec) throw new Error(`Bilinmeyen fonem: ${symbol}`);
  const v = PHONEMES[carrierVowel]?.group === "vowel" ? carrierVowel : "a";
  let ipa;
  if (spec.group === "vowel") {
    ipa = `${symbol}ː`;
  } else if (frameMode === "cv") {
    ipa = `${symbol}${v}`;
  } else if (frameMode === "vc") {
    ipa = `${v}${symbol}`;
  } else {
    ipa = `${v}${symbol}${v}`;
  }
  const res = await synthesizeIpaAsync(ipa, { ...params, carrierVowel: v, rate: 0.96 });
  return { ...res, syllableIpa: ipa, carrierVowel: v, frameMode };
}

export function encodeWavPcm16(samples, sampleRate = SAMPLE_RATE) {
  const n = samples.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const view = new DataView(buf);
  const writeStr = (off, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + n * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, n * 2, true);

  let off = 44;
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    off += 2;
  }
  return new Uint8Array(buf);
}

export function exportTimelineCsv(record) {
  const header = "index,symbol,type,start_ms,end_ms,dur_ms,f0_hz,F1_hz,F2_hz,F3_hz,F4_hz,F5_hz,B1_hz,B2_hz,B3_hz,velum,voiced";
  const rows = (record.timeline || []).map((r) => [
    r.index, r.symbol, r.type, r.startMs, r.endMs, r.durMs, r.f0,
    r.f[0], r.f[1], r.f[2], r.f[3], r.f[4],
    r.b[0], r.b[1], r.b[2], r.velum, r.voiced,
  ].join(","));
  return [header, ...rows].join("\n") + "\n";
}

export function exportTimelineJson(record) {
  const clean = { ...record };
  delete clean.wavBlob;
  return JSON.stringify(clean, null, 2);
}
