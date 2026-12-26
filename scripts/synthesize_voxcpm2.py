# -*- coding: utf-8 -*-
"""
synthesize_voxcpm2.py — Yönetmen etiketli, duygulu (48 kHz) VoxCPM2 Türkçe TTS.

openbmb/VoxCPM2 (Apache 2.0) ile:
  - [fisilti] / [sessiz], [sakin], [merakli], [heyecanli], [vurgulu],
    [bagir] / [ofkeli], [uzgun] ve [stil: ...] etiketleriyle duygu kontrolü,
  - [durak:0.8] ve [nefes] ile doğal duraksama ve nefes yerleştirme,
  - refs/sakin.wav varsa Controllable Cloning, yoksa Voice Design modu,
  - Fısıltı ↔ bağırma dinamik farkını koruyan hafif mastering → 48 kHz PCM_16 WAV.

Kullanım:
  python scripts/synthesize_voxcpm2.py --text "[fisilti] Dinleyin... [durak:0.8] [bagir] Durun!"
  python scripts/synthesize_voxcpm2.py --no-ref --dry-run --text "[sakin] Saat 14:30."
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

SR_DEFAULT = 48000
DEFAULT_MODEL_ID = "openbmb/VoxCPM2"
DEFAULT_VOICE_DESC = "young Turkish woman in her late twenties, warm clear studio voice"
DEFAULT_BREATH_GAIN = 0.08
DEFAULT_ROOM_TONE_DB = -54.0

EMOTION_PRESETS = {
    "sakin": {
        "style": "calm, warm storytelling voice, natural measured pace, clear pronunciation",
        "rms": 0.090,
        "cfg": 2.0,
    },
    "fisilti": {
        "style": "very soft whispering voice, hushed, breathy, intimate, slow pace",
        "rms": 0.038,
        "cfg": 2.2,
    },
    "merakli": {
        "style": "curious, engaging, slightly raised pitch, warm conversational tone",
        "rms": 0.095,
        "cfg": 2.0,
    },
    "heyecanli": {
        "style": "excited, energetic, lively, enthusiastic, slightly faster pace",
        "rms": 0.115,
        "cfg": 2.2,
    },
    "vurgulu": {
        "style": "emphatic, firm, serious, strong deliberate stress on key words",
        "rms": 0.120,
        "cfg": 2.2,
    },
    "bagir": {
        "style": "shouting loudly, intense, powerful angry voice, high vocal energy",
        "rms": 0.165,
        "cfg": 2.4,
    },
    "uzgun": {
        "style": "sad, soft, emotional, slightly trembling, slow reflective pace",
        "rms": 0.072,
        "cfg": 2.1,
    },
}

_TAG_ALIASES = {
    "sakin": "sakin",
    "normal": "sakin",
    "fisilti": "fisilti",
    "sessiz": "fisilti",
    "merakli": "merakli",
    "heyecanli": "heyecanli",
    "vurgulu": "vurgulu",
    "bagir": "bagir",
    "bagirma": "bagir",
    "ofkeli": "bagir",
    "kizgin": "bagir",
    "uzgun": "uzgun",
}

_TR_FOLD = str.maketrans({
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ı": "i", "İ": "i", "I": "i",
    "ö": "o", "Ö": "o",
    "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u",
})

_TAG_RE = re.compile(r"\[([^\[\]]+)\]")


def _fold_key(s: str) -> str:
    return re.sub(r"\s+", " ", s.translate(_TR_FOLD).strip().lower())


def _normalize_chunk(text: str) -> str:
    """Türkçe/İngilizce karma metni text_normalizer ile okunuşa çevir."""
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from text_normalizer import adapt_inline_english, normalize_en, normalize_tr, split_bilingual_blocks

    blocks = split_bilingual_blocks(text)
    if not blocks:
        return text
    parts = []
    for lang, block in blocks:
        if lang == "en":
            parts.append(normalize_en(block))
        else:
            parts.append(adapt_inline_english(normalize_tr(block)))
    return " ".join(p.strip() for p in parts if p.strip())


def _split_sentences_max(text: str, max_chars: int = 220) -> list[str]:
    """Metni cümle sınırlarından max_chars'ı aşmayacak parçalara böl."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", cleaned) if s.strip()]
    chunks: list[str] = []
    cur = ""
    for s in sents:
        if len(s) > max_chars:
            if cur:
                chunks.append(cur)
                cur = ""
            # Çok uzun tek cümleyi virgül/boşluktan böl
            words = s.split()
            buf = ""
            for w in words:
                cand = f"{buf} {w}".strip()
                if buf and len(cand) > max_chars:
                    chunks.append(buf)
                    buf = w
                else:
                    buf = cand
            if buf:
                chunks.append(buf)
            continue
        cand = f"{cur} {s}".strip()
        if cur and len(cand) > max_chars:
            chunks.append(cur)
            cur = s
        else:
            cur = cand
    if cur:
        chunks.append(cur)
    return chunks


