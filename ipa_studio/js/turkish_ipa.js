/**
 * Türkçe IPA Fonem Akustik/Anatomik Tablosu + Türkçe Düz Yazı -> IPA Dönüştürücü.
 * ES modülü olarak hem tarayıcıda hem Node.js birim testlerinde çalışır.
 */

export const PHONEMES = {
  // === ÜNLÜLER (Vowels) ===
  i: {
    symbol: "i", trHint: "i", group: "vowel", descTr: "Kapalı ön düz ünlü",
    durMs: 118, voiced: 1.0, f: [275, 2290, 3010, 3550, 4450], b: [60, 95, 160, 220, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2600, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.88, tongueF: 0.86, jaw: 0.14, lips: -0.35, velum: 0.0, pharynx: 0.25 },
  },
  y: {
    symbol: "y", trHint: "ü", group: "vowel", descTr: "Kapalı ön yuvarlak ünlü",
    durMs: 118, voiced: 1.0, f: [290, 1780, 2320, 3300, 4250], b: [65, 100, 160, 220, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2200, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.85, tongueF: 0.78, jaw: 0.16, lips: 0.85, velum: 0.0, pharynx: 0.20 },
  },
  ɯ: {
    symbol: "ɯ", trHint: "ı", group: "vowel", descTr: "Kapalı arka düz ünlü",
    durMs: 118, voiced: 1.0, f: [340, 1280, 2520, 3450, 4350], b: [70, 105, 170, 230, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2000, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.80, tongueF: -0.65, jaw: 0.22, lips: -0.25, velum: 0.0, pharynx: -0.15 },
  },
  u: {
    symbol: "u", trHint: "u", group: "vowel", descTr: "Kapalı arka yuvarlak ünlü",
    durMs: 120, voiced: 1.0, f: [315, 860, 2320, 3280, 4150], b: [68, 95, 160, 220, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 1600, fricBw: 800, plosive: false,
    anatomy: { tongueH: 0.82, tongueF: -0.82, jaw: 0.18, lips: 0.90, velum: 0.0, pharynx: -0.20 },
  },
  e: {
    symbol: "e", trHint: "e", group: "vowel", descTr: "Orta ön düz ünlü",
    durMs: 120, voiced: 1.0, f: [480, 1980, 2720, 3500, 4400], b: [70, 105, 165, 220, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2400, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.35, tongueF: 0.65, jaw: 0.44, lips: -0.20, velum: 0.0, pharynx: 0.10 },
  },
  ɛ: {
    symbol: "ɛ", trHint: "açık e", group: "vowel", descTr: "Yarı açık ön düz ünlü",
    durMs: 122, voiced: 1.0, f: [610, 1850, 2660, 3480, 4380], b: [78, 110, 170, 230, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2300, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.10, tongueF: 0.55, jaw: 0.62, lips: -0.15, velum: 0.0, pharynx: 0.0 },
  },
  œ: {
    symbol: "œ", trHint: "ö", group: "vowel", descTr: "Orta ön yuvarlak ünlü",
    durMs: 122, voiced: 1.0, f: [490, 1520, 2360, 3300, 4200], b: [72, 105, 165, 220, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2000, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.28, tongueF: 0.50, jaw: 0.48, lips: 0.78, velum: 0.0, pharynx: 0.0 },
  },
  o: {
    symbol: "o", trHint: "o", group: "vowel", descTr: "Orta arka yuvarlak ünlü",
    durMs: 124, voiced: 1.0, f: [490, 920, 2400, 3320, 4200], b: [72, 100, 165, 220, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 1600, fricBw: 850, plosive: false,
    anatomy: { tongueH: 0.26, tongueF: -0.68, jaw: 0.46, lips: 0.80, velum: 0.0, pharynx: -0.22 },
  },
  a: {
    symbol: "a", trHint: "a", group: "vowel", descTr: "Açık merkezi ünlü",
    durMs: 128, voiced: 1.0, f: [760, 1260, 2540, 3450, 4350], b: [85, 115, 175, 235, 330],
    nasal: 0.0, frication: 0.0, fricFreq: 1800, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.65, tongueF: -0.10, jaw: 0.86, lips: 0.0, velum: 0.0, pharynx: -0.28 },
  },
  ɑ: {
    symbol: "ɑ", trHint: "â", group: "vowel", descTr: "Açık arka düz ünlü",
    durMs: 132, voiced: 1.0, f: [720, 1120, 2480, 3420, 4320], b: [82, 110, 170, 235, 330],
    nasal: 0.0, frication: 0.0, fricFreq: 1700, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.72, tongueF: -0.45, jaw: 0.82, lips: -0.05, velum: 0.0, pharynx: -0.35 },
  },

  // === EK ULUSLARARASI ÜNLÜLER ===
  ɪ: {
    symbol: "ɪ", trHint: "EN i", group: "vowel", descTr: "Yarı kapalı ön gevşek ünlü (EN bit)",
    durMs: 102, voiced: 1.0, f: [390, 1990, 2550, 3420, 4300], b: [70, 105, 165, 225, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2300, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.56, tongueF: 0.58, jaw: 0.30, lips: -0.20, velum: 0.0, pharynx: 0.12 },
  },
  ʊ: {
    symbol: "ʊ", trHint: "EN u", group: "vowel", descTr: "Yarı kapalı arka gevşek yuvarlak (EN book)",
    durMs: 105, voiced: 1.0, f: [440, 1020, 2240, 3260, 4150], b: [72, 105, 165, 225, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 1650, fricBw: 850, plosive: false,
    anatomy: { tongueH: 0.52, tongueF: -0.58, jaw: 0.30, lips: 0.65, velum: 0.0, pharynx: -0.10 },
  },
  æ: {
    symbol: "æ", trHint: "EN a/e", group: "vowel", descTr: "Açık-ön düz ünlü (EN cat)",
    durMs: 128, voiced: 1.0, f: [690, 1720, 2480, 3400, 4300], b: [85, 115, 175, 235, 330],
    nasal: 0.0, frication: 0.0, fricFreq: 2150, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.45, tongueF: 0.45, jaw: 0.78, lips: -0.20, velum: 0.0, pharynx: -0.05 },
  },
  ʌ: {
    symbol: "ʌ", trHint: "EN ı/a", group: "vowel", descTr: "Yarı açık arka düz ünlü (EN cup)",
    durMs: 112, voiced: 1.0, f: [640, 1190, 2390, 3380, 4280], b: [80, 110, 170, 230, 325],
    nasal: 0.0, frication: 0.0, fricFreq: 1800, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.28, tongueF: -0.35, jaw: 0.64, lips: -0.05, velum: 0.0, pharynx: -0.12 },
  },
  ɔ: {
    symbol: "ɔ", trHint: "EN o", group: "vowel", descTr: "Yarı açık arka yuvarlak ünlü (EN law)",
    durMs: 124, voiced: 1.0, f: [590, 880, 2420, 3340, 4220], b: [78, 105, 170, 230, 325],
    nasal: 0.0, frication: 0.0, fricFreq: 1550, fricBw: 850, plosive: false,
    anatomy: { tongueH: -0.10, tongueF: -0.68, jaw: 0.62, lips: 0.72, velum: 0.0, pharynx: -0.20 },
  },
  ə: {
    symbol: "ə", trHint: "schwa", group: "vowel", descTr: "Merkezi gevşek nötr ünlü (schwa)",
    durMs: 88, voiced: 1.0, f: [500, 1500, 2500, 3450, 4350], b: [80, 115, 175, 235, 330],
    nasal: 0.0, frication: 0.0, fricFreq: 1900, fricBw: 950, plosive: false,
    anatomy: { tongueH: 0.05, tongueF: 0.0, jaw: 0.42, lips: 0.0, velum: 0.0, pharynx: 0.0 },
  },
  ɜ: {
    symbol: "ɜ", trHint: "EN er", group: "vowel", descTr: "Yarı açık merkezi uzun ünlü (EN bird)",
    durMs: 126, voiced: 1.0, f: [560, 1340, 2240, 3320, 4220], b: [80, 115, 175, 230, 325],
    nasal: 0.0, frication: 0.0, fricFreq: 1850, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.02, tongueF: -0.08, jaw: 0.50, lips: 0.05, velum: 0.0, pharynx: -0.05 },
  },
  ø: {
    symbol: "ø", trHint: "DE ö", group: "vowel", descTr: "Yarı kapalı ön yuvarlak ünlü (DE/FR ö)",
    durMs: 120, voiced: 1.0, f: [390, 1580, 2320, 3280, 4200], b: [68, 102, 162, 222, 320],
    nasal: 0.0, frication: 0.0, fricFreq: 2050, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.48, tongueF: 0.58, jaw: 0.34, lips: 0.80, velum: 0.0, pharynx: 0.08 },
  },
  ɐ: {
    symbol: "ɐ", trHint: "DE -er", group: "vowel", descTr: "Yarı açık merkezi ünlü (DE/PT)",
    durMs: 105, voiced: 1.0, f: [620, 1320, 2480, 3400, 4300], b: [80, 112, 170, 230, 325],
    nasal: 0.0, frication: 0.0, fricFreq: 1850, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.35, tongueF: -0.05, jaw: 0.65, lips: 0.0, velum: 0.0, pharynx: -0.10 },
  },
  "ɑ̃": {
    symbol: "ɑ̃", trHint: "FR an", group: "vowel", descTr: "Genizli açık arka ünlü (FR dans)",
    durMs: 138, voiced: 1.0, f: [660, 1100, 2450, 3380, 4280], b: [105, 135, 195, 255, 345],
    nasal: 0.78, frication: 0.0, fricFreq: 1700, fricBw: 900, plosive: false,
    anatomy: { tongueH: -0.60, tongueF: -0.45, jaw: 0.76, lips: 0.10, velum: 0.78, pharynx: -0.25 },
  },
  "ɛ̃": {
    symbol: "ɛ̃", trHint: "FR in", group: "vowel", descTr: "Genizli yarı açık ön ünlü (FR vin)",
    durMs: 136, voiced: 1.0, f: [590, 1780, 2600, 3420, 4320], b: [105, 135, 195, 255, 345],
    nasal: 0.78, frication: 0.0, fricFreq: 2250, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.05, tongueF: 0.50, jaw: 0.58, lips: -0.10, velum: 0.78, pharynx: 0.0 },
  },
  "ɔ̃": {
    symbol: "ɔ̃", trHint: "FR on", group: "vowel", descTr: "Genizli yarı açık arka yuvarlak ünlü (FR bon)",
    durMs: 136, voiced: 1.0, f: [520, 860, 2380, 3300, 4200], b: [102, 132, 192, 252, 340],
    nasal: 0.78, frication: 0.0, fricFreq: 1550, fricBw: 850, plosive: false,
    anatomy: { tongueH: 0.05, tongueF: -0.66, jaw: 0.54, lips: 0.78, velum: 0.78, pharynx: -0.18 },
  },

  // === PATLAYICILAR (Plosives) ===
  p: {
    symbol: "p", trHint: "p", group: "plosive", descTr: "Ötümsüz çiftdudak patlayıcısı",
    durMs: 88, voiced: 0.0, f: [340, 920, 2300, 3400, 4300], b: [140, 200, 260, 320, 400],
    nasal: 0.0, frication: 0.72, fricFreq: 1200, fricBw: 1400, plosive: true,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.08, lips: 1.0, velum: 0.0, pharynx: 0.0 },
  },
  b: {
    symbol: "b", trHint: "b", group: "plosive", descTr: "Ötümlü çiftdudak patlayıcısı",
    durMs: 78, voiced: 0.85, f: [260, 880, 2250, 3350, 4250], b: [130, 190, 240, 310, 390],
    nasal: 0.0, frication: 0.30, fricFreq: 1100, fricBw: 1200, plosive: true,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.08, lips: 1.0, velum: 0.0, pharynx: 0.0 },
  },
  t: {
    symbol: "t", trHint: "t", group: "plosive", descTr: "Ötümsüz dişyuvası patlayıcısı",
    durMs: 86, voiced: 0.0, f: [360, 1750, 2600, 3550, 4450], b: [140, 200, 260, 320, 400],
    nasal: 0.0, frication: 0.80, fricFreq: 3800, fricBw: 1800, plosive: true,
    anatomy: { tongueH: 0.78, tongueF: 0.82, jaw: 0.14, lips: -0.10, velum: 0.0, pharynx: 0.12 },
  },
  d: {
    symbol: "d", trHint: "d", group: "plosive", descTr: "Ötümlü dişyuvası patlayıcısı",
    durMs: 76, voiced: 0.85, f: [280, 1700, 2550, 3500, 4400], b: [120, 185, 240, 310, 390],
    nasal: 0.0, frication: 0.35, fricFreq: 3400, fricBw: 1500, plosive: true,
    anatomy: { tongueH: 0.78, tongueF: 0.82, jaw: 0.14, lips: -0.10, velum: 0.0, pharynx: 0.12 },
  },
  k: {
    symbol: "k", trHint: "kalın k", group: "plosive", descTr: "Ötümsüz artdamak patlayıcısı",
    durMs: 92, voiced: 0.0, f: [340, 1280, 2350, 3450, 4350], b: [140, 190, 250, 320, 400],
    nasal: 0.0, frication: 0.78, fricFreq: 1800, fricBw: 1200, plosive: true,
    anatomy: { tongueH: 0.80, tongueF: -0.58, jaw: 0.22, lips: 0.0, velum: 0.0, pharynx: -0.12 },
  },
  ɡ: {
    symbol: "ɡ", trHint: "kalın g", group: "plosive", descTr: "Ötümlü artdamak patlayıcısı",
    durMs: 80, voiced: 0.85, f: [260, 1240, 2300, 3400, 4300], b: [125, 180, 240, 310, 390],
    nasal: 0.0, frication: 0.32, fricFreq: 1700, fricBw: 1100, plosive: true,
    anatomy: { tongueH: 0.80, tongueF: -0.58, jaw: 0.22, lips: 0.0, velum: 0.0, pharynx: -0.12 },
  },
  c: {
    symbol: "c", trHint: "ince k", group: "plosive", descTr: "Ötümsüz damak patlayıcısı",
    durMs: 90, voiced: 0.0, f: [320, 2150, 2950, 3600, 4450], b: [140, 195, 250, 320, 400],
    nasal: 0.0, frication: 0.78, fricFreq: 2800, fricBw: 1500, plosive: true,
    anatomy: { tongueH: 0.86, tongueF: 0.45, jaw: 0.16, lips: -0.15, velum: 0.0, pharynx: 0.10 },
  },
  ɟ: {
    symbol: "ɟ", trHint: "ince g", group: "plosive", descTr: "Ötümlü damak patlayıcısı",
    durMs: 80, voiced: 0.85, f: [260, 2080, 2880, 3550, 4400], b: [125, 185, 240, 310, 390],
    nasal: 0.0, frication: 0.34, fricFreq: 2600, fricBw: 1400, plosive: true,
    anatomy: { tongueH: 0.86, tongueF: 0.45, jaw: 0.16, lips: -0.15, velum: 0.0, pharynx: 0.10 },
  },

  // === PATLAMALI-SÜRTÜNMELİ (Affricates) ===
  tʃ: {
    symbol: "tʃ", trHint: "ç", group: "affricate", descTr: "Ötümsüz dişyuvası-artdamak patlamalı-sürtünmelisi",
    durMs: 112, voiced: 0.0, f: [360, 1850, 2650, 3550, 4450], b: [150, 210, 260, 330, 410],
    nasal: 0.0, frication: 0.92, fricFreq: 2900, fricBw: 1600, plosive: true,
    anatomy: { tongueH: 0.74, tongueF: 0.56, jaw: 0.20, lips: 0.35, velum: 0.0, pharynx: 0.08 },
  },
  dʒ: {
    symbol: "dʒ", trHint: "c", group: "affricate", descTr: "Ötümlü dişyuvası-artdamak patlamalı-sürtünmelisi",
    durMs: 102, voiced: 0.78, f: [290, 1800, 2600, 3500, 4400], b: [135, 195, 245, 320, 400],
    nasal: 0.0, frication: 0.65, fricFreq: 2700, fricBw: 1500, plosive: true,
    anatomy: { tongueH: 0.74, tongueF: 0.56, jaw: 0.20, lips: 0.35, velum: 0.0, pharynx: 0.08 },
  },

  // === SÜRTÜNMELİLER (Fricatives) ===
  f: {
    symbol: "f", trHint: "f", group: "fricative", descTr: "Ötümsüz dudak-diş sürtünmelisi",
    durMs: 92, voiced: 0.0, f: [340, 1150, 2350, 3400, 4300], b: [160, 220, 280, 340, 420],
    nasal: 0.0, frication: 0.72, fricFreq: 4200, fricBw: 2600, plosive: false,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.14, lips: 0.65, velum: 0.0, pharynx: 0.0 },
  },
  v: {
    symbol: "v", trHint: "v", group: "fricative", descTr: "Ötümlü dudak-diş sürtünmelisi",
    durMs: 78, voiced: 0.80, f: [290, 1100, 2300, 3350, 4250], b: [120, 185, 240, 310, 390],
    nasal: 0.0, frication: 0.34, fricFreq: 3200, fricBw: 2200, plosive: false,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.14, lips: 0.65, velum: 0.0, pharynx: 0.0 },
  },
  s: {
    symbol: "s", trHint: "s", group: "fricative", descTr: "Ötümsüz dişyuvası sürtünmelisi",
    durMs: 102, voiced: 0.0, f: [360, 1700, 2600, 3600, 4500], b: [160, 220, 280, 340, 420],
    nasal: 0.0, frication: 0.96, fricFreq: 5400, fricBw: 1900, plosive: false,
    anatomy: { tongueH: 0.72, tongueF: 0.85, jaw: 0.12, lips: -0.25, velum: 0.0, pharynx: 0.12 },
  },
  z: {
    symbol: "z", trHint: "z", group: "fricative", descTr: "Ötümlü dişyuvası sürtünmelisi",
    durMs: 88, voiced: 0.72, f: [290, 1650, 2550, 3550, 4450], b: [125, 190, 250, 320, 400],
    nasal: 0.0, frication: 0.68, fricFreq: 5100, fricBw: 1900, plosive: false,
    anatomy: { tongueH: 0.72, tongueF: 0.85, jaw: 0.12, lips: -0.25, velum: 0.0, pharynx: 0.12 },
  },
  ʃ: {
    symbol: "ʃ", trHint: "ş", group: "fricative", descTr: "Ötümsüz dişyuvası-artdamak sürtünmelisi",
    durMs: 106, voiced: 0.0, f: [380, 1850, 2550, 3500, 4400], b: [160, 220, 280, 340, 420],
    nasal: 0.0, frication: 0.95, fricFreq: 2850, fricBw: 1500, plosive: false,
    anatomy: { tongueH: 0.68, tongueF: 0.50, jaw: 0.22, lips: 0.45, velum: 0.0, pharynx: 0.05 },
  },
  ʒ: {
    symbol: "ʒ", trHint: "j", group: "fricative", descTr: "Ötümlü dişyuvası-artdamak sürtünmelisi",
    durMs: 92, voiced: 0.75, f: [310, 1800, 2500, 3450, 4350], b: [130, 195, 250, 320, 400],
    nasal: 0.0, frication: 0.65, fricFreq: 2650, fricBw: 1450, plosive: false,
    anatomy: { tongueH: 0.68, tongueF: 0.50, jaw: 0.22, lips: 0.45, velum: 0.0, pharynx: 0.05 },
  },
  h: {
    symbol: "h", trHint: "h", group: "fricative", descTr: "Ötümsüz gırtlak sürtünmelisi",
    durMs: 78, voiced: 0.0, f: [540, 1480, 2500, 3450, 4350], b: [170, 240, 290, 350, 430],
    nasal: 0.0, frication: 0.78, fricFreq: 1650, fricBw: 2200, plosive: false,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.40, lips: 0.0, velum: 0.0, pharynx: -0.10 },
  },

  // === GENİZLİLER (Nasals) ===
  m: {
    symbol: "m", trHint: "m", group: "nasal", descTr: "Çiftdudak geniz ünsüzü",
    durMs: 84, voiced: 1.0, f: [270, 1120, 2260, 3320, 4220], b: [95, 165, 220, 290, 370],
    nasal: 0.92, frication: 0.0, fricFreq: 1000, fricBw: 800, plosive: false,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.08, lips: 0.95, velum: 0.92, pharynx: 0.0 },
  },
  n: {
    symbol: "n", trHint: "n", group: "nasal", descTr: "Dişyuvası geniz ünsüzü",
    durMs: 78, voiced: 1.0, f: [285, 1650, 2520, 3450, 4350], b: [95, 175, 225, 295, 375],
    nasal: 0.90, frication: 0.0, fricFreq: 1500, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.72, tongueF: 0.78, jaw: 0.14, lips: 0.0, velum: 0.90, pharynx: 0.05 },
  },
  ŋ: {
    symbol: "ŋ", trHint: "geniz n", group: "nasal", descTr: "Artdamak geniz ünsüzü",
    durMs: 82, voiced: 1.0, f: [290, 1180, 2320, 3380, 4280], b: [100, 175, 230, 300, 380],
    nasal: 0.94, frication: 0.0, fricFreq: 1200, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.78, tongueF: -0.58, jaw: 0.22, lips: 0.0, velum: 0.94, pharynx: -0.10 },
  },

  // === AKICI & YARI ÜNLÜLER (Liquids / Glides) ===
  l: {
    symbol: "l", trHint: "ince l", group: "liquid", descTr: "Ön yan daralmalı akıcı",
    durMs: 74, voiced: 1.0, f: [345, 1520, 2680, 3520, 4420], b: [85, 130, 190, 260, 350],
    nasal: 0.0, frication: 0.0, fricFreq: 1800, fricBw: 1000, plosive: false,
    anatomy: { tongueH: 0.62, tongueF: 0.65, jaw: 0.26, lips: -0.10, velum: 0.0, pharynx: 0.08 },
  },
  ɫ: {
    symbol: "ɫ", trHint: "kalın l", group: "liquid", descTr: "Artdamaklı yan akıcı",
    durMs: 78, voiced: 1.0, f: [410, 960, 2480, 3400, 4300], b: [90, 140, 200, 270, 360],
    nasal: 0.0, frication: 0.0, fricFreq: 1400, fricBw: 950, plosive: false,
    anatomy: { tongueH: 0.50, tongueF: -0.60, jaw: 0.30, lips: 0.15, velum: 0.0, pharynx: -0.18 },
  },
  ɾ: {
    symbol: "ɾ", trHint: "r", group: "liquid", descTr: "Dişyuvası çarpmalı r",
    durMs: 56, voiced: 0.95, f: [420, 1450, 2320, 3380, 4280], b: [100, 155, 210, 280, 360],
    nasal: 0.0, frication: 0.12, fricFreq: 2100, fricBw: 1200, plosive: false,
    anatomy: { tongueH: 0.55, tongueF: 0.62, jaw: 0.28, lips: 0.0, velum: 0.0, pharynx: 0.0 },
  },
  j: {
    symbol: "j", trHint: "y", group: "liquid", descTr: "Damak yarı ünlüsü",
    durMs: 70, voiced: 1.0, f: [280, 2240, 2980, 3560, 4460], b: [70, 105, 175, 240, 330],
    nasal: 0.0, frication: 0.0, fricFreq: 2500, fricBw: 1000, plosive: false,
    anatomy: { tongueH: 0.86, tongueF: 0.80, jaw: 0.16, lips: -0.25, velum: 0.0, pharynx: 0.22 },
  },
  ɰ: {
    symbol: "ɰ", trHint: "yumuşak g", group: "liquid", descTr: "Artdamak sürtünmesiz yaklaşıklayıcısı",
    durMs: 72, voiced: 1.0, f: [380, 1180, 2420, 3400, 4300], b: [90, 140, 195, 260, 350],
    nasal: 0.0, frication: 0.0, fricFreq: 1600, fricBw: 950, plosive: false,
    anatomy: { tongueH: 0.58, tongueF: -0.58, jaw: 0.28, lips: 0.0, velum: 0.0, pharynx: -0.14 },
  },

  // === EK ULUSLARARASI ÜNSÜZLER ===
  θ: {
    symbol: "θ", trHint: "EN th", group: "fricative", descTr: "Ötümsüz diş sürtünmelisi (EN think)",
    durMs: 100, voiced: 0.0, f: [360, 1520, 2550, 3500, 4400], b: [160, 220, 280, 340, 420],
    nasal: 0.0, frication: 0.65, fricFreq: 4800, fricBw: 2600, plosive: false,
    anatomy: { tongueH: 0.45, tongueF: 0.96, jaw: 0.16, lips: -0.15, velum: 0.0, pharynx: 0.08 },
  },
  ð: {
    symbol: "ð", trHint: "EN dh", group: "fricative", descTr: "Ötümlü diş sürtünmelisi (EN this)",
    durMs: 82, voiced: 0.80, f: [300, 1480, 2500, 3450, 4350], b: [130, 190, 245, 315, 395],
    nasal: 0.0, frication: 0.36, fricFreq: 4100, fricBw: 2300, plosive: false,
    anatomy: { tongueH: 0.45, tongueF: 0.96, jaw: 0.16, lips: -0.15, velum: 0.0, pharynx: 0.08 },
  },
  ɹ: {
    symbol: "ɹ", trHint: "EN r", group: "liquid", descTr: "İngilizce dişyuvası yaklaşıklayıcı r",
    durMs: 76, voiced: 1.0, f: [420, 1340, 1680, 3300, 4200], b: [85, 130, 165, 250, 340],
    nasal: 0.0, frication: 0.0, fricFreq: 1600, fricBw: 950, plosive: false,
    anatomy: { tongueH: 0.42, tongueF: 0.15, jaw: 0.28, lips: 0.35, velum: 0.0, pharynx: -0.08 },
  },
  w: {
    symbol: "w", trHint: "EN w", group: "liquid", descTr: "Dudak-artdamak yarı ünlüsü (EN/AR w)",
    durMs: 74, voiced: 1.0, f: [310, 740, 2240, 3260, 4150], b: [72, 100, 165, 230, 325],
    nasal: 0.0, frication: 0.0, fricFreq: 1200, fricBw: 800, plosive: false,
    anatomy: { tongueH: 0.78, tongueF: -0.78, jaw: 0.18, lips: 0.92, velum: 0.0, pharynx: -0.20 },
  },
  x: {
    symbol: "x", trHint: "DE/ES h", group: "fricative", descTr: "Ötümsüz artdamak sürtünmelisi (DE Bach / ES j)",
    durMs: 98, voiced: 0.0, f: [420, 1320, 2380, 3400, 4300], b: [165, 230, 285, 345, 425],
    nasal: 0.0, frication: 0.88, fricFreq: 1850, fricBw: 1500, plosive: false,
    anatomy: { tongueH: 0.72, tongueF: -0.58, jaw: 0.24, lips: 0.0, velum: 0.0, pharynx: -0.22 },
  },
  ç: {
    symbol: "ç", trHint: "DE ich", group: "fricative", descTr: "Ötümsüz damak sürtünmelisi (DE ich)",
    durMs: 98, voiced: 0.0, f: [360, 2050, 2820, 3550, 4450], b: [160, 225, 280, 340, 420],
    nasal: 0.0, frication: 0.88, fricFreq: 3350, fricBw: 1700, plosive: false,
    anatomy: { tongueH: 0.80, tongueF: 0.58, jaw: 0.20, lips: -0.15, velum: 0.0, pharynx: 0.12 },
  },
  ʁ: {
    symbol: "ʁ", trHint: "FR/DE r", group: "fricative", descTr: "Ötümlü küçükdil sürtünmelisi (FR/DE r)",
    durMs: 82, voiced: 0.78, f: [480, 1180, 2320, 3360, 4260], b: [130, 195, 250, 320, 400],
    nasal: 0.0, frication: 0.42, fricFreq: 1450, fricBw: 1200, plosive: false,
    anatomy: { tongueH: 0.45, tongueF: -0.78, jaw: 0.30, lips: 0.0, velum: 0.0, pharynx: -0.45 },
  },
  ɲ: {
    symbol: "ɲ", trHint: "ES ñ/FR gn", group: "nasal", descTr: "Damak geniz ünsüzü (ES ñ / FR gn)",
    durMs: 84, voiced: 1.0, f: [285, 2060, 2820, 3520, 4400], b: [98, 175, 225, 295, 375],
    nasal: 0.90, frication: 0.0, fricFreq: 1900, fricBw: 900, plosive: false,
    anatomy: { tongueH: 0.84, tongueF: 0.55, jaw: 0.16, lips: -0.10, velum: 0.90, pharynx: 0.10 },
  },
  ʎ: {
    symbol: "ʎ", trHint: "IT gli", group: "liquid", descTr: "Damak yan akıcısı (IT gli / ES ll)",
    durMs: 80, voiced: 1.0, f: [315, 2020, 2840, 3540, 4420], b: [85, 130, 185, 255, 345],
    nasal: 0.0, frication: 0.0, fricFreq: 2100, fricBw: 1000, plosive: false,
    anatomy: { tongueH: 0.80, tongueF: 0.55, jaw: 0.20, lips: -0.10, velum: 0.0, pharynx: 0.10 },
  },
  r: {
    symbol: "r", trHint: "ES rr", group: "liquid", descTr: "Titrek dişyuvası r (ES rr / AR r)",
    durMs: 88, voiced: 0.94, f: [410, 1460, 2340, 3380, 4280], b: [105, 160, 215, 285, 365],
    nasal: 0.0, frication: 0.18, fricFreq: 2100, fricBw: 1200, plosive: false,
    anatomy: { tongueH: 0.62, tongueF: 0.66, jaw: 0.26, lips: 0.0, velum: 0.0, pharynx: 0.0 },
  },
  q: {
    symbol: "q", trHint: "AR ق", group: "plosive", descTr: "Ötümsüz küçükdil patlayıcısı (AR qaf)",
    durMs: 96, voiced: 0.0, f: [460, 1020, 2240, 3340, 4240], b: [145, 200, 255, 325, 405],
    nasal: 0.0, frication: 0.72, fricFreq: 1300, fricBw: 1100, plosive: true,
    anatomy: { tongueH: 0.60, tongueF: -0.88, jaw: 0.28, lips: 0.0, velum: 0.0, pharynx: -0.55 },
  },
  ʕ: {
    symbol: "ʕ", trHint: "AR ع", group: "fricative", descTr: "Ötümlü farengeal sürtünmeli (AR ayın)",
    durMs: 102, voiced: 0.88, f: [680, 1180, 2400, 3360, 4260], b: [140, 200, 255, 325, 405],
    nasal: 0.0, frication: 0.35, fricFreq: 1450, fricBw: 1300, plosive: false,
    anatomy: { tongueH: -0.35, tongueF: -0.82, jaw: 0.56, lips: 0.0, velum: 0.0, pharynx: 0.90 },
  },
  ħ: {
    symbol: "ħ", trHint: "AR ح", group: "fricative", descTr: "Ötümsüz farengeal sürtünmeli (AR ha)",
    durMs: 104, voiced: 0.0, f: [650, 1280, 2420, 3380, 4280], b: [175, 240, 295, 355, 435],
    nasal: 0.0, frication: 0.88, fricFreq: 1750, fricBw: 1800, plosive: false,
    anatomy: { tongueH: -0.25, tongueF: -0.78, jaw: 0.52, lips: 0.0, velum: 0.0, pharynx: 0.85 },
  },
  ʔ: {
    symbol: "ʔ", trHint: "glottal", group: "plosive", descTr: "Gırtlak (glottal) durak (AR hemze)",
    durMs: 68, voiced: 0.0, f: [500, 1480, 2480, 3420, 4320], b: [160, 220, 280, 340, 420],
    nasal: 0.0, frication: 0.25, fricFreq: 1200, fricBw: 1200, plosive: true,
    anatomy: { tongueH: 0.0, tongueF: 0.0, jaw: 0.32, lips: 0.0, velum: 0.0, pharynx: 0.15 },
  },
  ts: {
    symbol: "ts", trHint: "DE/IT z", group: "affricate", descTr: "Ötümsüz dişyuvası patlamalı-sürtünmelisi",
    durMs: 112, voiced: 0.0, f: [360, 1740, 2620, 3580, 4480], b: [155, 215, 270, 335, 415],
    nasal: 0.0, frication: 0.94, fricFreq: 5200, fricBw: 1900, plosive: true,
    anatomy: { tongueH: 0.74, tongueF: 0.84, jaw: 0.14, lips: -0.20, velum: 0.0, pharynx: 0.12 },
  },
  dz: {
    symbol: "dz", trHint: "IT z", group: "affricate", descTr: "Ötümlü dişyuvası patlamalı-sürtünmelisi",
    durMs: 102, voiced: 0.76, f: [290, 1680, 2560, 3520, 4420], b: [135, 195, 250, 320, 400],
    nasal: 0.0, frication: 0.64, fricFreq: 4900, fricBw: 1900, plosive: true,
    anatomy: { tongueH: 0.74, tongueF: 0.84, jaw: 0.14, lips: -0.20, velum: 0.0, pharynx: 0.12 },
  },
  ɕ: {
    symbol: "ɕ", trHint: "JA sh", group: "fricative", descTr: "Ötümsüz dişyuvası-damak sürtünmelisi (JA)",
    durMs: 104, voiced: 0.0, f: [350, 2020, 2780, 3550, 4450], b: [155, 220, 275, 335, 415],
    nasal: 0.0, frication: 0.92, fricFreq: 3550, fricBw: 1550, plosive: false,
    anatomy: { tongueH: 0.76, tongueF: 0.68, jaw: 0.18, lips: -0.10, velum: 0.0, pharynx: 0.12 },
  },
  ʑ: {
    symbol: "ʑ", trHint: "JA j", group: "fricative", descTr: "Ötümlü dişyuvası-damak sürtünmelisi (JA)",
    durMs: 92, voiced: 0.75, f: [300, 1980, 2740, 3500, 4400], b: [130, 195, 250, 320, 400],
    nasal: 0.0, frication: 0.64, fricFreq: 3350, fricBw: 1500, plosive: false,
    anatomy: { tongueH: 0.76, tongueF: 0.68, jaw: 0.18, lips: -0.10, velum: 0.0, pharynx: 0.12 },
  },
};

