# -*- coding: utf-8 -*-
"""
prepare_dataset.py — Otomatik Ses Kesme ve Etiketleme Hattı (XTTS-v2 hazırlık).

raw_audio/tr ve raw_audio/en içindeki uzun kadın sesi kayıtlarını:
  1. silero-vad ile 3-10 saniyelik konuşma parçalarına böler,
  2. 22050 Hz mono 16-bit PCM'e çevirip -23 LUFS'a normalize eder,
  3. dataset/wavs/ içine tr_0001.wav / en_0001.wav olarak kaydeder,
  4. faster-whisper (large-v3) ile her parçayı kendi dilinde yazıya döker,
  5. dataset/metadata_train.csv (%90) ve metadata_eval.csv (%10) üretir
     (Coqui XTTS-v2 formatı: audio_file|text|speaker_name, ayırıcı '|').

Kullanım:
    python scripts/prepare_dataset.py
    python scripts/prepare_dataset.py --raw-dir raw_audio --out-dir dataset
"""

import argparse
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import librosa
import pyloudnorm as pyln
import torch
from silero_vad import load_silero_vad, get_speech_timestamps

TARGET_SR = 22050
TARGET_LUFS = -23.0
PEAK_CEILING_DB = -1.0  # normalize sonrası tepe tavanı (clipping koruması)
MIN_SEG_SEC = 3.0
MAX_SEG_SEC = 10.0
BREATH_MERGE_GAP = 0.5  # bu altındaki boşluklar aynı cümle sayılır, birleştirilir
SPEECH_PAD_MS = 250     # VAD segmentlerine baş/son yastık
SPEAKER_NAME = "kadin_sesi"
AUDIO_EXTS = {".wav", ".mp3", ".m4a"}
EVAL_RATIO = 0.10
SPLIT_SEED = 42


# ---------------------------------------------------------------------------
# 1) Dosya tarama
# ---------------------------------------------------------------------------

def scan_audio_files(raw_root: Path) -> dict:
    """{'tr': [dosyalar...], 'en': [dosyalar...]} — isim sıralı, deterministik."""
    result = {"tr": [], "en": []}
    for lang in ("tr", "en"):
        lang_dir = raw_root / lang
        if not lang_dir.is_dir():
            print(f"[tarama] UYARI: '{lang_dir}' klasörü yok, atlanıyor.")
            continue
        files = sorted(
            p for p in lang_dir.iterdir()
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS
        )
        result[lang] = files
        print(f"[tarama] {lang}: {len(files)} ham dosya")
    return result


# ---------------------------------------------------------------------------
# 2) VAD + parçalama
# ---------------------------------------------------------------------------

def split_long_segment(audio: np.ndarray, start: int, end: int,
                       sr: int, depth: int = 0) -> list:
    """10 sn'yi aşan kesintisiz konuşmayı en düşük RMS noktadan ikiye böl.
    En küçük parça MIN_SEG_SEC altına düşüyorsa bölme yapılmaz (olduğu gibi kalır)."""
    seg = audio[start:end]
    if (end - start) / sr <= MAX_SEG_SEC + 0.05 or depth > 8:
        return [(start, end)]
    mid = (start + end) // 2
    # En düşük enerjili 10 ms'lik pencereyi ara (bölme noktası = sessizlik izi)
    window = max(1, int(sr * 0.01))
    lo, hi = start + int(sr * MIN_SEG_SEC * 0.9), end - int(sr * MIN_SEG_SEC * 0.9)
    if hi <= lo:  # bölünemeyecek kadar sıkışık
        return [(start, end)]
    rms = librosa.feature.rms(y=seg, frame_length=window * 2, hop_length=window)[0]
    frame_starts = np.linspace(start, end - window, len(rms), dtype=int)
    valid = [(frame_starts[i], rms[i]) for i in range(len(rms))
             if lo <= frame_starts[i] < hi]
    if not valid:
        return [(start, end)]
    best = min(valid, key=lambda t: t[1])[0]
    left = split_long_segment(audio, start, best, sr, depth + 1)
    right = split_long_segment(audio, best, end, sr, depth + 1)
    return left + right


