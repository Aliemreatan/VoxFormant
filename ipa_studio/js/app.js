import {
  LANGUAGES,
  PHONEMES,
  getKeyboardLayout,
  textToIpa,
} from "./turkish_ipa.js";
import {
  DEFAULT_PRESETS,
  computeEffectiveFormants,
  encodeWavPcm16,
  exportTimelineCsv,
  exportTimelineJson,
  synthesizeIpaAsync,
  synthesizeSinglePhoneme,
} from "./klatt_dsp.js";
import {
  deleteCustomPreset,
  deleteRecording,
  listRecordings,
  loadCustomPresets,
  saveCustomPreset,
  saveRecording,
} from "./storage.js";
import { VocalTractUI } from "./vocal_tract_ui.js";

const state = {
  activePresetId: "kadin",
  basePersonaId: "kadin",
  activeSymbol: "a",
  activeLang: "tr",
  activeEngine: "neural",
  activeEmotion: "dogal",
  qualitySteps: 12,
  carrierVowel: "a",
  syllableFrame: "vcv",
  keyAudioMode: "ipa_vits",
  lastAutoIpa: "",
  syllableCache: new Map(),
  neuralAvailable: null,
  ipaKeyMode: "tr",
  params: { ...DEFAULT_PRESETS.kadin },
  customPresets: loadCustomPresets(),
  liveActive: false,
  audioCtx: null,
  workletNode: null,
  lastRecord: null,
  currentAudioUrl: null,
  recordings: [],
};

const $ = (id) => document.getElementById(id);

function allPresets() {
  return { ...DEFAULT_PRESETS, ...state.customPresets };
}

function formatParamValue(key, v) {
  const n = Number(v);
  if (key === "f0") return `${Math.round(n)} Hz`;
  if (key.endsWith("Offset")) return `${Math.round(n)} Hz`;
  if (key === "formantScale" || key === "bwScale" || key === "rate") return `${n.toFixed(2)}×`;
  if (key === "larynxHeight") return `${n >= 0 ? "+" : ""}${n.toFixed(2)}`;
  return n.toFixed(2);
}

function syncSlidersFromParams() {
  document.querySelectorAll('input[type="range"][data-param]').forEach((el) => {
    const key = el.dataset.param;
    if (key in state.params) {
      el.value = String(state.params[key]);
      const out = $(`out_${key}`);
      if (out) out.textContent = formatParamValue(key, state.params[key]);
      const pct = ((Number(el.value) - Number(el.min)) / (Number(el.max) - Number(el.min))) * 100;
      el.style.setProperty("--progress", `${pct.toFixed(1)}%`);
    }
  });
}

function updatePresetButtons() {
  const bar = $("presetBar");
  bar.innerHTML = "";
  Object.values(DEFAULT_PRESETS).forEach((p) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `preset-btn${state.activePresetId === p.id ? " active" : ""}`;
    b.textContent = p.name;
    b.title = p.desc;
    b.addEventListener("click", () => applyPreset(p.id));
    bar.appendChild(b);
  });

  const cbar = $("customPresetBar");
  cbar.innerHTML = "";
  Object.values(state.customPresets).forEach((p) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `preset-btn${state.activePresetId === p.id ? " active" : ""}`;
    b.innerHTML = `<span>${p.name}</span> <span aria-label="Sil" data-del="${p.id}">×</span>`;
    b.addEventListener("click", (ev) => {
      if (ev.target.dataset && ev.target.dataset.del) {
        state.customPresets = deleteCustomPreset(ev.target.dataset.del);
        updatePresetButtons();
        return;
      }
      applyPreset(p.id);
    });
    cbar.appendChild(b);
  });
}

function applyPreset(id) {
  const p = allPresets()[id];
  if (!p) return;
  state.activePresetId = id;
  if (id in DEFAULT_PRESETS) {
    state.basePersonaId = id;
  } else if (p.basePersonaId && p.basePersonaId in DEFAULT_PRESETS) {
    state.basePersonaId = p.basePersonaId;
  }
  state.params = { ...DEFAULT_PRESETS.kadin, ...p };
  syncSlidersFromParams();
  updatePresetButtons();
  refreshVisuals();
}

function getEffectiveState() {
  const spec = PHONEMES[state.activeSymbol] || PHONEMES.a;
  const eff = computeEffectiveFormants(spec, state.params);
  return { spec, eff, anatomy: spec.anatomy, params: state.params, symbol: state.activeSymbol };
}

function formatConsonantSyllable(sym) {
  const v = state.carrierVowel || "a";
  if (state.syllableFrame === "cv") return `${sym}·${v}`;
  if (state.syllableFrame === "vc") return `${v}·${sym}`;
  return `${v}·${sym}·${v}`;
}

const CLEAN_TR_CONS_LABEL = {
  k: "k",
  c: "k",
  ɡ: "g",
  ɟ: "g",
  l: "l",
  ɫ: "l",
  ŋ: "n",
  ɰ: "ğ",
};

