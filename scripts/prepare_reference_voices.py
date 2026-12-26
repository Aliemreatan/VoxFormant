# -*- coding: utf-8 -*-
"""
prepare_reference_voices.py — VoxFormant için 6 gerçek Türkçe referans ses hazırlar.

Kaynak (CC BY 4.0): Anilosan15/Synthetic_Turkish_TTS_Data
  - kadin.wav    : zeynep (yerel refs/sakin.wav veya HF offset 3250)
  - erkek.wav    : ali (HF Datasets Server offset 0..30)
  - genc_kiz.wav : leyla (HF Datasets Server offset 6500..6530)
  - bas_erkek.wav: erkek.wav -> Praat TD-PSOLA (0.88x formant, F0=86 Hz)
  - cocuk.wav    : genc_kiz.wav -> Praat TD-PSOLA (1.24x formant, F0=305 Hz)
  - fisilti.wav  : kadin.wav -> yumuşak 1200–7500 Hz nefes katmanı

Çıktı: ipa_studio/voices/*.wav (mono, 24000 Hz, 16-bit PCM)
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call as praat_call
import requests
from scipy import signal as sp_signal
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "ipa_studio" / "voices"
LOCAL_SAKIN = ROOT / "refs" / "sakin.wav"
TARGET_SR = 24000
HF_ROWS_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "Anilosan15/Synthetic_Turkish_TTS_Data"


def _to_mono_24k(wav: np.ndarray, sr: int) -> np.ndarray:
    arr = np.asarray(wav, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    if sr != TARGET_SR:
        # Rational resampling
        from math import gcd
        g = gcd(TARGET_SR, int(sr))
        arr = sp_signal.resample_poly(arr, TARGET_SR // g, int(sr) // g).astype(np.float32)
    return arr.reshape(-1)


def _peak_normalize(wav: np.ndarray, peak_db: float = -1.0) -> np.ndarray:
    peak = float(np.max(np.abs(wav))) if wav.size else 0.0
    if peak < 1e-6:
        return wav.astype(np.float32)
    target = 10.0 ** (peak_db / 20.0)
    return (wav * (target / peak)).astype(np.float32)


def _save_wav(path: Path, wav: np.ndarray, sr: int = TARGET_SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(wav, -1.0, 1.0), sr, subtype="PCM_16")


def _measure_f0(wav: np.ndarray, sr: int = TARGET_SR) -> float:
    snd = parselmouth.Sound(wav.astype(np.float64), sampling_frequency=float(sr))
    pitch = praat_call(snd, "To Pitch", 0.02, 55.0, 550.0)
    f0 = float(praat_call(pitch, "Get quantile", 0.0, 0.0, 0.5, "Hertz"))
    return round(f0, 1) if np.isfinite(f0) else 0.0


def _fetch_speaker_clip(expected_speaker: str, offset: int, length: int = 30) -> tuple[np.ndarray, int, str]:
    r = requests.get(
        HF_ROWS_URL,
        params={
            "dataset": DATASET,
            "config": "default",
            "split": "train",
            "offset": offset,
            "length": length,
        },
        timeout=30,
    )
    r.raise_for_status()
    rows = r.json().get("rows", [])
    best_fallback = None
    for item in rows:
        rw = item.get("row", {})
        spk = str(rw.get("speaker", "")).strip().lower()
        if expected_speaker and spk != expected_speaker:
            continue
        aud_list = rw.get("audio") or []
        if not aud_list or not aud_list[0].get("src"):
            continue
        aud_url = aud_list[0]["src"]
        ar = requests.get(aud_url, timeout=30)
        if ar.status_code != 200:
            continue
        wav, sr = sf.read(io.BytesIO(ar.content), dtype="float32", always_2d=False)
        wav = _to_mono_24k(wav, int(sr))
        dur = wav.size / float(TARGET_SR)
        text = str(rw.get("text", "")).strip()
        if 5.5 <= dur <= 9.5:
            return wav, TARGET_SR, text
        if best_fallback is None and 3.5 <= dur <= 12.0:
            best_fallback = (wav, TARGET_SR, text)
    if best_fallback is not None:
        return best_fallback
    raise RuntimeError(f"Konuşmacı için uygun klip bulunamadı: {expected_speaker} (offset={offset})")


def _praat_shift(wav: np.ndarray, sr: int, formant_ratio: float, target_f0: float) -> np.ndarray:
    snd = parselmouth.Sound(wav.astype(np.float64), sampling_frequency=float(sr))
    manip = praat_call(
        snd,
        "Change gender",
        55.0,
        600.0,
        float(formant_ratio),
        float(target_f0),
        1.0,
        1.0,
    )
    out = manip.values[0].astype(np.float32)
    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)


def _make_whisper(wav: np.ndarray, sr: int) -> np.ndarray:
    win_len = max(16, int(sr * 0.02))
    kernel = np.ones(win_len, dtype=np.float32) / float(win_len)
    env = np.sqrt(np.convolve(wav * wav, kernel, mode="same") + 1e-10)
    rng = np.random.default_rng(77)
    noise = rng.standard_normal(wav.size).astype(np.float32)
    sos = sp_signal.butter(3, [1200.0, min(7500.0, sr * 0.45)], btype="bandpass", fs=sr, output="sos")
    air = sp_signal.sosfilt(sos, noise).astype(np.float32)
    air /= float(np.sqrt(np.mean(air * air)) + 1e-8)
    out = wav * 0.84 + air * env * 0.16
    rms = float(np.sqrt(np.mean(out * out)) + 1e-8)
    out = out * (0.05 / rms)
    peak = float(np.max(np.abs(out)))
    if peak > 0.90:
        out *= 0.90 / peak
    return out.astype(np.float32)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = {}

    # 1. kadin.wav (zeynep)
    if LOCAL_SAKIN.is_file():
        kw, ksr = sf.read(str(LOCAL_SAKIN), dtype="float32", always_2d=False)
        kadin_wav = _peak_normalize(_to_mono_24k(kw, int(ksr)))
    else:
        kw, ksr, _ = _fetch_speaker_clip("zeynep", 3250, 30)
        kadin_wav = _peak_normalize(kw)
    _save_wav(OUT_DIR / "kadin.wav", kadin_wav)
    results["kadin"] = (round(kadin_wav.size / TARGET_SR, 2), _measure_f0(kadin_wav))

    # 2. erkek.wav (ali)
    erkek_raw, _, _ = _fetch_speaker_clip("ali", 0, 30)
    erkek_wav = _peak_normalize(erkek_raw)
    _save_wav(OUT_DIR / "erkek.wav", erkek_wav)
    results["erkek"] = (round(erkek_wav.size / TARGET_SR, 2), _measure_f0(erkek_wav))

    # 3. genc_kiz.wav (leyla)
    genc_raw, _, _ = _fetch_speaker_clip("leyla", 6500, 30)
    genc_wav = _peak_normalize(genc_raw)
    _save_wav(OUT_DIR / "genc_kiz.wav", genc_wav)
    results["genc_kiz"] = (round(genc_wav.size / TARGET_SR, 2), _measure_f0(genc_wav))

    # 4. bas_erkek.wav (erkek.wav -> Praat TD-PSOLA)
    bas_wav = _peak_normalize(_praat_shift(erkek_wav, TARGET_SR, 0.88, 86.0))
    _save_wav(OUT_DIR / "bas_erkek.wav", bas_wav)
    results["bas_erkek"] = (round(bas_wav.size / TARGET_SR, 2), _measure_f0(bas_wav))

    # 5. cocuk.wav (genc_kiz.wav -> Praat TD-PSOLA)
    cocuk_wav = _peak_normalize(_praat_shift(genc_wav, TARGET_SR, 1.24, 305.0))
    _save_wav(OUT_DIR / "cocuk.wav", cocuk_wav)
    results["cocuk"] = (round(cocuk_wav.size / TARGET_SR, 2), _measure_f0(cocuk_wav))

    # 6. fisilti.wav (kadin.wav -> yumuşak nefesli)
    fisilti_wav = _make_whisper(kadin_wav, TARGET_SR)
    _save_wav(OUT_DIR / "fisilti.wav", fisilti_wav)
    results["fisilti"] = (round(fisilti_wav.size / TARGET_SR, 2), _measure_f0(fisilti_wav))

    print("Referans sesler hazır ->", OUT_DIR)
    for name, (dur, f0) in results.items():
        print(f"  {name:<10} : dur={dur:4.2f}s | F0={f0:5.1f} Hz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