def parse_script(text: str, normalize: bool = True) -> list[dict]:
    """Yönetmen etiketli metni sıralı speech / pause / breath olaylarına ayır."""
    events: list[dict] = []
    cur_emotion = "sakin"
    cur_style = EMOTION_PRESETS["sakin"]["style"]
    cur_rms = EMOTION_PRESETS["sakin"]["rms"]
    cur_cfg = EMOTION_PRESETS["sakin"]["cfg"]

    def push_text(raw: str) -> None:
        for piece in _split_sentences_max(raw):
            tts_text = _normalize_chunk(piece) if normalize else piece
            events.append({
                "type": "speech",
                "emotion": cur_emotion,
                "style": cur_style,
                "rms": float(cur_rms),
                "cfg": float(cur_cfg),
                "text": piece,
                "tts_text": tts_text or piece,
            })

    pos = 0
    for m in _TAG_RE.finditer(text):
        before = text[pos:m.start()]
        if before.strip():
            push_text(before)
        pos = m.end()

        raw_tag = m.group(1).strip()
        if ":" in raw_tag:
            head, val = raw_tag.split(":", 1)
            head_k = _fold_key(head)
            val_s = val.strip()
        else:
            head_k = _fold_key(raw_tag)
            val_s = None

        if head_k == "durak":
            sec = 0.6
            if val_s:
                try:
                    sec = float(val_s.replace(",", "."))
                except ValueError:
                    sec = 0.6
            sec = max(0.05, min(sec, 5.0))
            events.append({"type": "pause", "sec": round(sec, 3)})
        elif head_k == "nefes":
            events.append({"type": "breath"})
        elif head_k == "stil" and val_s:
            cur_emotion = "ozel"
            cur_style = val_s
            cur_rms = 0.095
            cur_cfg = 2.1
        elif head_k in _TAG_ALIASES:
            emo = _TAG_ALIASES[head_k]
            preset = EMOTION_PRESETS[emo]
            cur_emotion = emo
            cur_style = preset["style"]
            cur_rms = preset["rms"]
            cur_cfg = preset["cfg"]
        else:
            # Tanınmayan köşeli parantezi konuşma metni olarak koru
            push_text(m.group(0))

    tail = text[pos:]
    if tail.strip():
        push_text(tail)

    return events


def build_voxcpm_prompt(item: dict, ref_wav_used: bool, voice_desc: str = DEFAULT_VOICE_DESC) -> str:
    """VoxCPM2 stil parantezi + metin prompt'u üret."""
    style = item["style"].strip()
    if ref_wav_used:
        prefix = f"({style})" if style else ""
    else:
        desc = voice_desc.strip()
        if desc and style:
            prefix = f"({desc}, {style})"
        elif desc or style:
            prefix = f"({desc or style})"
        else:
            prefix = ""
    return f"{prefix}{item['tts_text']}"


# ---------------------------------------------------------------------------
# Ses yardımcıları
# ---------------------------------------------------------------------------

def _to_mono(wav):
    import numpy as np

    wav = np.asarray(wav, dtype=np.float32)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    return wav.reshape(-1)


def _resample(wav, sr_in: int, sr_out: int):
    import numpy as np

    if int(sr_in) == int(sr_out) or wav.size == 0:
        return wav.astype(np.float32)
    import librosa

    out = librosa.resample(wav.astype(np.float32), orig_sr=int(sr_in), target_sr=int(sr_out))
    return np.asarray(out, dtype=np.float32).reshape(-1)