export const LANGUAGES = {
  tr: {
    id: "tr",
    name: "Türkçe",
    sample: "Merhaba dünya! Bugün saat 14:30'da %40 artışla kâğıt, ağaç, çocuk, şehir ve gölge konuştuk?",
    extraVowels: [],
    extraConsonants: [],
  },
  en: {
    id: "en",
    name: "English",
    sample: "Hello world! This voice synthesizer can speak English with custom formants.",
    extraVowels: ["ɪ", "ʊ", "æ", "ʌ", "ɔ", "ə", "ɜ"],
    extraConsonants: ["θ", "ð", "ɹ", "w"],
  },
  de: {
    id: "de",
    name: "Deutsch",
    sample: "Hallo Welt! Schöne Grüße aus dem Sprachlabor mit klaren Formanten.",
    extraVowels: ["ø", "ə", "ɐ", "ɔ", "ɪ", "ʊ"],
    extraConsonants: ["x", "ç", "ʁ", "ts"],
  },
  es: {
    id: "es",
    name: "Español",
    sample: "¡Hola mundo! Esta voz española cambia los formantes y el tono.",
    extraVowels: [],
    extraConsonants: ["ɲ", "ʎ", "r", "x", "θ"],
  },
  fr: {
    id: "fr",
    name: "Français",
    sample: "Bonjour le monde ! Une voix française avec des voyelles nasales.",
    extraVowels: ["ø", "ə", "ɔ", "ɑ̃", "ɛ̃", "ɔ̃"],
    extraConsonants: ["ʁ", "ɲ", "w"],
  },
  it: {
    id: "it",
    name: "Italiano",
    sample: "Ciao mondo! Questa voce italiana controlla i formanti in tempo reale.",
    extraVowels: ["ɔ"],
    extraConsonants: ["ʎ", "ɲ", "ts", "dz", "r"],
  },
  ja: {
    id: "ja",
    name: "Japonca (Romaji)",
    sample: "Konnichiwa sekai! Watashi wa nihongo no onsei desu.",
    extraVowels: [],
    extraConsonants: ["ɕ", "ʑ", "ts", "w"],
  },
  ar: {
    id: "ar",
    name: "Arapça",
    sample: "مرحبا بالعالم! هذا صوت عربي بالتحكم في الفورمانت.",
    extraVowels: [],
    extraConsonants: ["q", "ʕ", "ħ", "ʔ", "x", "ʁ", "θ", "ð", "w", "r"],
  },
};