def segment_audio(audio: np.ndarray, sr: int, vad_model) -> list:
    """Ham waveform -> [(start_sample, end_sample)] listesi (3-10 sn).
    Silero sadece 8000/16000 (katları) desteklediği için VAD 16 kHz'de çalışır,
    zaman damgaları tekrar 22050 Hz'e ölçeklenir."""
    vad_sr = 16000
    audio16 = librosa.resample(audio, orig_sr=sr, target_sr=vad_sr)
    timestamps = get_speech_timestamps(
        torch.from_numpy(audio16),
        vad_model,
        sampling_rate=vad_sr,
        speech_pad_ms=SPEECH_PAD_MS,
        threshold=0.5,
        min_silence_duration_ms=int(BREATH_MERGE_GAP * 1000),
        min_speech_duration_ms=250,
    )
    if not timestamps:
        return []
    scale = sr / vad_sr
    timestamps = [{"start": int(t["start"] * scale), "end": int(t["end"] * scale)}
                  for t in timestamps]

    # Nefes boşluklarında birleştir (VAD zaten min_silence ile ayırdı;
    # pad nedeniyle oluşan küçük boşlukları geri birleştir)
    merged = []
    for ts in timestamps:
        s, e = ts["start"], ts["end"]
        if merged and (s - merged[-1][1]) / sr <= BREATH_MERGE_GAP:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    n = len(audio)
    merged = [(max(0, s), min(n, e)) for s, e in merged]

    # 3-10 sn kutularına paketle: 3 sn dolana kadar doldur, 10 sn'yi aşan segmentle kapat
    boxes = []
    cur_start, cur_end = None, None
    for s, e in merged:
        dur = (e - s) / sr
        if dur > MAX_SEG_SEC:  # tek başına 10 sn üstü: önce kendi içinde böl
            if cur_start is not None:
                boxes.append((cur_start, cur_end))
                cur_start, cur_end = None, None
            boxes.extend(split_long_segment(audio, s, e, sr))
            continue
        if cur_start is None:
            cur_start, cur_end = s, e
        elif (e - cur_start) / sr <= MAX_SEG_SEC:
            cur_end = e
        else:
            boxes.append((cur_start, cur_end))
            cur_start, cur_end = s, e
    if cur_start is not None:
        boxes.append((cur_start, cur_end))

    # Eleme: <3 sn (çok kısa / sessiz artık) ve bölünemeyen >10.25 sn
    out = []
    dropped = {"kısa": 0, "uzun": 0}
    for s, e in boxes:
        dur = (e - s) / sr
        chunk = audio[s:e]
        rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2))) if chunk.size else 0.0
        if dur < MIN_SEG_SEC - 0.05 or rms < 1e-4:
            dropped["kısa"] += 1
            continue
        if dur > MAX_SEG_SEC + 0.25:
            dropped["uzun"] += 1
            continue
        out.append((s, e))
    if dropped["kısa"] or dropped["uzun"]:
        print(f"    [vad] eleme: {dropped['kısa']} kısa/sessiz, {dropped['uzun']} çok uzun")
    return out


# ---------------------------------------------------------------------------
# 3) Normalize + yazım
# ---------------------------------------------------------------------------

def normalize_lufs(audio: np.ndarray, sr: int) -> np.ndarray:
    """-23 LUFS hedefine kazanç uygula; tepe tavana (-1 dBFS) taşarsa alçalt."""
    meter = pyln.Meter(sr)
    loudness = meter.integrated_loudness(audio)
    if np.isinf(loudness) or np.isnan(loudness):
        return audio  # tamamen sessiz
    gain_db = TARGET_LUFS - loudness
    gain_db = max(-24.0, min(gain_db, 24.0))  # aşırı yükseltme/kısma koruması
    gain = 10.0 ** (gain_db / 20.0)
    out = audio * gain
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    ceiling = 10.0 ** (PEAK_CEILING_DB / 20.0)
    if peak > ceiling:
        out = out * (ceiling / peak)
    return out


def process_language(lang: str, files: list, out_wavs: Path, vad_model) -> list:
    """Bir dilin tüm ham dosyalarını işle -> [{'path', 'text', 'lang'}] listesi."""
    records = []
    idx = 0
    for f in files:
        print(f"[{lang}] işleniyor: {f.name}")
        audio, _ = librosa.load(str(f), sr=TARGET_SR, mono=True)
        if audio.size == 0:
            print(f"    [uyarı] boş dosya, atlandı")
            continue
        segs = segment_audio(audio, TARGET_SR, vad_model)
        print(f"    [vad] {len(segs)} parça")
        for s, e in segs:
            idx += 1
            name = f"{lang}_{idx:04d}.wav"
            out_path = out_wavs / name
            chunk = normalize_lufs(audio[s:e], TARGET_SR)
            sf.write(str(out_path), chunk, TARGET_SR, subtype="PCM_16")
            records.append({"path": out_path, "lang": lang, "name": name,
                            "rel": f"wavs/{name}"})
    return records


# ---------------------------------------------------------------------------
# 4) Transkripsiyon (faster-whisper, large-v3)
# ---------------------------------------------------------------------------

