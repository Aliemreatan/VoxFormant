# -*- coding: utf-8 -*-
"""
download_hf_dataset.py — Açık lisanslı (CC BY 4.0) Türkçe kadın sesi indirici/hazırlayıcı.

Hugging Face'teki `Anilosan15/Synthetic_Turkish_TTS_Data` veri setinden
(konuşmacılar: zeynep, leyla, alev) seçili kadın konuşmacının temiz kayıtlarını
yalnızca gerekli parquet shard'larını indirerek alır ve doğrudan XTTS-v2
fine-tune formatına hazırlar:
  - dataset/wavs/tr_0001.wav ... (22050 Hz, mono, 16-bit PCM, -23 LUFS)
  - dataset/metadata_train.csv (%90) ve metadata_eval.csv (%10)
    (Coqui formatı: audio_file|text|speaker_name)
  - refs/sakin.wav (günlük konuşma domaininden 6-9.5 sn temiz referans klip)

Atıf / Lisans:
  Anilosan15/Synthetic_Turkish_TTS_Data — CC BY 4.0 (yayınlarken kaynak atfı yapın).

Kullanım:
  python scripts/download_hf_dataset.py --speaker zeynep --max-samples 600 --clean-wavs
  python scripts/download_hf_dataset.py --speaker leyla --max-samples 0
"""

from __future__ import annotations

import argparse
import io
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import librosa
import numpy as np
import pyarrow.parquet as pq
import pyloudnorm as pyln
import soundfile as sf

DEFAULT_REPO = "Anilosan15/Synthetic_Turkish_TTS_Data"
SPEAKER_NAME = "kadin_sesi"
TARGET_SR = 22050
TARGET_LUFS = -23.0
PEAK_CEILING_DB = -1.0

# Konuşmacıya göre gereken parquet shard'ları (gereksiz dosyalar indirilmez)
SPEAKER_SHARDS = {
    "zeynep": [
        "data/train-00001-of-00006.parquet",
        "data/train-00002-of-00006.parquet",
    ],
    "leyla": [
        "data/train-00003-of-00006.parquet",
        "data/train-00004-of-00006.parquet",
    ],
    "alev": [
        "data/train-00004-of-00006.parquet",
        "data/train-00005-of-00006.parquet",
    ],
}


def clean_text(text: str) -> str:
    """CSV (| ayırıcı) güvenliği: satır sonu, '|' ve çift tırnağı temizle."""
    if not text:
        return ""
    text = str(text).replace("\r", " ").replace("\n", " ")
    text = text.replace("|", " ").replace('"', " ")
    return " ".join(text.split())


def normalize_lufs(audio: np.ndarray, sr: int) -> np.ndarray:
    """-23 LUFS hedefine kazanç uygula ([-24, +24] dB sınırlı); tepe tavanı -1 dBFS."""
    meter = pyln.Meter(sr)
    loudness = meter.integrated_loudness(audio)
    if np.isinf(loudness) or np.isnan(loudness):
        return audio
    gain_db = max(-24.0, min(TARGET_LUFS - loudness, 24.0))
    out = audio * (10.0 ** (gain_db / 20.0))
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    ceiling = 10.0 ** (PEAK_CEILING_DB / 20.0)
    if peak > ceiling:
        out = out * (ceiling / peak)
    return out.astype(np.float32)


def _decode_audio(audio_cell) -> tuple[np.ndarray, int]:
    """Parquet audio struct hücresinden (mono float32 waveform, sr) çıkar."""
    if isinstance(audio_cell, dict):
        raw = audio_cell.get("bytes")
        path = audio_cell.get("path")
    else:
        raw = None
        path = None

    if raw is not None:
        wav, sr = sf.read(io.BytesIO(raw), dtype="float32", always_2d=False)
    elif path:
        wav, sr = sf.read(str(path), dtype="float32", always_2d=False)
    else:
        raise ValueError("audio hücresinde 'bytes' veya geçerli 'path' yok")

    wav = np.asarray(wav, dtype=np.float32)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    return wav.reshape(-1), int(sr)