def _trim(wav, top_db: float = 40.0):
    import numpy as np

    if wav.size == 0:
        return wav
    try:
        import librosa

        trimmed, _ = librosa.effects.trim(wav, top_db=float(top_db), frame_length=1024, hop_length=256)
        return np.asarray(trimmed, dtype=np.float32).reshape(-1) if trimmed.size else wav
    except Exception:
        return wav.astype(np.float32).reshape(-1)


def _fade(wav, sr: int, fade_in_ms: float = 10.0, fade_out_ms: float = 14.0):
    import numpy as np

    wav = np.array(wav, dtype=np.float32, copy=True)
    n = wav.size
    ni = min(n, int(sr * fade_in_ms / 1000.0))
    no = min(n, int(sr * fade_out_ms / 1000.0))
    if ni > 0:
        wav[:ni] *= np.linspace(0.0, 1.0, ni, dtype=np.float32)
    if no > 0:
        wav[n - no:] *= np.linspace(1.0, 0.0, no, dtype=np.float32)
    return wav


def scale_to_target_rms(wav, target_rms: float, max_gain: float = 3.5, peak_ceiling: float = 0.95):
    """Duyguya özel RMS hedefine ölçekle (fısıltı kısık, bağırma güçlü kalır)."""
    import numpy as np

    wav = np.asarray(wav, dtype=np.float32)
    if wav.size == 0:
        return wav
    rms = float(np.sqrt(np.mean(np.square(wav, dtype=np.float64))))
    if rms < 1e-5:
        return wav
    gain = float(np.clip(float(target_rms) / rms, 1.0 / max_gain, max_gain))
    out = wav * gain
    peak = float(np.max(np.abs(out)))
    if peak > peak_ceiling:
        out = out * (peak_ceiling / peak)
    return out.astype(np.float32)


def load_breaths(refs_dir: Path, sr: int) -> list:
    """refs/nefes_*.wav kliplerini yükle, sr'ye çevir ve tepe 1.0'a normalize et."""
    import numpy as np
    import soundfile as sf

    breaths = []
    if not Path(refs_dir).is_dir():
        return breaths
    for p in sorted(Path(refs_dir).glob("nefes_*.wav")):
        try:
            wav, sr_in = sf.read(str(p), dtype="float32", always_2d=False)
        except Exception as exc:
            print(f"[nefes] okunamadı: {p.name}: {exc}")
            continue
        wav = _trim(_resample(_to_mono(wav), sr_in, sr), top_db=35.0)
        if wav.size == 0:
            continue
        peak = float(np.max(np.abs(wav)))
        if peak > 1e-6:
            wav = (wav / peak).astype(np.float32)
        breaths.append(wav)
    return breaths


def _make_breath_segment(breaths: list, sr: int, rng: random.Random, breath_gain: float):
    import numpy as np

    if not breaths:
        return np.zeros(int(0.28 * sr), dtype=np.float32), False
    b = breaths[rng.randrange(len(breaths))]
    scaled = (b * float(breath_gain) * rng.uniform(0.85, 1.15)).astype(np.float32)
    faded = _fade(scaled, sr, 12.0, 25.0)
    pad = np.zeros(int(0.04 * sr), dtype=np.float32)
    return np.concatenate([pad, faded, pad]).astype(np.float32), True


def _natural_pause_sec(prev_item: dict, next_item: dict) -> float:
    t = prev_item["text"].rstrip().rstrip("\"'”’)]»")
    if t.endswith((".", "!", "?", "…")):
        base = 0.36
    elif t.endswith((",", ";", ":", "—", "–")):
        base = 0.24
    else:
        base = 0.18
    if prev_item["emotion"] != next_item["emotion"]:
        base += 0.06
    return base