function formatConsonantSub(sym) {
  const spec = PHONEMES[sym];
  const vSpec = PHONEMES[state.carrierVowel] || PHONEMES.a;
  const vLbl = vSpec.trHint || state.carrierVowel;
  const cLbl = CLEAN_TR_CONS_LABEL[sym] || (spec ? spec.trHint : sym);
  if (state.syllableFrame === "cv") return `${cLbl}${vLbl}`;
  if (state.syllableFrame === "vc") return `${vLbl}${cLbl}`;
  return `${vLbl}${cLbl}${vLbl}`;
}

function syncCarrierPills() {
  document.querySelectorAll(".carrier-pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.carrier === state.carrierVowel);
  });
  document.querySelectorAll(".ipa-key[data-group='consonant']").forEach((btn) => {
    const sym = btn.dataset.symbol;
    const sub = btn.querySelector(".sub");
    if (sub && sym) sub.textContent = formatConsonantSub(sym);
  });
}

function pushToWorklet(forceActive = null) {
  if (!state.workletNode) return;
  const { spec, eff } = getEffectiveState();
  // Canlı modda ünsüz seçiliyken sürekli vızıltıda takılı kalmasın: bağlı ünlüye sabitle
  const liveSpec = spec.group === "vowel" ? spec : (PHONEMES[state.carrierVowel] || PHONEMES.a);
  const liveEff = spec.group === "vowel" ? eff : computeEffectiveFormants(liveSpec, state.params);
  state.workletNode.port.postMessage({
    active: forceActive !== null ? forceActive : state.liveActive,
    f0: Number(state.params.f0),
    f: liveEff.f,
    b: liveEff.b,
    velum: liveEff.velum,
    breathiness: Number(state.params.breathiness),
    tenseness: Number(state.params.tenseness),
    tilt: Number(state.params.spectralTilt),
    voicingGain: Number(state.params.voicingGain) * Math.max(0.25, liveSpec.voiced),
    frication: spec.group === "vowel" ? spec.frication : 0,
    fricFreq: liveSpec.fricFreq,
    fricBw: liveSpec.fricBw,
  });
}

function refreshVisuals() {
  const cur = getEffectiveState();
  if (cur.spec.group === "vowel") {
    $("activePhonemeBadge").textContent = `/${cur.symbol}/ · ${cur.spec.descTr}`;
  } else {
    $("activePhonemeBadge").textContent = `/${formatConsonantSyllable(cur.symbol)}/ · ${cur.spec.descTr} (bağlı ünlü: /${state.carrierVowel}/)`;
  }
  $("liveHzReadout").textContent = `F1:${Math.round(cur.eff.f[0])} F2:${Math.round(cur.eff.f[1])} F3:${Math.round(cur.eff.f[2])}`;

  const vals = [
    ["F0", `${Math.round(state.params.f0)} Hz`],
    ["F1", `${Math.round(cur.eff.f[0])} Hz`],
    ["F2", `${Math.round(cur.eff.f[1])} Hz`],
    ["F3", `${Math.round(cur.eff.f[2])} Hz`],
    ["F4", `${Math.round(cur.eff.f[3])} Hz`],
    ["F5", `${Math.round(cur.eff.f[4])} Hz`],
  ];
  $("formantReadout").innerHTML = vals
    .map(([k, v]) => `<div class="fpill"><span>${k}</span><strong>${v}</strong></div>`)
    .join("");

  tractUI.render(cur);
  pushToWorklet();
}

async function ensureAudioCtx() {
  if (!state.audioCtx) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    state.audioCtx = new AudioCtx();
  }
  if (state.audioCtx.state === "suspended") await state.audioCtx.resume();
  return state.audioCtx;
}

async function toggleLiveVoice() {
  const btn = $("btnLiveToggle");
  if (!state.liveActive) {
    try {
      const ctx = await ensureAudioCtx();
      if (!state.workletNode) {
        await ctx.audioWorklet.addModule("js/live_worklet.js");
        state.workletNode = new AudioWorkletNode(ctx, "live-vocal-processor");
        state.workletNode.connect(ctx.destination);
      }
      state.liveActive = true;
      btn.setAttribute("aria-pressed", "true");
      btn.textContent = "Canlı Sesi Durdur";
      pushToWorklet(true);
    } catch (err) {
      setStatus(`Canlı ses açılamadı: ${err.message}`);
    }
  } else {
    state.liveActive = false;
    btn.setAttribute("aria-pressed", "false");
    btn.textContent = "Canlı Sesi Başlat";
    pushToWorklet(false);
  }
}

async function playFloat32(samples, sampleRate) {
  const ctx = await ensureAudioCtx();
  const buf = ctx.createBuffer(1, samples.length, sampleRate);
  buf.copyToChannel(samples, 0);
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(ctx.destination);
  src.start();
}

async function playArrayBuffer(arrayBuf) {
  const ctx = await ensureAudioCtx();
  const copy = arrayBuf.slice(0);
  const decoded = await ctx.decodeAudioData(copy);
  const src = ctx.createBufferSource();
  src.buffer = decoded;
  src.connect(ctx.destination);
  src.start();
}