def load_whisper(model_name: str):
    from faster_whisper import WhisperModel
    device = "cuda" if torch.cuda.is_available() else "cpu"
    compute = "float16" if device == "cuda" else "int8"
    print(f"[whisper] {model_name} yükleniyor (device={device}, compute={compute})...")
    return WhisperModel(model_name, device=device, compute_type=compute)


def transcribe_all(records: list, model) -> None:
    for i, rec in enumerate(records, 1):
        # 16 kHz mono float32 olarak kendi yükleyip veriyoruz: faster-whisper'ın
        # dahili decode_audio'su bazı PyAV sürümlerinde kırılıyor.
        audio, _ = librosa.load(str(rec["path"]), sr=16000, mono=True)
        segments, info = model.transcribe(
            audio,
            language=rec["lang"],
            beam_size=5,
            vad_filter=False,  # zaten VAD'lı; ikinci VAD parçaları bozmasın
            condition_on_previous_text=False,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
        rec["text"] = text
        print(f"[{i}/{len(records)}] {rec['name']} ({rec['lang']}): {text[:70]}")


# ---------------------------------------------------------------------------
# 5) Metadata CSV (XTTS-v2 formatı, %90/%10)
# ---------------------------------------------------------------------------

def _clean_meta_text(text: str) -> str:
    """CSV (| ayırıcı) güvenliği: satır sonu, '|' ve çift tırnağı temizle, boşlukları sadeleştir."""
    text = text.replace("\r", " ").replace("\n", " ")
    text = text.replace("|", " ").replace('"', " ")
    return " ".join(text.split())


def write_metadata(records: list, dataset_dir: Path) -> None:
    import random
    rng = random.Random(SPLIT_SEED)
    by_lang: dict[str, list] = {}
    for rec in records:
        by_lang.setdefault(rec.get("lang", "tr"), []).append(rec)

    train_set, eval_set = [], []
    for lang in sorted(by_lang.keys()):
        group = list(by_lang[lang])
        rng.shuffle(group)
        if len(group) >= 2:
            eval_count = max(1, min(len(group) - 1, round(len(group) * EVAL_RATIO)))
            eval_set.extend(group[:eval_count])
            train_set.extend(group[eval_count:])
        else:
            train_set.extend(group)
    rng.shuffle(train_set)
    rng.shuffle(eval_set)

    train_csv = dataset_dir / "metadata_train.csv"
    eval_csv = dataset_dir / "metadata_eval.csv"
    for csv_path, rows in ((train_csv, train_set), (eval_csv, eval_set)):
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            # Coqui 'coqui' formatter'ı başlık satırından sütun adlarını okur
            # (audio_file|text|speaker_name); başlık yoksa ilk kayıt başlık sanılır.
            fh.write("audio_file|text|speaker_name\n")
            for rec in rows:
                # XTTS-v2 formatı: audio_file|text|speaker_name (metinlerde
                # '|', '"' veya satır sonu olmamalı; tek satıra sığdırılmıştır)
                text = _clean_meta_text(rec["text"])
                fh.write(f"{rec['rel']}|{text}|{SPEAKER_NAME}\n")
    print(f"[metadata] train: {len(train_set)} | eval: {len(eval_set)} -> "
          f"{train_csv} / {eval_csv}")


# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="XTTS-v2 ses kesme/etiketleme hattı")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="Proje kökü (default: scripts/..'nin atası)")
    parser.add_argument("--raw-dir", type=Path, default=None,
                        help="Ham ses kökü (default: <root>/raw_audio)")
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="Çıktı kökü (default: <root>/dataset)")
    parser.add_argument("--model", default="large-v3",
                        help="faster-whisper model adı (default: large-v3)")
    args = parser.parse_args()

    raw_root = args.raw_dir or (args.root / "raw_audio")
    out_root = args.out_dir or (args.root / "dataset")
    out_wavs = out_root / "wavs"
    out_wavs.mkdir(parents=True, exist_ok=True)

    files = scan_audio_files(Path(raw_root))
    if not any(files.values()):
        print("İşlenecek ses dosyası yok.")
        return 1

    vad_model = load_silero_vad()
    records = []
    for lang in ("tr", "en"):
        records.extend(process_language(lang, files[lang], out_wavs, vad_model))
    print(f"\n[kesme] toplam {len(records)} parça üretildi")

    whisper = load_whisper(args.model)
    transcribe_all(records, whisper)

    # Yazıya dökülemeyen (tamamen sessiz/bozuk) parçaları metadata'dan çıkar
    empty = [r for r in records if not r["text"]]
    for r in empty:
        print(f"[temizlik] boş transkript: {r['name']} (wav siliniyor)")
        r["path"].unlink(missing_ok=True)
    records = [r for r in records if r["text"]]

    write_metadata(records, Path(out_root))
    print("Bitti.")
    return 0


if __name__ == "__main__":
    sys.exit(main())