def _select_candidates(
    parquet_paths: list[Path],
    speaker: str,
    max_text_len: int,
    max_samples: int,
    seed: int,
) -> list[tuple[int, int, str, str]]:
    """1. geçiş (düşük RAM): yalnız meta sütunları okuyarak domain dengeli aday seç."""
    by_domain: dict[str, list[tuple[int, int, str, str]]] = defaultdict(list)
    total_speaker_rows = 0
    skipped_text = 0

    for file_idx, p in enumerate(parquet_paths):
        pf = pq.ParquetFile(str(p))
        global_row = 0
        for rg_idx in range(pf.num_row_groups):
            table = pf.read_row_group(rg_idx, columns=["speaker", "text", "source"])
            speakers = table.column("speaker").to_pylist()
            texts = table.column("text").to_pylist()
            sources = table.column("source").to_pylist()
            for sp, txt, src in zip(speakers, texts, sources):
                row_id = global_row
                global_row += 1
                if str(sp or "").strip().lower() != speaker:
                    continue
                total_speaker_rows += 1
                cleaned = clean_text(txt)
                if not cleaned or len(cleaned) > max_text_len:
                    skipped_text += 1
                    continue
                domain = str(src or "unknown").strip() or "unknown"
                by_domain[domain].append((file_idx, row_id, cleaned, domain))

    print(f"[tarama] {speaker}: {total_speaker_rows} satır bulundu "
          f"({skipped_text} boş/çok uzun metin elendi, {len(by_domain)} domain)")
    if not by_domain:
        return []

    rng = random.Random(seed)
    ordered_domains = sorted(by_domain.keys(), key=lambda d: (d != "daily_speech", d))
    for d in ordered_domains:
        rng.shuffle(by_domain[d])

    # Round-robin: her domain'den dengeli al; daily_speech her turda başta
    interleaved: list[tuple[int, int, str, str]] = []
    pos = {d: 0 for d in ordered_domains}
    while True:
        added = False
        for d in ordered_domains:
            idx = pos[d]
            if idx < len(by_domain[d]):
                interleaved.append(by_domain[d][idx])
                pos[d] = idx + 1
                added = True
        if not added:
            break

    if max_samples and max_samples > 0:
        # Süre/sessizlik elemesine karşı %30 tamponlu aday havuzu döndür
        pool_limit = min(len(interleaved), int(max_samples * 1.35) + 16)
        return interleaved[:pool_limit]
    return interleaved


def _write_metadata(records: list[dict], out_dir: Path, eval_ratio: float, seed: int) -> tuple[int, int]:
    """Coqui XTTS-v2 formatında deterministik train/eval metadata CSV yaz."""
    rng = random.Random(seed)
    shuffled = list(records)
    rng.shuffle(shuffled)
    if len(shuffled) >= 2:
        eval_count = max(1, min(len(shuffled) - 1, round(len(shuffled) * eval_ratio)))
    else:
        eval_count = 0
    eval_set = shuffled[:eval_count]
    train_set = shuffled[eval_count:]

    train_csv = out_dir / "metadata_train.csv"
    eval_csv = out_dir / "metadata_eval.csv"
    for csv_path, rows in ((train_csv, train_set), (eval_csv, eval_set)):
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            fh.write("audio_file|text|speaker_name\n")
            for rec in rows:
                fh.write(f"{rec['rel']}|{rec['text']}|{SPEAKER_NAME}\n")
    return len(train_set), len(eval_set)