async function playKeySyllable(symbol) {
  const p = state.params;
  const eng = state.keyAudioMode === "neural" ? "voxcpm2" : "ipa_vits";
  const cacheKey = [
    eng,
    symbol,
    state.carrierVowel,
    state.syllableFrame,
    state.basePersonaId,
    state.activeEmotion,
    Math.round(Number(p.f0 || 224)),
    Number(p.formantScale || 1.15).toFixed(2),
    Number(p.larynxHeight || 0).toFixed(2),
    Number(p.breathiness || 0.14).toFixed(2),
    Number(p.rate || 1.0).toFixed(2),
  ].join("|");

  const sylDisp = formatConsonantSub(symbol);
  if (state.syllableCache.has(cacheKey)) {
    setStatus(`${eng === "ipa_vits" ? "VITS IPA" : "İnsan sesi"}: ${sylDisp} (önbellekten)`);
    await playArrayBuffer(state.syllableCache.get(cacheKey));
    return;
  }

  setStatus(`Hece hazırlanıyor: ${sylDisp} (${eng === "ipa_vits" ? "VITS IPA" : "VoxCPM2 + Praat"})...`);
  const resp = await fetch("/api/synthesize_syllable", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      symbol,
      carrierVowel: state.carrierVowel,
      frameMode: state.syllableFrame,
      engine: eng,
      presetId: state.activePresetId,
      basePersonaId: state.basePersonaId,
      emotion: state.activeEmotion,
      params: { ...state.params },
    }),
  });
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  const bin = atob(data.wavBase64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const buf = bytes.buffer;
  state.syllableCache.set(cacheKey, buf);
  const tag = eng === "ipa_vits" ? "VITS IPA" : (data.baseCached ? "Praat anlık" : "VoxCPM2 + Praat");
  setStatus(`${tag}: ${data.syllableText} (${data.durationSec} sn)`);
  await playArrayBuffer(buf);
}

function makeKeyButton(symbol) {
  const spec = PHONEMES[symbol];
  const isVowel = spec.group === "vowel";
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `ipa-key${isVowel ? " vowel" : ""}`;
  btn.dataset.symbol = symbol;
  btn.dataset.group = isVowel ? "vowel" : "consonant";
  btn.title = isVowel
    ? `${spec.descTr} (Türkçe ipucu: ${spec.trHint})`
    : `${spec.descTr} — bağlı ünlüyle çalınır`;
  btn.innerHTML = `<span class="sym">${symbol}</span><span class="sub">${isVowel ? spec.trHint : formatConsonantSub(symbol)}</span>`;
  btn.addEventListener("click", async () => {
    state.activeSymbol = symbol;
    if (isVowel && ["a", "e", "ɯ", "i", "o", "œ", "u", "y"].includes(symbol)) {
      state.carrierVowel = symbol;
      syncCarrierPills();
    }
    refreshVisuals();
    if ($("chkAppendIpa").checked) {
      const ta = $("ipaTextInput");
      ta.value = `${ta.value}${symbol}`;
    }
    if (!isVowel || !state.liveActive) {
      try {
        if (state.keyAudioMode === "klatt") {
          const res = await synthesizeSinglePhoneme(symbol, state.params, state.carrierVowel, state.syllableFrame);
          await playFloat32(res.samples, res.sampleRate);
        } else {
          await playKeySyllable(symbol);
        }
      } catch (err) {
        setStatus(`Ses hatası: ${err.message}`);
      }
    }
  });
  return btn;
}

function populateLanguageSelect() {
  const sel = $("langSelect");
  sel.innerHTML = "";
  Object.values(LANGUAGES).forEach((lang) => {
    const opt = document.createElement("option");
    opt.value = lang.id;
    opt.textContent = lang.id === "tr" ? `${lang.name} (Öncelikli)` : lang.name;
    sel.appendChild(opt);
  });
  sel.value = state.activeLang;
}

function buildIpaKeyboard() {
  const layout = getKeyboardLayout(state.ipaKeyMode, state.activeLang);
  const vWrap = $("vowelKeys");
  vWrap.innerHTML = "";
  layout.vowels.forEach((sym) => {
    if (PHONEMES[sym]) vWrap.appendChild(makeKeyButton(sym));
  });

  const cWrap = $("consonantGroups");
  cWrap.innerHTML = "";
  layout.groups.forEach((grp) => {
    const lbl = document.createElement("div");
    lbl.className = "ipa-section-label";
    lbl.textContent = grp.label;
    cWrap.appendChild(lbl);
    const grid = document.createElement("div");
    grid.className = "ipa-grid";
    grp.items.forEach((sym) => {
      if (PHONEMES[sym]) grid.appendChild(makeKeyButton(sym));
    });
    cWrap.appendChild(grid);
  });
}

function setStatus(msg) {
  $("synthStatus").textContent = msg;
}

function setExportEnabled(enabled) {
  ["btnSaveMemory", "btnDlWav", "btnDlJson", "btnDlCsv", "btnSaveDisk"].forEach((id) => {
    $(id).disabled = !enabled;
  });
}