def assemble_events(events: list[dict], speech_wavs: dict[int, object], breaths: list,
                    sr: int, rng: random.Random, breath_gain: float = DEFAULT_BREATH_GAIN):
    """Konuşma dalgaları, açık [durak]/[nefes] etiketleri ve doğal molaları birleştir."""
    import numpy as np

    parts = [np.zeros(int(0.08 * sr), dtype=np.float32)]
    last_kind = "start"
    last_speech = None
    breath_count = 0

    for idx, ev in enumerate(events):
        etype = ev["type"]
        if etype == "pause":
            parts.append(np.zeros(max(1, int(float(ev["sec"]) * sr)), dtype=np.float32))
            last_kind = "gap"
            continue
        if etype == "breath":
            seg, used_real = _make_breath_segment(breaths, sr, rng, breath_gain)
            parts.append(seg)
            if used_real:
                breath_count += 1
            last_kind = "gap"
            continue
        # speech
        wav = np.asarray(speech_wavs[idx], dtype=np.float32).reshape(-1)
        if last_kind == "speech" and last_speech is not None:
            pause_sec = _natural_pause_sec(last_speech, ev) * rng.uniform(0.9, 1.15)
            p_len = max(1, int(pause_sec * sr))
            sent_end = last_speech["text"].rstrip().rstrip("\"'”’)]»").endswith((".", "!", "?", "…"))
            if breaths and sent_end and rng.random() < 0.45:
                seg, used_real = _make_breath_segment(breaths, sr, rng, breath_gain)
                parts.append(seg)
                if used_real:
                    breath_count += 1
            else:
                parts.append(np.zeros(p_len, dtype=np.float32))
        parts.append(wav)
        last_kind = "speech"
        last_speech = ev

    parts.append(np.zeros(int(0.25 * sr), dtype=np.float32))
    return np.concatenate(parts).astype(np.float32), breath_count


def master_audio(wav, sr: int, room_tone_db: float = DEFAULT_ROOM_TONE_DB,
                 rng: random.Random | None = None):
    """Dinamik farkı (fısıltı ↔ bağırma) ezmeden hafif mastering + oda tonu uygula."""
    import numpy as np

    out = np.asarray(wav, dtype=np.float32).reshape(-1)
    try:
        import pedalboard

        board = pedalboard.Pedalboard([
            pedalboard.HighpassFilter(cutoff_frequency_hz=65.0),
            pedalboard.HighShelfFilter(cutoff_frequency_hz=7500.0, gain_db=-1.5, q=0.7),
            pedalboard.Limiter(threshold_db=-1.0),
        ])
        out = np.asarray(board(out, int(sr)), dtype=np.float32).reshape(-1)
    except ImportError:
        print("[uyarı] pedalboard kurulu değil → hafif mastering atlanıyor")
        peak = float(np.max(np.abs(out))) if out.size else 0.0
        if peak > 0.97:
            out = out * (0.97 / peak)

    if float(room_tone_db) > -120.0 and out.size:
        seed_val = rng.randrange(2 ** 32) if rng is not None else 42
        noise = np.random.default_rng(seed_val).standard_normal(out.size).astype(np.float32)
        try:
            import pedalboard

            nb = pedalboard.Pedalboard([
                pedalboard.HighpassFilter(cutoff_frequency_hz=50.0),
                pedalboard.LowpassFilter(cutoff_frequency_hz=4000.0),
            ])
            noise = np.asarray(nb(noise, int(sr)), dtype=np.float32).reshape(-1)
        except ImportError:
            pass
        n_rms = float(np.sqrt(np.mean(np.square(noise, dtype=np.float64))))
        if n_rms > 1e-9:
            target_rms = float(10.0 ** (float(room_tone_db) / 20.0))
            tone = _fade(noise * (target_rms / n_rms), sr, 40.0, 60.0)
            out = out + tone

    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.98:
        out = out * (0.98 / peak)
    return out.astype(np.float32)