export const VOWEL_LIST = ["i", "y", "ɯ", "u", "e", "ɛ", "œ", "o", "a", "ɑ"];
export const ALL_VOWEL_LIST = [...VOWEL_LIST, "ɪ", "ʊ", "æ", "ʌ", "ɔ", "ə", "ɜ", "ø", "ɐ", "ɑ̃", "ɛ̃", "ɔ̃"];

export const CONSONANT_GROUPS = [
  { id: "plosive", label: "Patlayıcılar", items: ["p", "b", "t", "d", "k", "ɡ", "c", "ɟ"] },
  { id: "affricate", label: "Patlamalı-Sürtünmeli", items: ["tʃ", "dʒ"] },
  { id: "fricative", label: "Sürtünmeliler", items: ["f", "v", "s", "z", "ʃ", "ʒ", "h"] },
  { id: "nasal", label: "Genizliler", items: ["m", "n", "ŋ"] },
  { id: "liquid", label: "Akıcı / Yarı Ünlü", items: ["l", "ɫ", "ɾ", "j", "ɰ"] },
];

export const ALL_CONSONANT_GROUPS = [
  { id: "plosive", label: "Patlayıcılar", items: ["p", "b", "t", "d", "k", "ɡ", "c", "ɟ", "q", "ʔ"] },
  { id: "affricate", label: "Patlamalı-Sürtünmeli", items: ["tʃ", "dʒ", "ts", "dz"] },
  { id: "fricative", label: "Sürtünmeliler", items: ["f", "v", "θ", "ð", "s", "z", "ʃ", "ʒ", "ɕ", "ʑ", "ç", "x", "ʁ", "ħ", "ʕ", "h"] },
  { id: "nasal", label: "Genizliler", items: ["m", "n", "ɲ", "ŋ"] },
  { id: "liquid", label: "Akıcı / Yarı Ünlü", items: ["l", "ɫ", "ʎ", "ɾ", "r", "ɹ", "w", "j", "ɰ"] },
];