function renderKaraoke(timeline) {
  const strip = $("karaokeStrip");
  strip.innerHTML = "";
  timeline.slice(0, 120).forEach((t, idx) => {
    const sp = document.createElement("span");
    sp.className = "k-tok";
    sp.dataset.idx = String(idx);
    sp.textContent = t.symbol;
    strip.appendChild(sp);
  });
}

function bindKaraokeSync() {
  const audio = $("audioPlayer");
  audio.addEventListener("timeupdate", () => {
    if (!state.lastRecord || !state.lastRecord.timeline) return;
    const ms = audio.currentTime * 1000;
    const strip = $("karaokeStrip");
    strip.querySelectorAll(".k-tok").forEach((el) => {
      const item = state.lastRecord.timeline[Number(el.dataset.idx)];
      if (item && ms >= item.startMs && ms <= item.endMs) el.classList.add("active");
      else el.classList.remove("active");
    });
  });
}

function base64ToBlob(b64, mime = "audio/wav") {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: mime });
}

function updateFormantReadout(af) {
  const vals = [
    ["F0", `${Math.round(af.f0 || 0)} Hz`],
    ["F1", `${Math.round(af.F1 || 0)} Hz`],
    ["F2", `${Math.round(af.F2 || 0)} Hz`],
    ["F3", `${Math.round(af.F3 || 0)} Hz`],
    ["F4", `${Math.round(af.F4 || 0)} Hz`],
    ["F5", `${Math.round(af.F5 || 0)} Hz`],
  ];
  $("formantReadout").innerHTML = vals
    .map(([k, v]) => `<div class="fpill"><span>${k}</span><strong>${v}</strong></div>`)
    .join("");
}

function updateEngineUi() {
  const isNeural = state.activeEngine === "neural";
  $("emotionSelect").disabled = !isNeural;
  if ($("qualitySelect")) $("qualitySelect").disabled = !isNeural;
}

async function checkEngineStatus() {
  try {
    const r = await fetch("/api/engine_status");
    if (!r.ok) return;
    const data = await r.json();
    state.neuralAvailable = Boolean(data.neuralAvailable);
    if (!state.neuralAvailable) {
      setStatus("VoxCPM2 dosyaları bulunamadı — anlık Klatt Lab modunu kullanabilirsiniz.");
    } else if (data.serverRunning) {
      setStatus("Hazır. Yerel VoxCPM2 insan sesi motoru çalışıyor (48 kHz).");
    } else {
      setStatus("Hazır. İlk 'Sesi Üret' tıklamasında yerel VoxCPM2 başlatılacak (~10 sn).");
    }
  } catch {
    state.neuralAvailable = false;
  }
}