def _pick_reference(records: list[dict]) -> dict | None:
    """Referans ses için daily_speech + 6-9.5 sn öncelikli en uygun klibi seç."""
    if not records:
        return None
    ideal_daily = [r for r in records if r["source"] == "daily_speech" and 6.0 <= r["dur"] <= 9.5]
    if ideal_daily:
        return sorted(ideal_daily, key=lambda r: abs(r["dur"] - 7.5))[0]
    ideal_any = [r for r in records if 6.0 <= r["dur"] <= 9.5]
    if ideal_any:
        return sorted(ideal_any, key=lambda r: abs(r["dur"] - 7.5))[0]
    by_dur = sorted(records, key=lambda r: r["dur"])
    return by_dur[len(by_dur) // 2]


def download_shards(repo_id: str, speaker: str) -> list[Path]:
    from huggingface_hub import hf_hub_download

    shards = SPEAKER_SHARDS[speaker]
    paths = []
    for shard in shards:
        print(f"[indir] {repo_id} -> {shard}")
        local = hf_hub_download(repo_id=repo_id, filename=shard, repo_type="dataset")
        paths.append(Path(local))
    return paths


def parse_args(argv=None):
    default_root = Path(__file__).resolve().parent.parent
    p = argparse.ArgumentParser(
        description="Açık lisanslı (CC BY 4.0) Hugging Face Türkçe kadın sesi veri seti hazırlayıcı"
    )
    p.add_argument("--repo", default=DEFAULT_REPO,
                   help=f"Hugging Face dataset repo (default: {DEFAULT_REPO})")
    p.add_argument("--speaker", choices=tuple(SPEAKER_SHARDS.keys()), default="zeynep",
                   help="Seçilecek kadın konuşmacı (default: zeynep)")
    p.add_argument("--max-samples", type=int, default=600,
                   help="Üretilecek maks. klip sayısı; 0 = tüm uygun klipler (default: 600)")
    p.add_argument("--min-sec", type=float, default=3.0,
                   help="Min. klip süresi sn (default: 3.0)")
    p.add_argument("--max-sec", type=float, default=10.5,
                   help="Maks. klip süresi sn (default: 10.5)")
    p.add_argument("--max-text-len", type=int, default=195,
                   help="Maks. metin karakter sayısı (default: 195)")
    p.add_argument("--eval-ratio", type=float, default=0.10,
                   help="Eval ayrım oranı (default: 0.10)")
    p.add_argument("--seed", type=int, default=42, help="Rastgelelik tohumu (default: 42)")
    p.add_argument("--root", type=Path, default=default_root,
                   help="Proje kökü (default: scripts/..'nin atası)")
    p.add_argument("--out-dir", type=Path, default=None,
                   help="Dataset çıktı klasörü (default: <root>/dataset)")
    p.add_argument("--refs-dir", type=Path, default=None,
                   help="Referans ses klasörü (default: <root>/refs)")
    p.add_argument("--parquet-files", nargs="+", type=Path, default=None,
                   help="İndirme yerine yerel parquet dosyalarını kullan (çevrimdışı/test)")
    p.add_argument("--overwrite-ref", action="store_true",
                   help="Mevcut refs/sakin.wav varsa üzerine yaz")
    p.add_argument("--clean-wavs", action="store_true",
                   help="Yazmadan önce out-dir/wavs/tr_*.wav dosyalarını sil")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    root = Path(args.root).resolve()
    out_dir = (Path(args.out_dir) if args.out_dir else root / "dataset").resolve()
    refs_dir = (Path(args.refs_dir) if args.refs_dir else root / "refs").resolve()
    wavs_dir = out_dir / "wavs"
    wavs_dir.mkdir(parents=True, exist_ok=True)
    refs_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print(f" HF Türkçe Kadın Sesi Hazırlayıcı | konuşmacı: {args.speaker}")
    print("=" * 70)

    if args.parquet_files:
        parquet_paths = [Path(p).resolve() for p in args.parquet_files]
        for p in parquet_paths:
            if not p.is_file():
                print(f"[hata] Parquet dosyası bulunamadı: {p}")
                return 1
        print(f"[kaynak] yerel {len(parquet_paths)} parquet dosyası")
    else:
        parquet_paths = download_shards(args.repo, args.speaker)

    # 1. geçiş: metadata ile dengeli aday havuzu
    candidates = _select_candidates(
        parquet_paths,
        speaker=args.speaker,
        max_text_len=int(args.max_text_len),
        max_samples=int(args.max_samples),
        seed=int(args.seed),
    )
    if not candidates:
        print(f"[hata] '{args.speaker}' için uygun satır bulunamadı.")
        return 1

    # Hedef satırları dosya bazında indeksle (dosyaları tek seferde sıralı okuyalım)
    # priority düşük olan önce alınır (round-robin sırası korunur)
    by_file: dict[int, dict[int, tuple[int, str, str]]] = defaultdict(dict)
    for priority, (file_idx, row_id, cleaned, domain) in enumerate(candidates):
        by_file[file_idx][row_id] = (priority, cleaned, domain)

    if args.clean_wavs:
        removed = 0
        for old_wav in wavs_dir.glob("tr_*.wav"):
            old_wav.unlink()
            removed += 1
        if removed:
            print(f"[temizlik] {removed} eski tr_*.wav silindi")

    # 2. geçiş: sesleri çöz, süre/enerji kontrol et, 22050 Hz / -23 LUFS kaydet
    target_n = int(args.max_samples) if args.max_samples and args.max_samples > 0 else 0
    written_candidates: list[dict] = []
    skipped_dur = 0
    skipped_err = 0

    for file_idx, p in enumerate(parquet_paths):
        wanted = by_file.get(file_idx)
        if not wanted:
            continue
        pf = pq.ParquetFile(str(p))
        global_row = 0
        for rg_idx in range(pf.num_row_groups):
            rg_rows = pf.metadata.row_group(rg_idx).num_rows
            rg_wanted = [r for r in range(global_row, global_row + rg_rows) if r in wanted]
            if not rg_wanted:
                global_row += rg_rows
                continue
            table = pf.read_row_group(rg_idx, columns=["audio"])
            audio_col = table.column("audio")
            for abs_row in rg_wanted:
                priority, cleaned, domain = wanted[abs_row]
                local_row = abs_row - global_row
                try:
                    wav, sr = _decode_audio(audio_col[local_row].as_py())
                except Exception as exc:
                    skipped_err += 1
                    print(f"[uyarı] ses çözülemedi (dosya {file_idx}, satır {abs_row}): {exc}")
                    continue
                if wav.size == 0:
                    skipped_dur += 1
                    continue
                dur = wav.size / float(sr)
                rms = float(np.sqrt(np.mean(wav.astype(np.float64) ** 2)))
                if dur < args.min_sec or dur > args.max_sec or rms < 1e-4:
                    skipped_dur += 1
                    continue
                written_candidates.append({
                    "priority": priority,
                    "wav": wav,
                    "sr": sr,
                    "dur": dur,
                    "text": cleaned,
                    "source": domain,
                })
            global_row += rg_rows

    # round-robin önceliğine göre sırala ve max_samples kadarını al
    written_candidates.sort(key=lambda item: item["priority"])
    if target_n > 0:
        written_candidates = written_candidates[:target_n]

    if not written_candidates:
        print("[hata] Süre/kalite filtresinden geçen hiç ses klibi kalmadı.")
        return 1

    records: list[dict] = []
    domain_counts: Counter = Counter()
    total_sec = 0.0

    for idx, item in enumerate(written_candidates, 1):
        wav = item["wav"]
        sr = item["sr"]
        if sr != TARGET_SR:
            wav = librosa.resample(wav, orig_sr=sr, target_sr=TARGET_SR)
        wav = normalize_lufs(wav, TARGET_SR)
        name = f"tr_{idx:04d}.wav"
        out_path = wavs_dir / name
        sf.write(str(out_path), wav, TARGET_SR, subtype="PCM_16")
        dur_out = wav.size / float(TARGET_SR)
        total_sec += dur_out
        domain_counts[item["source"]] += 1
        records.append({
            "path": out_path,
            "rel": f"wavs/{name}",
            "text": item["text"],
            "source": item["source"],
            "dur": dur_out,
        })

    n_train, n_eval = _write_metadata(records, out_dir, float(args.eval_ratio), int(args.seed))

    ref_dst = refs_dir / "sakin.wav"
    ref_pick = _pick_reference(records)
    ref_status = "yok"
    if ref_pick is not None:
        if args.overwrite_ref or not ref_dst.is_file():
            shutil.copy2(str(ref_pick["path"]), str(ref_dst))
            ref_status = f"{ref_dst} (kaynak: {ref_pick['path'].name}, {ref_pick['dur']:.2f} sn, {ref_pick['source']})"
        else:
            ref_status = f"korundu (mevcut dosya): {ref_dst}"

    print("\n" + "=" * 70)
    print(" VERİ SETİ HAZIR")
    print("=" * 70)
    print(f"Konuşmacı     : {args.speaker}")
    print(f"Toplam klip   : {len(records)} adet ({total_sec / 60.0:.1f} dk) "
          f"| elenen süre/sessiz: {skipped_dur} | hata: {skipped_err}")
    print(f"Metadata      : train={n_train} | eval={n_eval} -> {out_dir}")
    print(f"Referans ses  : {ref_status}")
    print(f"Domainler     : {dict(sorted(domain_counts.items()))}")
    print("Lisans/Atıf   : Anilosan15/Synthetic_Turkish_TTS_Data (CC BY 4.0)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