export function getKeyboardLayout(mode = "tr", lang = "tr") {
  if (mode === "all") {
    return { vowels: ALL_VOWEL_LIST, groups: ALL_CONSONANT_GROUPS };
  }
  if (mode === "lang" && lang !== "tr" && LANGUAGES[lang]) {
    const info = LANGUAGES[lang];
    const groups = CONSONANT_GROUPS.map((g) => ({ ...g, items: [...g.items] }));
    if (info.extraConsonants.length) {
      groups.push({ id: `extra_${lang}`, label: `${info.name} Ek Sesler`, items: info.extraConsonants });
    }
    return { vowels: [...VOWEL_LIST, ...info.extraVowels], groups };
  }
  return { vowels: VOWEL_LIST, groups: CONSONANT_GROUPS };
}

const _TR_ONES = [
  "", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz",
  "on", "on bir", "on iki", "on üç", "on dört", "on beş", "on altı",
  "on yedi", "on sekiz", "on dokuz",
];
const _TR_TENS = { 2: "yirmi", 3: "otuz", 4: "kırk", 5: "elli", 6: "altmış", 7: "yetmiş", 8: "seksen", 9: "doksan" };
const _TR_HARD = new Set(["f", "s", "t", "k", "ç", "ş", "h", "p"]);

function _underThousand(n) {
  if (n === 0) return "";
  const h = Math.floor(n / 100);
  const r = n % 100;
  const parts = [];
  if (h) parts.push(h === 1 ? "yüz" : `${_TR_ONES[h]} yüz`);
  if (r) {
    if (r < 20) parts.push(_TR_ONES[r]);
    else {
      const t = Math.floor(r / 10);
      const o = r % 10;
      parts.push(_TR_TENS[t]);
      if (o) parts.push(_TR_ONES[o]);
    }
  }
  return parts.join(" ");
}