async function runSynthesis() {
  const plainText = $("plainTextInput").value.trim();
  const ipa = $("ipaTextInput").value.trim() || textToIpa(plainText, state.activeLang);
  if (!$("ipaTextInput").value.trim() && ipa) $("ipaTextInput").value = ipa;

  const isNeural = state.activeEngine === "neural";
  if (isNeural && !plainText && !ipa) {
    setStatus("İnsan sesi (VoxCPM2 + Praat) modu için düz yazı veya IPA girin.");
    return;
  }
  if (!isNeural && !ipa) {
    setStatus("Önce düz yazı veya IPA girin.");
    return;
  }

  const pWrap = $("progressWrap");
  const pBar = $("synthProgress");
  const pLbl = $("progressLabel");
  pWrap.hidden = false;
  pBar.value = isNeural ? 35 : 0;
  pLbl.textContent = isNeural
    ? "VoxCPM2 + Praat TD-PSOLA doğal insan sesi ve formant üretiyor..."
    : "Sentezleniyor...";
  $("btnSynthesize").disabled = true;

  try {
    const t0 = performance.now();
    const preset = allPresets()[state.activePresetId];
    const langInfo = LANGUAGES[state.activeLang] || LANGUAGES.tr;
    const nameInput = $("recName").value.trim();

    if (state.activeEngine === "ipa_vits") {
      if (!ipa) {
        setStatus("Doğrudan IPA (VITS) modu için önce IPA metni oluşturun.");
        return;
      }
      const resp = await fetch("/api/synthesize_ipa_vits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ipaText: ipa,
          params: { ...state.params },
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || `HTTP ${resp.status}`);
      }
      const wavBlob = base64ToBlob(data.wavBase64, "audio/wav");
      if (state.currentAudioUrl) URL.revokeObjectURL(state.currentAudioUrl);
      state.currentAudioUrl = URL.createObjectURL(wavBlob);
      const player = $("audioPlayer");
      player.src = state.currentAudioUrl;
      player.play().catch(() => {});

      const af = data.avgFormants || {};
      state.lastRecord = {
        id: `rec_${Date.now()}`,
        createdAt: new Date().toISOString(),
        name: nameInput || plainText.slice(0, 38) || ipa.slice(0, 38) || "VITS IPA Kayıt",
        language: state.activeLang,
        languageName: langInfo.name,
        engine: "Doğrudan IPA (VITS)",
        engineId: "ipa_vits",
        emotion: "dogal",
        voiceProfileId: state.activePresetId,
        basePersonaId: state.basePersonaId,
        voiceProfileName: preset ? preset.name : "Özel",
        plainText,
        ipaText: ipa,
        durationSec: Number(data.durationSec || 0),
        sampleRate: Number(data.sampleRate || 48000),
        params: { ...state.params },
        avgFormants: af,
        timeline: data.timeline || [],
        wavBlob,
      };
      updateFormantReadout(af);
      $("karaokeStrip").innerHTML = "";
      pBar.value = 100;
      pLbl.textContent = "Tamamlandı!";
      setExportEnabled(true);
      setStatus(
        `VITS IPA Üretildi: ${data.durationSec} sn @ 48 kHz (${data.elapsedSec} sn) · ` +
        `Ölçülen F0=${af.f0} F1=${af.F1} F2=${af.F2} F3=${af.F3} Hz`
      );
      return;
    }

    if (isNeural) {
      const preferIpa = !plainText || (Boolean(ipa) && ipa !== state.lastAutoIpa);
      const resp = await fetch("/api/synthesize_neural", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: plainText,
          ipaText: ipa,
          preferIpa,
          language: state.activeLang,
          presetId: state.activePresetId,
          basePersonaId: state.basePersonaId,
          emotion: state.activeEmotion,
          params: { ...state.params },
          flowSteps: Number(state.qualitySteps || 12),
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || `HTTP ${resp.status}`);
      }
      const wavBlob = base64ToBlob(data.wavBase64, "audio/wav");
      if (state.currentAudioUrl) URL.revokeObjectURL(state.currentAudioUrl);
      state.currentAudioUrl = URL.createObjectURL(wavBlob);
      const player = $("audioPlayer");
      player.src = state.currentAudioUrl;
      player.play().catch(() => {});

      const af = data.avgFormants || {};
      const timeline = data.timeline || [];
      state.lastRecord = {
        id: `rec_${Date.now()}`,
        createdAt: new Date().toISOString(),
        name: nameInput || plainText.slice(0, 38) || ipa.slice(0, 38) || "VoxCPM2 Kayıt",
        language: state.activeLang,
        languageName: langInfo.name,
        engine: "VoxCPM2 + Praat",
        engineId: "neural",
        emotion: state.activeEmotion,
        voiceProfileId: state.activePresetId,
        basePersonaId: data.basePersonaId || state.basePersonaId,
        voiceProfileName: preset ? preset.name : "Özel",
        plainText,
        ipaText: ipa,
        durationSec: Number(data.durationSec || 0),
        sampleRate: Number(data.sampleRate || 48000),
        params: { ...state.params },
        avgFormants: af,
        timeline,
        wavBlob,
      };

      updateFormantReadout(af);
      $("karaokeStrip").innerHTML = "";
      pBar.value = 100;
      pLbl.textContent = "Tamamlandı!";
      setExportEnabled(true);
      const prefix = data.baseCached
        ? `Praat TD-PSOLA yeniden şekillendirdi: ${data.durationSec} sn @ 48 kHz (${data.elapsedSec} sn)`
        : `VoxCPM2 + Praat Üretildi: ${data.durationSec} sn @ 48 kHz (${data.elapsedSec} sn)`;
      setStatus(
        `${prefix} · Ölçülen F0=${af.f0} F1=${af.F1} F2=${af.F2} F3=${af.F3} Hz`
      );
      return;
    }

    const res = await synthesizeIpaAsync(ipa, { ...state.params, carrierVowel: state.carrierVowel }, (ratio, sym) => {
      const pct = Math.round(ratio * 100);
      pBar.value = pct;
      pLbl.textContent = sym ? `Sentezleniyor /${sym}/ (%${pct})` : "Tamamlanıyor...";
    });
    const wavBytes = encodeWavPcm16(res.samples, res.sampleRate);
    const wavBlob = new Blob([wavBytes], { type: "audio/wav" });

    if (state.currentAudioUrl) URL.revokeObjectURL(state.currentAudioUrl);
    state.currentAudioUrl = URL.createObjectURL(wavBlob);
    const player = $("audioPlayer");
    player.src = state.currentAudioUrl;
    player.play().catch(() => {});

    state.lastRecord = {
      id: `rec_${Date.now()}`,
      createdAt: new Date().toISOString(),
      name: nameInput || plainText.slice(0, 38) || "IPA Kayıt",
      language: state.activeLang,
      languageName: langInfo.name,
      engine: "Klatt Lab",
      engineId: "klatt",
      emotion: "dogal",
      voiceProfileId: state.activePresetId,
      voiceProfileName: preset ? preset.name : "Özel",
      plainText,
      ipaText: ipa,
      durationSec: Number(res.durationSec.toFixed(2)),
      sampleRate: res.sampleRate,
      params: { ...state.params },
      avgFormants: res.avgFormants,
      timeline: res.timeline,
      wavBlob,
    };

    renderKaraoke(res.timeline);
    setExportEnabled(true);
    const ms = Math.round(performance.now() - t0);
    setStatus(
      `Klatt Üretildi: ${res.durationSec.toFixed(2)} sn (${res.timeline.length} fonem, ${ms} ms) · ` +
      `F0=${res.avgFormants.f0} F1=${res.avgFormants.F1} F2=${res.avgFormants.F2} F3=${res.avgFormants.F3} Hz`
    );
  } catch (err) {
    setStatus(
      isNeural
        ? `VoxCPM2 hatası: ${err.message} — Hızlı deneme için motoru "Anlık IPA Lab (Klatt)" yapabilirsiniz.`
        : `Sentez hatası: ${err.message}`
    );
  } finally {
    $("btnSynthesize").disabled = false;
    setTimeout(() => { pWrap.hidden = true; }, 450);
  }
}