def synthesize_events(model, events: list[dict], ref_wav: Path | None, args, sr_out: int) -> dict[int, object]:
    """VoxCPM2 ile her speech olayını üret, kırp ve duygu RMS'ine ölçekle."""
    import numpy as np

    speech_wavs: dict[int, object] = {}
    speech_indices = [i for i, e in enumerate(events) if e["type"] == "speech"]
    total = len(speech_indices)

    for order, idx in enumerate(speech_indices, 1):
        ev = events[idx]
        prompt = build_voxcpm_prompt(ev, ref_wav_used=(ref_wav is not None), voice_desc=args.voice_desc)
        cfg_val = float(args.cfg if args.cfg is not None else ev["cfg"])
        t0 = time.time()
        wav = model.generate(
            text=prompt,
            reference_wav_path=str(ref_wav) if ref_wav else None,
            cfg_value=cfg_val,
            inference_timesteps=int(args.steps),
            normalize=False,
            retry_badcase=True,
            seed=int(args.seed) + order,
        )
        wav = _to_mono(wav)
        if wav.size == 0:
            print(f"[voxcpm2] {order}/{total} UYARI: boş çıktı → 0.25 sn sessizlik konuyor")
            wav = np.zeros(int(0.25 * sr_out), dtype=np.float32)
        else:
            wav = _trim(wav, top_db=40.0)
            wav = scale_to_target_rms(wav, target_rms=ev["rms"], max_gain=3.5, peak_ceiling=0.95)
            wav = _fade(wav, sr_out, 10.0, 14.0)
        speech_wavs[idx] = wav
        ev["prompt"] = prompt
        ev["duration_sec"] = round(wav.size / float(sr_out), 2)
        preview = ev["tts_text"] if len(ev["tts_text"]) <= 60 else ev["tts_text"][:57] + "..."
        print(f"[voxcpm2] {order:2d}/{total} [{ev['emotion']:<9}] rms={ev['rms']:.3f} "
              f"{wav.size / sr_out:5.2f} sn ({time.time() - t0:.1f} sn) | {preview}")
    return speech_wavs


def _load_text(args) -> str:
    if args.text is not None:
        return args.text
    if args.text_file:
        if args.text_file == "-":
            return sys.stdin.read()
        p = Path(args.text_file)
        if not p.is_file():
            raise FileNotFoundError(f"Metin dosyası bulunamadı: {p}")
        return p.read_text(encoding="utf-8-sig")
    if not sys.stdin.isatty():
        data = sys.stdin.read()
        if data.strip():
            return data
    raise ValueError("Metin yok: --text, --text-file verin ya da metni stdin'den gönderin.")


def _resolve_ref(args, refs_dir: Path) -> Path | None:
    if args.no_ref:
        return None
    if args.ref_wav:
        p = Path(args.ref_wav).resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Referans ses bulunamadı: {p}")
        return p
    default_ref = refs_dir / "sakin.wav"
    return default_ref if default_ref.is_file() else None


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Yönetmen etiketli ([fisilti], [bagir], [durak:X], [nefes]) VoxCPM2 48 kHz TTS"
    )
    p.add_argument("--text", default=None, help="Seslendirilecek metin")
    p.add_argument("--text-file", default=None, help="Seslendirilecek metin dosyası (UTF-8)")
    p.add_argument("--out", default=None, help="Çıktı WAV (default: <root>/output/voxcpm2_test.wav)")
    p.add_argument("--root", type=Path, default=None, help="Proje kökü (default: scripts/..'nin atası)")
    p.add_argument("--refs-dir", default=None, help="Referans ses klasörü (default: <root>/refs)")
    p.add_argument("--ref-wav", default=None, help="Referans konuşmacı WAV (boşsa refs/sakin.wav aranır)")
    p.add_argument("--no-ref", action="store_true", help="Referanssız Voice Design modunu zorla")
    p.add_argument("--voice-desc", default=DEFAULT_VOICE_DESC,
                   help="Voice Design modu için ses tarifi")
    p.add_argument("--model-id", default=DEFAULT_MODEL_ID,
                   help=f"HF model kimliği veya yerel klasör (default: {DEFAULT_MODEL_ID})")
    p.add_argument("--steps", type=int, default=10, help="inference_timesteps (default: 10)")
    p.add_argument("--cfg", type=float, default=None,
                   help="Tüm parçalar için sabit cfg_value (boşsa duygu preset cfg'si kullanılır)")
    p.add_argument("--seed", type=int, default=42, help="Rastgelelik tohumu (default: 42)")
    p.add_argument("--breath-gain", type=float, default=DEFAULT_BREATH_GAIN,
                   help="Nefes sesi seviyesi (default: 0.08)")
    p.add_argument("--room-tone-db", type=float, default=DEFAULT_ROOM_TONE_DB,
                   help="Oda tonu RMS dBFS; <=-120 kapalı (default: -54.0)")
    p.add_argument("--no-normalize", action="store_true", help="text_normalizer adımlarını atla")
    p.add_argument("--dry-run", action="store_true",
                   help="Model yüklemeden yalnız etiket ayrıştırma ve prompt önizlemesi yap")
    return p.parse_args(argv)