function _numberToTr(n) {
  if (!Number.isFinite(n) || n === 0) return "sıfır";
  const sign = n < 0 ? "eksi " : "";
  let x = Math.abs(Math.floor(n));
  const groups = [];
  for (const [val, name] of [[1e9, "milyar"], [1e6, "milyon"], [1000, "bin"]]) {
    if (x >= val) {
      const q = Math.floor(x / val);
      x %= val;
      groups.push(q === 1 ? (name === "bin" ? "bin" : `bir ${name}`) : `${_numberToTr(q)} ${name}`);
    }
  }
  if (x) groups.push(_underThousand(x));
  return sign + groups.join(" ");
}

function _hardenSuffix(spoken, sep, suf) {
  const s = spoken.trim().toLowerCase();
  let fixed = suf;
  if (s && _TR_HARD.has(s[s.length - 1]) && (suf[0] === "d" || suf[0] === "D")) {
    fixed = (suf[0] === "d" ? "t" : "T") + suf.slice(1);
  }
  return `${spoken} ${fixed}`;
}

export function normalizeTurkishText(text) {
  let out = String(text || "").replace(/\s+/g, " ").trim();
  // Saat: 14:30'da -> on dört buçuk ta
  out = out.replace(/\b([01]?\d|2[0-3]):([0-5]\d)(?:(['’])([A-Za-zÇĞİÖŞÜçğıöşü]+))?/g, (_, hh, mm, sep, suf) => {
    const h = parseInt(hh, 10);
    const m = parseInt(mm, 10);
    let spoken = _numberToTr(h);
    if (m === 30) spoken = `${spoken} buçuk`;
    else if (m === 15) spoken = `${spoken} on beş`;
    else if (m !== 0) spoken = `${spoken} ${_numberToTr(m)}`;
    return sep && suf ? _hardenSuffix(spoken, sep, suf) : spoken;
  });
  // Yüzde: %40
  out = out.replace(/%\s?(\d+(?:[.,]\d+)?)/g, (_, num) => {
    const clean = num.replace(",", ".");
    if (clean.includes(".")) {
      const [w, f] = clean.split(".");
      return `yüzde ${_numberToTr(parseInt(w, 10))} virgül ${f.split("").map((d) => _numberToTr(parseInt(d, 10))).join(" ")}`;
    }
    return `yüzde ${_numberToTr(parseInt(clean, 10))}`;
  });
  // Binlik ayraç: 1.250
  out = out.replace(/\b(\d{1,3}(?:\.\d{3})+)\b/g, (m) => m.replace(/\./g, ""));
  // Ondalık: 3,5 veya 3.5
  out = out.replace(/\b(\d+)[.,](\d+)\b/g, (_, w, f) => {
    if (f === "5") return `${_numberToTr(parseInt(w, 10))} buçuk`;
    return `${_numberToTr(parseInt(w, 10))} virgül ${f.split("").map((d) => _numberToTr(parseInt(d, 10))).join(" ")}`;
  });
  // Tam sayılar
  out = out.replace(/\b\d+\b/g, (m) => _numberToTr(parseInt(m, 10)));
  return out;
}

const FRONT_VOWELS = new Set(["e", "i", "ö", "ü", "î", "é"]);
const BACK_VOWELS = new Set(["a", "ı", "o", "u", "â", "û"]);

function _wordToIpa(word) {
  const w = word.toLocaleLowerCase("tr-TR");
  let out = "";
  const isVowel = (ch) => FRONT_VOWELS.has(ch) || BACK_VOWELS.has(ch);

  const nearbyFront = (idx) => {
    const next = w[idx + 1];
    const prev = w[idx - 1];
    if (next === "â" || next === "î" || next === "û") return true;
    if (next && FRONT_VOWELS.has(next)) return true;
    if (next && BACK_VOWELS.has(next)) return false;
    if (prev && FRONT_VOWELS.has(prev)) return true;
    if (prev && BACK_VOWELS.has(prev)) return false;
    return false;
  };

  for (let i = 0; i < w.length; i++) {
    const ch = w[i];
    const prev = w[i - 1] || "";
    const next = w[i + 1] || "";
    switch (ch) {
      case "a": out += "a"; break;
      case "â": out += "ɑː"; break;
      case "e": out += "e"; break;
      case "ı": out += "ɯ"; break;
      case "i": out += "i"; break;
      case "î": out += "iː"; break;
      case "o": out += "o"; break;
      case "ö": out += "œ"; break;
      case "u": out += "u"; break;
      case "û": out += "uː"; break;
      case "ü": out += "y"; break;
      case "b": out += "b"; break;
      case "c": out += "dʒ"; break;
      case "ç": out += "tʃ"; break;
      case "d": out += "d"; break;
      case "f": out += "f"; break;
      case "g": out += nearbyFront(i) ? "ɟ" : "ɡ"; break;
      case "ğ":
        if (isVowel(prev) && isVowel(next) && FRONT_VOWELS.has(prev) && FRONT_VOWELS.has(next)) {
          out += "j";
        } else if (isVowel(prev)) {
          out += "ː";
        } else {
          out += "ɰ";
        }
        break;
      case "h": out += "h"; break;
      case "j": out += "ʒ"; break;
      case "k": out += nearbyFront(i) ? "c" : "k"; break;
      case "l": out += nearbyFront(i) ? "l" : "ɫ"; break;
      case "m": out += "m"; break;
      case "n": out += (next === "k" || next === "g") ? "ŋ" : "n"; break;
      case "p": out += "p"; break;
      case "r": out += "ɾ"; break;
      case "s": out += "s"; break;
      case "ş": out += "ʃ"; break;
      case "t": out += "t"; break;
      case "v": out += "v"; break;
      case "y": out += "j"; break;
      case "z": out += "z"; break;
      default: break;
    }
  }
  return out;
}

export function turkishTextToIpa(rawText) {
  const norm = normalizeTurkishText(rawText);
  const parts = norm.split(/(\s+|[.,!?;:…—–]+)/);
  let out = "";
  for (const part of parts) {
    if (!part) continue;
    if (/^\s+$/.test(part)) {
      out += " ";
    } else if (/^[.,!?;:…—–]+$/.test(part)) {
      out += part;
    } else {
      const cleaned = part.replace(/['’"“”()[\]{}]/g, "");
      if (cleaned) out += _wordToIpa(cleaned);
    }
  }
  return out.replace(/\s+/g, " ").trim();
}

const EN_LEXICON = {
  the: "ðə", this: "ðɪs", that: "ðæt", these: "ðiːz", those: "ðoʊz",
  hello: "həloʊ", hi: "haɪ", world: "wɜːld", voice: "vɔɪs", voices: "vɔɪsɪz",
  synthesizer: "sɪnθəsaɪzə", synth: "sɪnθ", speech: "spiːtʃ", sound: "saʊnd",
  can: "kæn", speak: "spiːk", english: "ɪŋɡlɪʃ", turkish: "tɜːkɪʃ",
  with: "wɪð", without: "wɪðaʊt", custom: "kʌstəm", formants: "fɔːmənts", formant: "fɔːmənt",
  you: "juː", your: "jɔːɹ", are: "ɑːɹ", is: "ɪz", was: "wɒz", were: "wɜːɹ",
  what: "wʌt", how: "haʊ", who: "huː", where: "weəɹ", when: "wen", why: "waɪ",
  water: "wɔːtəɹ", mother: "mʌðəɹ", father: "fɑːðəɹ", child: "tʃaɪld",
  woman: "wʊmən", man: "mæn", good: "ɡʊd", morning: "mɔːnɪŋ", night: "naɪt",
  time: "taɪm", music: "mjuːzɪk", think: "θɪŋk", three: "θɹiː", thank: "θæŋk",
  thanks: "θæŋks", please: "pliːz", yes: "jes", no: "noʊ", and: "ænd", but: "bʌt",
  for: "fɔːɹ", from: "fɹʌm", have: "hæv", has: "hæz", make: "meɪk", new: "njuː",
  love: "lʌv", life: "laɪf", people: "piːpəl", audio: "ɔːdioʊ", test: "test",
};

function _enWordToIpa(word) {
  const low = word.toLowerCase();
  if (EN_LEXICON[low]) return EN_LEXICON[low];
  let s = low;
  if (s.length > 3 && s.endsWith("e") && !/[aeiou]e$/.test(s)) s = s.slice(0, -1);
  return s
    .replace(/tion\b/g, "ʃən")
    .replace(/ing\b/g, "ɪŋ")
    .replace(/tch/g, "tʃ")
    .replace(/th/g, "θ")
    .replace(/sh/g, "ʃ")
    .replace(/ch/g, "tʃ")
    .replace(/ph/g, "f")
    .replace(/ng/g, "ŋ")
    .replace(/qu/g, "kw")
    .replace(/ee|ea/g, "iː")
    .replace(/oo/g, "uː")
    .replace(/ou|ow/g, "aʊ")
    .replace(/oi|oy/g, "ɔɪ")
    .replace(/ai|ay/g, "eɪ")
    .replace(/r/g, "ɹ")
    .replace(/c(?=[eiy])/g, "s")
    .replace(/c/g, "k")
    .replace(/y\b/g, "i")
    .replace(/a/g, "æ")
    .replace(/u/g, "ʌ")
    .replace(/o/g, "ɔ");
}

function _deWordToIpa(word) {
  return word.toLowerCase()
    .replace(/sch/g, "ʃ")
    .replace(/([aou])ch/g, "$1x")
    .replace(/ch/g, "ç")
    .replace(/ei|ai/g, "aɪ")
    .replace(/eu|äu/g, "ɔʏ")
    .replace(/ie/g, "iː")
    .replace(/ä/g, "ɛ")
    .replace(/ö/g, "ø")
    .replace(/ü/g, "y")
    .replace(/ß/g, "s")
    .replace(/z/g, "ts")
    .replace(/v/g, "f")
    .replace(/w/g, "v")
    .replace(/j/g, "j")
    .replace(/r/g, "ʁ")
    .replace(/er\b/g, "ɐ");
}

function _esWordToIpa(word) {
  return word.toLowerCase()
    .replace(/ñ/g, "ɲ")
    .replace(/ll/g, "ʎ")
    .replace(/ch/g, "tʃ")
    .replace(/rr/g, "r")
    .replace(/qu/g, "k")
    .replace(/ge/g, "xe")
    .replace(/gi/g, "xi")
    .replace(/ce/g, "θe")
    .replace(/ci/g, "θi")
    .replace(/z/g, "θ")
    .replace(/j/g, "x")
    .replace(/h/g, "")
    .replace(/v/g, "b")
    .replace(/r/g, "ɾ")
    .replace(/c/g, "k");
}

function _frWordToIpa(word) {
  let s = word.toLowerCase();
  if (s.length > 2) s = s.replace(/[stdxpze]\b/g, "");
  return s
    .replace(/eau|au/g, "o")
    .replace(/ou/g, "u")
    .replace(/œu|eu/g, "ø")
    .replace(/ain|ein|in|im/g, "ɛ̃")
    .replace(/an|am|en|em/g, "ɑ̃")
    .replace(/on|om/g, "ɔ̃")
    .replace(/ai|ei/g, "ɛ")
    .replace(/ch/g, "ʃ")
    .replace(/gn/g, "ɲ")
    .replace(/u/g, "y")
    .replace(/r/g, "ʁ")
    .replace(/c(?=[eiy])/g, "s")
    .replace(/c/g, "k")
    .replace(/j/g, "ʒ");
}

function _itWordToIpa(word) {
  return word.toLowerCase()
    .replace(/gli/g, "ʎ")
    .replace(/gn/g, "ɲ")
    .replace(/sce/g, "ʃe")
    .replace(/sci/g, "ʃi")
    .replace(/ce/g, "tʃe")
    .replace(/ci/g, "tʃi")
    .replace(/ge/g, "dʒe")
    .replace(/gi/g, "dʒi")
    .replace(/ch/g, "k")
    .replace(/gh/g, "ɡ")
    .replace(/z/g, "ts")
    .replace(/r/g, "ɾ")
    .replace(/c/g, "k");
}

function _jaWordToIpa(word) {
  return word.toLowerCase()
    .replace(/sh/g, "ɕ")
    .replace(/ch/g, "tʃ")
    .replace(/ts/g, "ts")
    .replace(/j/g, "dʒ")
    .replace(/r/g, "ɾ")
    .replace(/y/g, "j")
    .replace(/aa/g, "aː")
    .replace(/ii/g, "iː")
    .replace(/uu/g, "uː")
    .replace(/ee/g, "eː")
    .replace(/oo/g, "oː");
}

const AR_MAP = {
  "ا": "aː", "أ": "ʔa", "إ": "ʔi", "آ": "ʔaː", "ة": "a", "ى": "aː",
  "ب": "b", "ت": "t", "ث": "θ", "ج": "dʒ", "ح": "ħ", "خ": "x",
  "د": "d", "ذ": "ð", "ر": "r", "ز": "z", "س": "s", "ش": "ʃ",
  "ص": "s", "ض": "d", "ط": "t", "ظ": "ð", "ع": "ʕ", "غ": "ʁ",
  "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n",
  "ه": "h", "و": "w", "ي": "j", "ء": "ʔ", "َ": "a", "ِ": "i", "ُ": "u",
};

function _arWordToIpa(word) {
  if (/[\u0600-\u06FF]/.test(word)) {
    let out = "";
    for (const ch of word) out += AR_MAP[ch] ?? "";
    return out;
  }
  return _wordToIpa(word);
}

const G2P_BY_LANG = {
  en: _enWordToIpa,
  de: _deWordToIpa,
  es: _esWordToIpa,
  fr: _frWordToIpa,
  it: _itWordToIpa,
  ja: _jaWordToIpa,
  ar: _arWordToIpa,
};

export function textToIpa(rawText, lang = "tr") {
  if (!lang || lang === "tr") return turkishTextToIpa(rawText);
  const fn = G2P_BY_LANG[lang] || _enWordToIpa;
  const parts = String(rawText || "").replace(/\s+/g, " ").trim().split(/(\s+|[.,!?;:…—–¡¿]+)/);
  let out = "";
  for (const part of parts) {
    if (!part) continue;
    if (/^\s+$/.test(part)) out += " ";
    else if (/^[.,!?;:…—–]+$/.test(part)) out += part;
    else if (/^[¡¿]+$/.test(part)) continue;
    else {
      const cleaned = part.replace(/['’"“”()[\]{}]/g, "");
      if (cleaned) out += fn(cleaned);
    }
  }
  return out.replace(/\s+/g, " ").trim();
}

const MULTI_CHAR_SYMBOLS = ["tʃ", "dʒ", "ts", "dz", "ɑ̃", "ɛ̃", "ɔ̃"];

/**
 * IPA dizgisini sentezlenebilir olay listesine dönüştürür:
 * { type: "phoneme", symbol, spec, durScale, stressed } |
 * { type: "space" } |
 * { type: "punct", char, pauseMs }
 */
export function tokenizeIpa(ipaText) {
  const s = String(ipaText || "").replace(/\//g, "").trim();
  const tokens = [];
  let stressNext = false;

  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch === "ˈ" || ch === "ˌ") {
      stressNext = true;
      continue;
    }
    if (ch === "ː") {
      const last = [...tokens].reverse().find((t) => t.type === "phoneme");
      if (last && last.spec.group === "vowel") {
        last.durScale = Math.min(2.2, last.durScale * 1.65);
      }
      continue;
    }
    if (/\s/.test(ch)) {
      if (tokens.length && tokens[tokens.length - 1].type === "phoneme") {
        tokens.push({ type: "space" });
      }
      continue;
    }
    if (/[.,!?;:…—–]/.test(ch)) {
      const pauseMs = /[!?…]/.test(ch) ? 440 : ch === "." ? 380 : /[:;]/.test(ch) ? 260 : 210;
      tokens.push({ type: "punct", char: ch, pauseMs });
      continue;
    }

    const two = s.slice(i, i + 2);
    let sym = null;
    if (MULTI_CHAR_SYMBOLS.includes(two) && PHONEMES[two]) {
      sym = two;
      i += 1;
    } else if (ch === "g" && PHONEMES["ɡ"]) {
      sym = "ɡ";
    } else if (PHONEMES[ch]) {
      sym = ch;
    }

    if (sym) {
      tokens.push({
        type: "phoneme",
        symbol: sym,
        spec: PHONEMES[sym],
        durScale: stressNext ? 1.15 : 1.0,
        stressed: stressNext,
      });
      stressNext = false;
    }
  }
  return tokens;
}