function downloadBlob(blob, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    URL.revokeObjectURL(a.href);
    a.remove();
  }, 500);
}

function safeFileStem(rec) {
  return (rec.name || "ipa_ses").toLowerCase().replace(/[^a-z0-9çğıöşü]+/gi, "_").replace(/^_|_$/g, "") || "ipa_ses";
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result).split(",")[1] || "");
    fr.onerror = () => reject(fr.error);
    fr.readAsDataURL(blob);
  });
}

async function saveCurrentToMemory() {
  if (!state.lastRecord) return;
  await saveRecording(state.lastRecord);
  setStatus(`Hafızaya kaydedildi: ${state.lastRecord.name}`);
  await refreshMemoryTable();
}

async function saveCurrentToDisk() {
  if (!state.lastRecord) return;
  setStatus("Diske kaydediliyor...");
  try {
    const wavBase64 = await blobToBase64(state.lastRecord.wavBlob);
    const meta = { ...state.lastRecord };
    delete meta.wavBlob;
    const resp = await fetch("/api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: state.lastRecord.name,
        wavBase64,
        csvText: exportTimelineCsv(state.lastRecord),
        metadata: meta,
      }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
    setStatus(`Diske kaydedildi: saved_sessions/${data.stem}.{wav,json,csv}`);
  } catch (err) {
    setStatus(`Disk kaydı başarısız: ${err.message}`);
  }
}

function showRecordDetail(rec) {
  $("detailDialogTitle").textContent = `${rec.name} — Akustik Veri`;
  const cleanMeta = { ...rec };
  delete cleanMeta.wavBlob;
  const engLabel = rec.engine || "Klatt Lab";
  const af = rec.avgFormants || {};
  $("detailDialogBody").innerHTML = `
    <p><strong>Motor:</strong> ${engLabel} · <strong>Profil:</strong> ${rec.voiceProfileName} · <strong>Süre:</strong> ${rec.durationSec} sn · <strong>Örnekleme:</strong> ${rec.sampleRate} Hz</p>
    <p><strong>Düz Yazı:</strong> ${rec.plainText || "—"}</p>
    <p><strong>IPA:</strong> <code>${rec.ipaText || "—"}</code></p>
    <p><strong>Ortalama Formantlar:</strong> F0=${af.f0 || 0} Hz · F1=${af.F1 || 0} · F2=${af.F2 || 0} · F3=${af.F3 || 0} · F4=${af.F4 || 0} · F5=${af.F5 || 0}</p>
    <pre>${JSON.stringify(cleanMeta, null, 2).replace(/</g, "&lt;")}</pre>
  `;
  $("detailDialog").showModal();
}