def main(argv=None) -> int:
    import soundfile as sf

    args = parse_args(argv)
    t_start = time.time()
    root = (args.root or Path(__file__).resolve().parent.parent).resolve()
    refs_dir = Path(args.refs_dir).resolve() if args.refs_dir else (root / "refs").resolve()
    out_path = Path(args.out).resolve() if args.out else (root / "output" / "voxcpm2_test.wav").resolve()

    text = _load_text(args).strip()
    if not text:
        print("[hata] Metin boş.")
        return 1

    ref_wav = _resolve_ref(args, refs_dir)
    mode_label = f"Controllable Cloning ({ref_wav})" if ref_wav else "Voice Design (referanssız)"

    events = parse_script(text, normalize=not args.no_normalize)
    speech_count = sum(1 for e in events if e["type"] == "speech")
    if speech_count == 0:
        print("[hata] Metinde seslendirilecek konuşma parçası yok.")
        return 1

    print("=" * 70)
    print(f" VoxCPM2 Duygulu Türkçe TTS (48 kHz) | Mod: {mode_label}")
    print("=" * 70)
    for i, ev in enumerate(events, 1):
        if ev["type"] == "pause":
            print(f"  {i:2d}. [DURAK] {ev['sec']:.2f} sn")
        elif ev["type"] == "breath":
            print(f"  {i:2d}. [NEFES]")
        else:
            prompt = build_voxcpm_prompt(ev, ref_wav_used=(ref_wav is not None), voice_desc=args.voice_desc)
            print(f"  {i:2d}. [{ev['emotion']:<9}] rms={ev['rms']:.3f} cfg={ev['cfg']:.1f} -> {prompt}")

    if args.dry_run:
        return 0

    try:
        from voxcpm import VoxCPM
    except ImportError as exc:
        print(f"[hata] voxcpm kurulu değil: {exc}\n        Colab'da: !pip install -q voxcpm")
        return 1

    print(f"\n[model] yükleniyor: {args.model_id} ...")
    model = VoxCPM.from_pretrained(args.model_id, load_denoiser=False)
    sr_out = int(getattr(getattr(model, "tts_model", None), "sample_rate", SR_DEFAULT) or SR_DEFAULT)
    print(f"[model] hazır | çıkış örnekleme hızı: {sr_out} Hz")

    breaths = load_breaths(refs_dir, sr_out)
    print(f"[ref] nefes klipleri: {len(breaths)} adet (refs/nefes_*.wav)")

    speech_wavs = synthesize_events(model, events, ref_wav, args, sr_out)

    rng = random.Random(int(args.seed))
    joined, n_breaths = assemble_events(events, speech_wavs, breaths, sr_out, rng, breath_gain=float(args.breath_gain))
    final = master_audio(joined, sr_out, room_tone_db=float(args.room_tone_db), rng=rng)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_path), final.clip(-1.0, 1.0), sr_out, subtype="PCM_16", format="WAV")
    dur = final.size / float(sr_out)
    size_mb = out_path.stat().st_size / (1024 * 1024)

    sidecar = out_path.with_name(out_path.stem + ".segments.json")
    sidecar.write_text(json.dumps({
        "out": str(out_path),
        "model_id": args.model_id,
        "mode": mode_label,
        "sample_rate": sr_out,
        "duration_sec": round(dur, 2),
        "breaths_inserted": n_breaths,
        "events": events,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 70)
    print(" SESLENDİRME TAMAMLANDI")
    print("=" * 70)
    print(f"Çıktı       : {out_path} ({dur:.2f} sn, {size_mb:.2f} MB, {sr_out} Hz PCM_16)")
    print(f"Parça kaydı : {sidecar}")
    print(f"Süre        : {time.time() - t_start:.1f} sn | konuşma: {speech_count} | nefes: {n_breaths}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"[hata] {exc}")
        sys.exit(1)