async function refreshMemoryTable() {
  state.recordings = await listRecordings();
  $("memoryCount").textContent = `${state.recordings.length} kayıt`;
  const tbody = $("memoryTableBody");
  tbody.innerHTML = "";
  if (!state.recordings.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">Henüz kayıt yok. Sesi üretip "Hafızaya Kaydet" butonuna basın.</td></tr>';
    return;
  }

  state.recordings.forEach((rec) => {
    const tr = document.createElement("tr");
    const dt = rec.createdAt ? new Date(rec.createdAt).toLocaleString("tr-TR") : "";
    const af = rec.avgFormants || {};
    const isKlatt = rec.engineId === "klatt" || (!rec.engineId && !rec.engine);
    const isVits = rec.engineId === "ipa_vits";
    const engBadge = isKlatt
      ? '<span class="engine-badge klatt">Klatt</span>'
      : isVits
        ? '<span class="engine-badge">VITS IPA</span>'
        : '<span class="engine-badge">VoxCPM2</span>';
    tr.innerHTML = `
      <td>${(rec.name || "").replace(/</g, "&lt;")}</td>
      <td>${(rec.voiceProfileName || "").replace(/</g, "&lt;")}${rec.language ? ` · ${String(rec.language).toUpperCase()}` : ""} ${engBadge}</td>
      <td class="mono">${rec.durationSec || 0} sn</td>
      <td class="mono">${af.f0 || "—"} Hz</td>
      <td class="mono">${af.F1 || "—"} / ${af.F2 || "—"} / ${af.F3 || "—"}</td>
      <td class="mono">${dt}</td>
      <td>
        <div class="row-actions">
          <button type="button" class="btn btn-xs" data-act="play">Çal</button>
          <button type="button" class="btn btn-xs" data-act="load">Ayarları Yükle</button>
          <button type="button" class="btn btn-xs" data-act="data">Veri</button>
          <button type="button" class="btn btn-xs" data-act="wav">WAV</button>
          <button type="button" class="btn btn-xs" data-act="csv">CSV</button>
          <button type="button" class="btn btn-xs btn-danger" data-act="del">Sil</button>
        </div>
      </td>
    `;
    tr.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.act;
        if (act === "play" && rec.wavBlob) {
          if (state.currentAudioUrl) URL.revokeObjectURL(state.currentAudioUrl);
          state.currentAudioUrl = URL.createObjectURL(rec.wavBlob);
          $("audioPlayer").src = state.currentAudioUrl;
          $("audioPlayer").play().catch(() => {});
        } else if (act === "load") {
          state.params = { ...DEFAULT_PRESETS.kadin, ...(rec.params || {}) };
          state.activePresetId = rec.voiceProfileId || "kadin";
          $("plainTextInput").value = rec.plainText || "";
          $("ipaTextInput").value = rec.ipaText || "";
          state.lastRecord = rec;
          syncSlidersFromParams();
          updatePresetButtons();
          refreshVisuals();
          setExportEnabled(true);
          setStatus(`Hafızadan yüklendi: ${rec.name}`);
        } else if (act === "data") {
          showRecordDetail(rec);
        } else if (act === "wav" && rec.wavBlob) {
          downloadBlob(rec.wavBlob, `${safeFileStem(rec)}.wav`);
        } else if (act === "csv") {
          downloadBlob(new Blob([exportTimelineCsv(rec)], { type: "text/csv;charset=utf-8" }), `${safeFileStem(rec)}.csv`);
        } else if (act === "del") {
          await deleteRecording(rec.id);
          await refreshMemoryTable();
        }
      });
    });
    tbody.appendChild(tr);
  });
}

// === Canvas Başlatma ===
const tractUI = new VocalTractUI({
  tractCanvas: $("tractCanvas"),
  vowelCanvas: $("vowelCanvas"),
  spectrumCanvas: $("spectrumCanvas"),
  onAnatomyDrag: (d) => {
    if (!d.dragging) {
      if (!state.liveActive) pushToWorklet(false);
      return;
    }
    if (d.zone === "tongue") {
      state.params.tongueFront = Number(d.tongueF.toFixed(2));
      state.params.tongueHeight = Number(d.tongueH.toFixed(2));
    } else if (d.zone === "velum") {
      state.params.velum = Number(d.velum.toFixed(2));
    } else if (d.zone === "larynx") {
      state.params.larynxHeight = Number(d.larynxHeight.toFixed(2));
      state.params.pharynx = Number(d.pharynx.toFixed(2));
    } else if (d.zone === "lips") {
      state.params.lips = Number(d.lips.toFixed(2));
      state.params.jaw = Number(d.jaw.toFixed(2));
    }
    state.activePresetId = "custom";
    syncSlidersFromParams();
    updatePresetButtons();
    refreshVisuals();
  },
  onVowelDrag: (d) => {
    if (!d.dragging) return;
    const base = PHONEMES[state.activeSymbol] || PHONEMES.a;
    const vtl = Number(state.params.formantScale) * (1 + 0.18 * Number(state.params.larynxHeight));
    state.params.f1Offset = Math.round(d.f1 - base.f[0] * vtl);
    state.params.f2Offset = Math.round(d.f2 - base.f[1] * vtl);
    state.activePresetId = "custom";
    syncSlidersFromParams();
    updatePresetButtons();
    refreshVisuals();
  },
});

// === Event Bağlantıları ===
document.querySelectorAll('input[type="range"][data-param]').forEach((el) => {
  el.addEventListener("input", () => {
    const key = el.dataset.param;
    state.params[key] = Number(el.value);
    const out = $(`out_${key}`);
    if (out) out.textContent = formatParamValue(key, el.value);
    const pct = ((Number(el.value) - Number(el.min)) / (Number(el.max) - Number(el.min))) * 100;
    el.style.setProperty("--progress", `${pct.toFixed(1)}%`);
    state.activePresetId = "custom";
    updatePresetButtons();
    refreshVisuals();
  });
});

$("btnLiveToggle").addEventListener("click", toggleLiveVoice);
$("btnResetParams").addEventListener("click", () => applyPreset("kadin"));
$("btnSavePreset").addEventListener("click", () => {
  const name = prompt("Özel ses profili adı:", "Benim Sesim");
  if (!name || !name.trim()) return;
  const id = `custom_${Date.now()}`;
  state.customPresets = saveCustomPreset({ ...state.params, id, basePersonaId: state.basePersonaId, name: name.trim(), desc: "Özel kaydedilmiş profil" });
  state.activePresetId = id;
  updatePresetButtons();
  setStatus(`Özel profil kaydedildi: ${name.trim()}`);
});

$("btnToIpa").addEventListener("click", () => {
  const ipa = textToIpa($("plainTextInput").value, state.activeLang);
  state.lastAutoIpa = ipa;
  $("ipaTextInput").value = ipa;
  setStatus(`[${state.activeLang.toUpperCase()}] IPA'ya çevrildi (${ipa.length} karakter).`);
});
$("engineSelect").addEventListener("change", (ev) => {
  state.activeEngine = ev.target.value;
  updateEngineUi();
  const msgMap = {
    neural: "Motor: VoxCPM2 48 kHz + Praat TD-PSOLA (En Doğal)",
    ipa_vits: "Motor: Doğrudan IPA Nöral (VITS + Praat · Anlık)",
    klatt: "Motor: Anlık IPA Lab (Klatt — tarayıcı içi)",
  };
  setStatus(msgMap[state.activeEngine] || "");
});
$("emotionSelect").addEventListener("change", (ev) => {
  state.activeEmotion = ev.target.value;
});
if ($("qualitySelect")) {
  $("qualitySelect").addEventListener("change", (ev) => {
    state.qualitySteps = Number(ev.target.value) || 12;
  });
}
document.querySelectorAll(".carrier-pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    const v = btn.dataset.carrier;
    if (!v || !PHONEMES[v]) return;
    state.carrierVowel = v;
    syncCarrierPills();
    refreshVisuals();
    setStatus(`Bağlı ünlü seçildi: /${v}/ (${PHONEMES[v].trHint})`);
  });
});
$("syllableFrameSelect").addEventListener("change", (ev) => {
  state.syllableFrame = ev.target.value;
  syncCarrierPills();
  refreshVisuals();
});
$("keyAudioMode").addEventListener("change", (ev) => {
  state.keyAudioMode = ev.target.value;
  const km = {
    ipa_vits: "Tuş sesi: Doğrudan IPA Nöral (VITS + Praat · Anlık)",
    neural: "Tuş sesi: VoxCPM2 48 kHz (disk önbellekli hece)",
    klatt: "Tuş sesi: Bağlı Klatt Lab (0 ms)",
  };
  setStatus(km[state.keyAudioMode] || "");
});
$("ipaKeyMode").addEventListener("change", (ev) => {
  state.ipaKeyMode = ev.target.value;
  buildIpaKeyboard();
});
$("langSelect").addEventListener("change", (ev) => {
  state.activeLang = ev.target.value;
  if (state.ipaKeyMode === "lang") buildIpaKeyboard();
  setStatus(`Dil seçildi: ${(LANGUAGES[state.activeLang] || LANGUAGES.tr).name}`);
});
$("btnSampleText").addEventListener("click", () => {
  const info = LANGUAGES[state.activeLang] || LANGUAGES.tr;
  $("plainTextInput").value = info.sample;
  const ipa = textToIpa(info.sample, state.activeLang);
  state.lastAutoIpa = ipa;
  $("ipaTextInput").value = ipa;
  setStatus(`${info.name} örnek metin yüklendi ve IPA'ya çevrildi.`);
});
$("btnClearIpa").addEventListener("click", () => {
  $("ipaTextInput").value = "";
  $("karaokeStrip").innerHTML = "";
});
$("btnSynthesize").addEventListener("click", runSynthesis);
$("btnSaveMemory").addEventListener("click", saveCurrentToMemory);
$("btnSaveDisk").addEventListener("click", saveCurrentToDisk);
$("btnDlWav").addEventListener("click", () => {
  if (state.lastRecord) downloadBlob(state.lastRecord.wavBlob, `${safeFileStem(state.lastRecord)}.wav`);
});
$("btnDlJson").addEventListener("click", () => {
  if (state.lastRecord) {
    downloadBlob(
      new Blob([exportTimelineJson(state.lastRecord)], { type: "application/json;charset=utf-8" }),
      `${safeFileStem(state.lastRecord)}.json`
    );
  }
});
$("btnDlCsv").addEventListener("click", () => {
  if (state.lastRecord) {
    downloadBlob(
      new Blob([exportTimelineCsv(state.lastRecord)], { type: "text/csv;charset=utf-8" }),
      `${safeFileStem(state.lastRecord)}.csv`
    );
  }
});
$("btnCloseDialog").addEventListener("click", () => $("detailDialog").close());
$("detailDialog").addEventListener("click", (ev) => {
  if (ev.target === $("detailDialog")) $("detailDialog").close();
});

// İlk kurulum
populateLanguageSelect();
buildIpaKeyboard();
syncCarrierPills();
updatePresetButtons();
syncSlidersFromParams();
updateEngineUi();
const initIpa = textToIpa($("plainTextInput").value, state.activeLang);
state.lastAutoIpa = initIpa;
$("ipaTextInput").value = initIpa;
bindKaraokeSync();
refreshVisuals();
refreshMemoryTable().catch(() => {});
checkEngineStatus();
