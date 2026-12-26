# -*- coding: utf-8 -*-
"""
synthesize.py — Uzun metinden doğal, iki dilli (TR/EN) kadın sesi üretimi.

Akış:
  1. Uzun metin → Qwen4 (OpenAI uyumlu, yerel ya da tünelli API) ile 6-10
     kelimelik nefes gruplarına ayrılır; her gruba dil (tr / en) ve duygu
     (sakin / merakli / vurgulu) etiketi eklenir (JSON).
     LLM kapalıysa, erişilemezse ya da çıktısı bozuksa deterministik yerel
     bölümleyici devreye girer.
  2. Her grubun metni text_normalizer ile okunuşa çevrilir (sayı, tarih, saat,
     yüzde, kısaltma, teknik İngilizce kelime telaffuzu).
  3. Her grup, fine-tune XTTS-v2 ile kendi dilinde ve duygusuna uygun referans
     sesle seslendirilir (refs/sakin.wav, refs/merakli.wav, refs/vurgulu.wav;
     eksik duygu referansı sakin/speaker.wav'a düşer).
  4. Parçalar doğal duraklamalarla birleştirilir; aralara düşük seviyeli
     gerçek nefes sesleri (refs/nefes_*.wav) yerleştirilir.
  5. pedalboard ile parlatma: oda tonu (-48 dB), yumuşak kompresör ve tiz
     yumuşatma (s/ş harfleri için HF shelf) → output/final.wav

Kullanım:
    Colab (Drive'daki model + tünelli Qwen4):
        !python scripts/synthesize.py --text-file girdi.txt \\
            --llm-base-url https://xxxx.trycloudflare.com/v1 \\
            --llm-model qwen4

    Yerel (LLM kapalı, sadece bölümleme/okunuş önizlemesi):
        py -3 scripts/synthesize.py --text "Merhaba dünya, bugün 14:30." --dry-run

    Ortam değişkenleri (CLI argümanları önceliklidir):
        QWEN_BASE_URL   ör. http://127.0.0.1:8000/v1
        QWEN_MODEL      sunucudaki model adı (boşsa /models'tan keşfedilir)
        QWEN_API_KEY    ya da OPENAI_API_KEY (yerel sunucularda gerekmeyebilir)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
import time
from pathlib import Path

SR_OUT = 24000
EMOTIONS = ("sakin", "merakli", "vurgulu")
EMOTION_REFS = {"sakin": "sakin.wav", "merakli": "merakli.wav", "vurgulu": "vurgulu.wav"}
LANGS = ("tr", "en")
ROOM_TONE_DB = -48.0
TARGET_LUFS = -16.0
DRIVE_MODEL_DIR = Path("/content/drive/MyDrive/tts_kadin_modeli")
DEFAULT_LLM_BASE_URL = "http://127.0.0.1:8000/v1"

LLM_SYSTEM_PROMPT = """Sen deneyimli bir seslendirme yönetmeni ve metin bölümleyicisin. \
Sana verilen metni, tek nefeste okunacak 6-10 kelimelik parçalara ayırır ve her parçaya dil ve duygu etiketi koyarsın.

Kurallar:
1. Metindeki kelimeleri değiştirme, eksiltme, ekleme, düzeltme veya başka dile çevirme. Yalnızca böl ve etiketle.
2. Her parça 6 ile 10 kelime arasında olsun (noktalama işaretleri kelime sayılmaz). 10 kelimeyi ancak zorunlu hallerde en fazla 12'ye kadar aşabilirsin; 5 kelimenin altına inme.
3. Anlam bütünlüğünü koru. Cümleyi mümkünse virgül, iki nokta, noktalı virgül, tire veya bağlaç sınırından böl. Cümle bitince parçayı orada bitir; cümleleri birbirine karıştırma.
4. Her parça için:
   - "text": parçanın orijinal metni (dokunulmamış haliyle)
   - "lang": parçanın dili -> "tr" veya "en". Türkçe cümle "tr"; tamamen İngilizce cümle "en" olur. Türkçe cümlenin içindeki teknik İngilizce kelimeler (cache, deploy, backend gibi) dili değiştirmez.
   - "emotion": parçanın okunma duygusu -> yalnızca şu üçünden biri:
       "sakin": normal anlatım, açıklama, bilgi verme (varsayılan)
       "merakli": soru, merak uyandıran, ilginç, heyecanlı, beklenmedik bilgi
       "vurgulu": önemli uyarı, altı çizilen nokta, emir/rica, haykırış, güçlü duygu
5. Çıktı SADECE bir JSON dizisi olsun. Açıklama, markdown, kod bloğu veya ek metin yazma.
   Örnek biçim:
   [{"text":"...","lang":"tr","emotion":"sakin"},{"text":"...","lang":"en","emotion":"merakli"}]"""

_EMOTION_ALIASES = {
    "sakin": ("sakin", "normal", "notr", "nötr", "calm", "neutral", "dingin", "duz", "düz"),
    "merakli": ("merak", "heyecan", "ilgili", "curious", "excited", "soru", "question", "meraklı"),
    "vurgulu": ("vurgu", "emph", "guclu", "güçlü", "strong", "urgent", "onemli", "önemli", "vurgulu"),
}


# ---------------------------------------------------------------------------
# Genel yardımcılar
# ---------------------------------------------------------------------------

def _word_count(text: str) -> int:
    return len(re.findall(r"\S+", text.strip()))


def _words(text: str) -> list:
    """Noktalama bağımsız kelime listesi (içerik karşılaştırması için)."""
    return re.findall(r"[^\W_]+", text.lower())


def _sentences(text: str) -> list:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _resolve_paths(args) -> dict:
    root = (args.root or Path(__file__).resolve().parent.parent).resolve()
    refs_dir = (Path(args.refs_dir).resolve() if args.refs_dir else (root / "refs").resolve())
    out_path = (Path(args.out).resolve() if args.out else (root / "output" / "final.wav").resolve())
    if args.model_dir:
        model_dir = Path(args.model_dir).resolve()
    else:
        candidates = [DRIVE_MODEL_DIR, root / "output" / "tts_kadin_modeli", root / "output" / "training"]
        model_dir = next(
            (c for c in candidates
             if c.is_dir() and (c / "config.json").is_file()
             and ((c / "model.pth").is_file() or (c / "best_model.pth").is_file())),
            candidates[0],
        )
    speaker_wav = Path(args.speaker_wav).resolve() if args.speaker_wav else None
    return {
        "root": root,
        "refs_dir": refs_dir,
        "out": out_path,
        "model_dir": model_dir,
        "speaker_wav": speaker_wav,
    }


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


# ---------------------------------------------------------------------------
# 1) Qwen4 (OpenAI uyumlu API) ile bölümleme + etiketleme
# ---------------------------------------------------------------------------

class LLMUnavailable(RuntimeError):
    """LLM sunucusuna hiç ulaşılamadı (tüm metin için yerel bölümleyiciye düşülür)."""


def _chat_url(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _models_url(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]
    if not base.endswith("/v1"):
        base += "/v1"
    return base + "/models"


def _llm_headers(api_key: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _discover_model(base_url: str, headers: dict, timeout: float):
    """Sunucudaki ilk model kimliğini /models'tan öğren (bulunamazsa None)."""
    try:
        import requests

        resp = requests.get(_models_url(base_url), headers=headers, timeout=min(timeout, 15.0))
        resp.raise_for_status()
        data = resp.json()
        items = data.get("data") if isinstance(data, dict) else data
        if isinstance(items, list):
            ids = [it.get("id") for it in items if isinstance(it, dict) and it.get("id")]
            if ids:
                return ids[0]
    except Exception:
        pass
    return None


def _build_llm_config(args, verbose: bool = True) -> dict:
    base_url = args.llm_base_url or os.environ.get("QWEN_BASE_URL") or DEFAULT_LLM_BASE_URL
    api_key = args.llm_api_key
    if api_key is None:
        api_key = os.environ.get("QWEN_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
    headers = _llm_headers(api_key)
    model = args.llm_model or os.environ.get("QWEN_MODEL") or ""
    if not model:
        model = _discover_model(base_url, headers, float(args.llm_timeout)) or "qwen4"
        if verbose:
            print(f"[llm] model otomatik seçildi: {model}")
    cfg = {
        "base_url": base_url,
        "url": _chat_url(base_url),
        "model": model,
        "headers": headers,
        "timeout": float(args.llm_timeout),
        "temperature": float(args.llm_temperature),
        "attempts": max(1, int(args.llm_attempts)),
        "batch_words": int(args.llm_batch_words),
    }
    if verbose:
        print(f"[llm] uç nokta: {cfg['url']} | model: {cfg['model']}")
    return cfg


def _llm_chat(messages: list, cfg: dict, temperature: float) -> str:
    import requests

    payload = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    try:
        resp = requests.post(cfg["url"], headers=cfg["headers"], json=payload, timeout=cfg["timeout"])
    except (requests.ConnectionError, requests.Timeout) as exc:
        raise LLMUnavailable(f"LLM sunucusuna ulaşılamadı ({cfg['url']}): {exc}") from exc
    if resp.status_code >= 400:
        # Gövde hata mesajını da göster (model adı yanlış olabilir vb.)
        body = resp.text[:300].replace("\n", " ")
        raise RuntimeError(f"LLM HTTP {resp.status_code}: {body}")
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"LLM yanıtında 'choices' yok: {str(data)[:200]}")
    choice = choices[0] or {}
    msg = choice.get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    if not content:
        content = choice.get("text") or ""
    return str(content)


def _extract_json_list(content: str) -> list:
    """LLM çıktısından JSON dizisini sağlam biçimde çıkar (kod bloğu, düşünme vb.)."""
    text = content.strip()
    # Qwen "thinking" blokları ve markdown kod çitlerini temizle
    text = re.sub(r"<think>[\s\S]*?</think>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"```(?:json)?\s*", "", text, flags=re.IGNORECASE).replace("```", "")
    text = text.strip()
    candidates = [text]
    first, last = text.find("["), text.rfind("]")
    if first != -1 and last > first:
        candidates.append(text[first:last + 1])
    # Sözlük içine sarılmış olabilir: {"chunks":[...]} / {"segments":[...]}
    obj_first, obj_last = text.find("{"), text.rfind("}")
    if obj_first != -1 and obj_last > obj_first:
        candidates.append(text[obj_first:obj_last + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
        except Exception:
            continue
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            for key in ("chunks", "segments", "items", "groups", "parcalar", "parçalar", "data", "result"):
                if isinstance(obj.get(key), list):
                    return obj[key]
            lists = [v for v in obj.values() if isinstance(v, list)]
            if len(lists) == 1:
                return lists[0]
    raise ValueError("geçerli JSON dizisi bulunamadı")


def _norm_lang(value, text: str) -> str:
    v = str(value or "").strip().lower()
    if v.startswith("en") or v in ("english", "ingilizce", "i̇ngilizce"):
        return "en"
    if v.startswith("tr") or v in ("turkish", "türkçe", "turkce", "türk"):
        return "tr"
    # Etiket eksik/bozuksa metinden tahmin et
    from text_normalizer import split_bilingual_blocks

    blocks = split_bilingual_blocks(text)
    return blocks[0][0] if blocks else "tr"


def _norm_emotion(value) -> str:
    v = str(value or "").strip().lower()
    if v in EMOTIONS:
        return v
    for emo, aliases in _EMOTION_ALIASES.items():
        if any(a in v for a in aliases):
            return emo
    return "sakin"


def _sanitize_llm_chunks(raw: list) -> list:
    chunks = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        lang = _norm_lang(item.get("lang") or item.get("language"), text)
        emotion = _norm_emotion(item.get("emotion") or item.get("duygu"))
        chunks.append({"text": text, "lang": lang, "emotion": emotion})
    return chunks


def _same_words(original: str, chunks: list) -> bool:
    """LLM kelimeleri değiştirmeden/eksiltmeden bölmüş mü? (noktalama serbest)"""
    return _words(original) == _words(" ".join(c["text"] for c in chunks))


def _split_words_into_chunks(text: str, min_words: int, max_words: int) -> list:
    """Bir cümleyi/parçayı 6-10 kelimelik gruplara böl (noktalama sınırlarını tercih et)."""
    tokens = re.findall(r"\S+", text.strip())
    n = len(tokens)
    if n == 0:
        return []
    if n <= max_words:
        return [" ".join(tokens)]
    k = max(2, math.ceil(n / max_words))
    target = n / k
    groups, cur = [], []
    for i, tok in enumerate(tokens):
        cur.append(tok)
        remaining = n - i - 1
        groups_left = k - len(groups) - 1
        count = len(cur)
        if remaining == 0:
            groups.append(cur)
            cur = []
            break
        if count >= max_words:
            groups.append(cur)
            cur = []
            continue
        if count >= min_words and remaining <= max(groups_left, 0) * max_words:
            ends_clause = tok[-1] in ",;:—–"
            if count >= target or (ends_clause and remaining >= min_words):
                groups.append(cur)
                cur = []
    if cur:
        groups.append(cur)
    # Sonda tek kalan çok küçük parçayı (<4 kelime) öncekiyle birleştir
    if len(groups) > 1 and len(groups[-1]) < max(1, min_words - 2) \
            and len(groups[-2]) + len(groups[-1]) <= max_words + 2:
        groups[-2].extend(groups.pop())
    return [" ".join(g) for g in groups]


def _merge_tiny_chunks(chunks: list, min_words: int, max_words: int) -> list:
    """Çok kısa (< min_words-2) parçaları komşusuyla birleştir."""
    tiny = max(1, min_words - 2)
    limit = max_words + 1
    out = []
    for ch in chunks:
        wc = _word_count(ch["text"])
        if out and wc < tiny and _word_count(out[-1]["text"]) + wc <= limit:
            out[-1]["text"] = out[-1]["text"].rstrip() + " " + ch["text"].lstrip()
        else:
            out.append(dict(ch))
    if len(out) > 1 and _word_count(out[0]["text"]) < tiny \
            and _word_count(out[0]["text"]) + _word_count(out[1]["text"]) <= limit:
        out[1]["text"] = out[0]["text"].rstrip() + " " + out[1]["text"].lstrip()
        out.pop(0)
    return out


def _enforce_lengths(chunks: list, min_words: int, max_words: int) -> list:
    """LLM çıktısındaki aşırı uzun parçaları böl, çok kısa parçaları birleştir."""
    fixed = []
    for ch in chunks:
        if _word_count(ch["text"]) > max_words + 2:
            pieces = _split_words_into_chunks(ch["text"], min_words, max_words)
            for piece in pieces:
                fixed.append({"text": piece, "lang": ch["lang"], "emotion": ch["emotion"]})
        else:
            fixed.append(dict(ch))
    return _merge_tiny_chunks(fixed, min_words, max_words)


def _guess_emotion(text: str) -> str:
    t = text.strip()
    if "!" in t:
        return "vurgulu"
    if "?" in t:
        return "merakli"
    return "sakin"


def fallback_segment(text: str, min_words: int = 6, max_words: int = 10) -> list:
    """LLM'siz deterministik bölümleme: cümle sınırları + dil ve duygu sezgisi."""
    from text_normalizer import split_bilingual_blocks

    chunks = []
    for lang, block in split_bilingual_blocks(text):
        for sent in _sentences(block):
            emotion = _guess_emotion(sent)
            for piece in _split_words_into_chunks(sent, min_words, max_words):
                chunks.append({"text": piece, "lang": lang, "emotion": emotion})
    return _merge_tiny_chunks(chunks, min_words, max_words)


def _batch_text(text: str, max_words: int) -> list:
    """Uzun metni LLM istekleri için ~max_words'lük paragraf gruplarına böl."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    if not paras:
        return [text.strip()] if text.strip() else []
    if len(paras) == 1 and _word_count(paras[0]) > max_words:
        # Tek uzun paragraf: cümle sınırlarından grupla
        batches, cur, cur_w = [], [], 0
        for s in _sentences(paras[0]):
            w = _word_count(s)
            if cur and cur_w + w > max_words:
                batches.append(" ".join(cur))
                cur, cur_w = [], 0
            cur.append(s)
            cur_w += w
        if cur:
            batches.append(" ".join(cur))
        return batches
    batches, cur, cur_w = [], [], 0
    for p in paras:
        w = _word_count(p)
        if cur and cur_w + w > max_words:
            batches.append("\n\n".join(cur))
            cur, cur_w = [], 0
        cur.append(p)
        cur_w += w
    if cur:
        batches.append("\n\n".join(cur))
    return batches


def _segment_llm_batch(batch: str, cfg: dict, min_words: int, max_words: int,
                       allow_edits: bool, label: str) -> list:
    messages = [
        {"role": "system", "content": LLM_SYSTEM_PROMPT},
        {"role": "user", "content": f"METİN:\n{batch}\n\nYalnızca JSON dizisini döndür."},
    ]
    last_err = None
    content = ""
    for attempt in range(1, cfg["attempts"] + 1):
        temperature = cfg["temperature"] if attempt == 1 else (0.0 if attempt == 2 else 0.4)
        try:
            content = _llm_chat(messages, cfg, temperature)
        except LLMUnavailable:
            raise
        except Exception as exc:
            last_err = f"API hatası: {exc}"
            continue
        try:
            raw = _extract_json_list(content)
            chunks = _sanitize_llm_chunks(raw)
            if not chunks:
                raise ValueError("boş parça listesi")
            if not allow_edits and not _same_words(batch, chunks):
                raise ValueError("kelimeler orijinal metinle birebir uyuşmuyor")
            chunks = _enforce_lengths(chunks, min_words, max_words)
            if not allow_edits and not _same_words(batch, chunks):
                raise ValueError("uzunluk düzeltmesi sonrası kelimeler bozuldu")
            return chunks
        except Exception as exc:
            last_err = str(exc)
            print(f"[llm] {label}: deneme {attempt}/{cfg['attempts']} geçersiz ({exc}); düzeltme isteniyor")
            messages = messages + [
                {"role": "assistant", "content": content[:6000]},
                {"role": "user", "content": (
                    f"Bu çıktı geçersiz: {exc}. Kelimeleri değiştirmeden, 6-10 kelimelik parçalara "
                    "böl ve yalnızca geçerli JSON dizisini döndür."
                )},
            ]
    print(f"[llm] {label}: başarısız ({last_err}) → bu bölüm için yerel bölümleyici kullanılıyor")
    return fallback_segment(batch, min_words, max_words)


def segment_with_llm(text: str, cfg: dict, min_words: int = 6, max_words: int = 10,
                     allow_edits: bool = False) -> list:
    batches = _batch_text(text, cfg["batch_words"])
    chunks = []
    for i, batch in enumerate(batches, 1):
        label = f"bölüm {i}/{len(batches)}"
        try:
            chunks.extend(_segment_llm_batch(batch, cfg, min_words, max_words, allow_edits, label))
        except LLMUnavailable as exc:
            raise LLMUnavailable(str(exc)) from exc
    return chunks


# ---------------------------------------------------------------------------
# 2) Okunuş / normalizasyon
# ---------------------------------------------------------------------------

def normalize_for_tts(text: str, lang: str) -> str:
    from text_normalizer import adapt_inline_english, normalize_en, normalize_tr

    if lang == "en":
        return normalize_en(text)
    return adapt_inline_english(normalize_tr(text))


def prepare_chunks(chunks: list) -> list:
    """Her parçaya TTS'e verilecek normalize edilmiş metni ('tts_text') ekle."""
    out = []
    for ch in chunks:
        tts_text = normalize_for_tts(ch["text"], ch["lang"]).strip()
        item = dict(ch)
        item["tts_text"] = tts_text or ch["text"]
        out.append(item)
    return out


def print_chunks(chunks: list, source: str) -> None:
    total_words = sum(_word_count(c["text"]) for c in chunks)
    print(f"[bölüm] kaynak: {source} | {len(chunks)} parça | ~{total_words} kelime")
    for i, ch in enumerate(chunks, 1):
        wc = _word_count(ch["text"])
        print(f"  {i:2d}. [{ch['lang']}/{ch['emotion']:<7}] ({wc:2d}k) {ch['text']}")


# ---------------------------------------------------------------------------
# 3) XTTS-v2 yükleme + seslendirme
# ---------------------------------------------------------------------------

def _pick_device(pref: str) -> str:
    if pref and pref != "auto":
        return pref
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def load_xtts_model(model_dir: Path, device: str):
    """Drive/yerel model klasöründen fine-tune XTTS-v2'yi yükle: (model, çıkış_sr)."""
    try:
        import torch
        from TTS.tts.configs.xtts_config import XttsConfig
        from TTS.tts.models.xtts import Xtts
    except ImportError as exc:
        raise RuntimeError(
            "XTTS bağımlılıkları eksik (coqui-tts). Colab'da: !pip install -q coqui-tts"
        ) from exc

    model_dir = Path(model_dir)
    config_path = model_dir / "config.json"
    if not config_path.is_file():
        raise FileNotFoundError(
            f"XTTS modeli bulunamadı: {config_path}\n"
            "        Önce scripts/train_xtts_bilingual.py ile eğitin ya da --model-dir verin."
        )
    ckpt = model_dir / "model.pth"
    if not ckpt.is_file():
        best = model_dir / "best_model.pth"
        if not best.is_file():
            raise FileNotFoundError(
                f"model.pth (veya best_model.pth) bulunamadı: {model_dir}"
            )
        ckpt = best

    config = XttsConfig()
    config.load_json(str(config_path))
    model = Xtts(config)
    vocab_path = model_dir / "vocab.json"
    load_kwargs = {
        "checkpoint_dir": str(model_dir),
        "checkpoint_path": str(ckpt),
        "eval": True,
    }
    if vocab_path.is_file():
        load_kwargs["vocab_path"] = str(vocab_path)
    model.load_checkpoint(config, **load_kwargs)
    model.to(torch.device(device))
    model.eval()
    audio_cfg = getattr(config, "audio", None)
    sr = int(getattr(audio_cfg, "output_sample_rate", SR_OUT) or SR_OUT)
    return model, sr


def resolve_refs(refs_dir: Path, speaker_wav, model_dir: Path) -> dict:
    """duygu → referans wav yolu. Eksik duygu referansı sakin/speaker.wav'a düşer."""
    refs_dir = Path(refs_dir)
    sakin = refs_dir / EMOTION_REFS["sakin"]
    if speaker_wav and Path(speaker_wav).is_file():
        sakin = Path(speaker_wav)
    elif not sakin.is_file():
        alt = Path(model_dir) / "speaker.wav"
        if alt.is_file():
            sakin = alt
    if not sakin.is_file():
        raise FileNotFoundError(
            f"Referans ses bulunamadı: {refs_dir / 'sakin.wav'} (ya da --speaker-wav / model speaker.wav).\n"
            f"        Beklenen: {refs_dir / 'sakin.wav'}, {refs_dir / 'merakli.wav'}, {refs_dir / 'vurgulu.wav'}"
        )
    refs = {"sakin": sakin}
    for emo in EMOTIONS[1:]:
        p = refs_dir / EMOTION_REFS[emo]
        if p.is_file():
            refs[emo] = p
        else:
            print(f"[uyarı] {p.name} yok → {emo} için {sakin.name} kullanılacak")
            refs[emo] = sakin
    return refs


def load_conditioning_latents(model, refs: dict, needed: set, args) -> dict:
    """Her duygu için referans sesten koşullama latentlerini bir kez hesapla."""
    latents = {}
    by_path = {}
    for emo in EMOTIONS:
        if emo not in needed:
            continue
        path = refs[emo]
        key = str(path.resolve())
        if key in by_path:
            latents[emo] = by_path[key]
            print(f"[ref] {emo:<7} ← {path} (aynı referans, yeniden hesaplanmadı)")
            continue
        gcl, se = model.get_conditioning_latents(
            audio_path=[str(path)],
            max_ref_length=int(args.max_ref_len),
            gpt_cond_len=int(args.gpt_cond_len),
            gpt_cond_chunk_len=int(args.gpt_cond_chunk_len),
            sound_norm_refs=bool(args.ref_norm),
        )
        by_path[key] = (gcl, se)
        latents[emo] = (gcl, se)
        print(f"[ref] {emo:<7} ← {path}")
    return latents


def synthesize_chunks(model, chunks: list, latents: dict, sr_out: int, args, seed: int = 0) -> list:
    """Parçaları kendi dili + duygu referansıyla seslendir; işlenmiş dalga listesi döndür."""
    import numpy as np
    import torch

    wavs = []
    total = len(chunks)
    for i, ch in enumerate(chunks, 1):
        gcl, se = latents[ch["emotion"]]
        torch.manual_seed(seed + i)
        t0 = time.time()
        with torch.inference_mode():
            out = model.inference(
                ch["tts_text"],
                ch["lang"],
                gcl,
                se,
                temperature=float(args.temperature),
                length_penalty=float(args.length_penalty),
                repetition_penalty=float(args.repetition_penalty),
                top_k=int(args.top_k),
                top_p=float(args.top_p),
                speed=float(args.speed),
                enable_text_splitting=False,
            )
        wav = out["wav"] if isinstance(out, dict) else out
        if hasattr(wav, "detach"):
            wav = wav.detach().cpu().numpy()
        wav = np.asarray(wav, dtype=np.float32).reshape(-1)
        if wav.size == 0:
            print(f"[tts] {i}/{total} UYARI: boş çıktı → 0.25 sn sessizlik konuyor")
            wav = np.zeros(int(0.25 * sr_out), dtype=np.float32)
        else:
            wav = _trim(wav, sr_out, top_db=float(args.trim_db))
            if wav.size == 0:
                wav = np.zeros(int(0.25 * sr_out), dtype=np.float32)
            wav = _rms_level(wav, target_rms=0.09)
            wav = _fade(wav, sr_out, 10.0, 14.0)
        wavs.append(wav)
        preview = ch["tts_text"] if len(ch["tts_text"]) <= 64 else ch["tts_text"][:61] + "..."
        print(f"[tts] {i:2d}/{total} {ch['lang']}/{ch['emotion']:<7} "
              f"{wav.size / sr_out:5.2f} sn ({time.time() - t0:.1f} sn) | {preview}")
    return wavs


# ---------------------------------------------------------------------------
# 4) Ses yardımcıları + birleştirme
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


def _trim(wav, sr: int, top_db: float = 38.0):
    import numpy as np

    if wav.size == 0:
        return wav
    try:
        import librosa

        trimmed, _ = librosa.effects.trim(wav, top_db=float(top_db), frame_length=1024, hop_length=256)
        return np.asarray(trimmed, dtype=np.float32).reshape(-1)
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


def _rms_level(wav, target_rms: float = 0.09, max_gain: float = 2.5):
    import numpy as np

    if wav.size == 0:
        return wav
    rms = float(np.sqrt(np.mean(np.square(wav, dtype=np.float64))))
    if rms < 1e-5:
        return wav
    gain = float(np.clip(target_rms / rms, 1.0 / max_gain, max_gain))
    return (wav * gain).astype(np.float32)


def load_breaths(refs_dir: Path, sr: int) -> list:
    """refs/nefes_*.wav dosyalarını yükle; tepe 1.0'a normalize, kırpılmış halde döndür."""
    import numpy as np
    import soundfile as sf

    breaths = []
    for p in sorted(Path(refs_dir).glob("nefes_*.wav")):
        try:
            wav, sr_in = sf.read(str(p), dtype="float32", always_2d=False)
        except Exception as exc:
            print(f"[nefes] okunamadı: {p.name}: {exc}")
            continue
        wav = _to_mono(wav)
        wav = _resample(wav, sr_in, sr)
        wav = _trim(wav, sr, top_db=35.0)
        if wav.size == 0:
            continue
        peak = float(np.max(np.abs(wav)))
        if peak > 1e-6:
            wav = (wav / peak).astype(np.float32)
        breaths.append(wav)
    return breaths


def _ends_sentence(text: str) -> bool:
    t = text.rstrip().rstrip("\"'”’)]»")
    return t.endswith((".", "!", "?", "…"))


def _pause_after(text: str, prev_emotion: str, next_emotion: str) -> float:
    t = text.rstrip().rstrip("\"'”’)]»")
    if t.endswith((".", "!", "?", "…")):
        pause = 0.42
    elif t.endswith((",", ";", ":", "—", "–")):
        pause = 0.26
    else:
        pause = 0.20
    if prev_emotion != next_emotion:
        pause += 0.06
    return pause


def assemble(chunks: list, wavs: list, breaths: list, sr: int, rng: random.Random,
             breath_gain: float = 0.06) -> tuple:
    """Parçaları doğal duraklamalarla birleştir; molalara düşük seviyeli nefesler koy."""
    import numpy as np

    parts = [np.zeros(int(0.08 * sr), dtype=np.float32)]
    breath_count = 0
    for i, (ch, wav) in enumerate(zip(chunks, wavs)):
        if i > 0:
            prev = chunks[i - 1]
            base = _pause_after(prev["text"], prev["emotion"], ch["emotion"])
            pause = base * rng.uniform(0.85, 1.20)
            p_len = max(1, int(pause * sr))
            sent_end = _ends_sentence(prev["text"])
            prob = 0.55 if sent_end else 0.22
            region = None
            if breaths and rng.random() < prob:
                b = breaths[rng.randrange(len(breaths))]
                b_scaled = (b * float(breath_gain) * rng.uniform(0.8, 1.15)).astype(np.float32)
                b_faded = _fade(b_scaled, sr, 12.0, 25.0)
                # Nefes molaya sığmıyorsa molayı nefes + 60 ms olacak kadar uzat
                p_len = max(p_len, b_faded.size + int(0.06 * sr))
                region = np.zeros(p_len, dtype=np.float32)
                start = max(0, (p_len - b_faded.size) // 2)
                end = min(p_len, start + b_faded.size)
                region[start:end] += b_faded[: end - start]
                breath_count += 1
            parts.append(region if region is not None else np.zeros(p_len, dtype=np.float32))
        parts.append(np.asarray(wav, dtype=np.float32).reshape(-1))
    parts.append(np.zeros(int(0.30 * sr), dtype=np.float32))
    return np.concatenate(parts).astype(np.float32), breath_count


# ---------------------------------------------------------------------------
# 5) Parlatma: pedalboard + oda tonu + loudness
# ---------------------------------------------------------------------------

def polish(wav, sr: int):
    """pedalboard zinciri: rumble kesme, tiz yumuşatma (s/ş), yumuşak kompresör."""
    import numpy as np

    try:
        import pedalboard
    except ImportError:
        print("[uyarı] pedalboard kurulu değil → parlatma atlanıyor (pip install pedalboard)")
        return np.asarray(wav, dtype=np.float32)
    board = pedalboard.Pedalboard([
        pedalboard.HighpassFilter(cutoff_frequency_hz=70.0),
        pedalboard.HighShelfFilter(cutoff_frequency_hz=5500.0, gain_db=-2.5, q=0.7),
        pedalboard.LowpassFilter(cutoff_frequency_hz=11500.0),
        pedalboard.Compressor(threshold_db=-18.0, ratio=2.5, attack_ms=8.0, release_ms=140.0),
    ])
    out = board(np.asarray(wav, dtype=np.float32), int(sr))
    return np.asarray(out, dtype=np.float32).reshape(-1)


def loudness_normalize(wav, sr: int, target_lufs: float = TARGET_LUFS, peak_ceiling: float = 0.97):
    import numpy as np

    wav = np.asarray(wav, dtype=np.float32)
    try:
        import pyloudnorm as pyln

        meter = pyln.Meter(int(sr))
        lufs = float(meter.integrated_loudness(wav.astype(np.float64)))
        if np.isfinite(lufs) and lufs > -60.0:
            wav = wav * float(10.0 ** ((float(target_lufs) - lufs) / 20.0))
            print(f"[ses] loudness: {lufs:.1f} LUFS → {float(target_lufs):.1f} LUFS")
        else:
            print("[uyarı] loudness ölçülemedi; tepe normalizasyonu yapılıyor")
    except Exception as exc:
        print(f"[uyarı] pyloudnorm kullanılamadı ({exc}); tepe normalizasyonu yapılıyor")
    peak = float(np.max(np.abs(wav))) if wav.size else 0.0
    if peak > peak_ceiling:
        wav = wav * (peak_ceiling / peak)
    return wav.astype(np.float32)


def make_room_tone(n: int, sr: int, rng: random.Random, level_db: float = ROOM_TONE_DB):
    """Hafif renkli beyaz gürültüden, hedef dBFS RMS seviyesinde oda tonu üret."""
    import numpy as np

    noise = np.random.default_rng(rng.randrange(2 ** 32)).standard_normal(int(n)).astype(np.float32)
    try:
        import pedalboard

        board = pedalboard.Pedalboard([
            pedalboard.HighpassFilter(cutoff_frequency_hz=50.0),
            pedalboard.LowpassFilter(cutoff_frequency_hz=4000.0),
        ])
        noise = np.asarray(board(noise, int(sr)), dtype=np.float32).reshape(-1)
    except Exception:
        pass
    rms = float(np.sqrt(np.mean(np.square(noise, dtype=np.float64)))) if noise.size else 0.0
    if rms < 1e-9:
        return np.zeros(n, dtype=np.float32)
    target_rms = float(10.0 ** (float(level_db) / 20.0))
    return (noise * (target_rms / rms)).astype(np.float32)


def write_wav(path: Path, wav, sr: int) -> None:
    import numpy as np
    import soundfile as sf

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(np.asarray(wav, dtype=np.float32), -1.0, 1.0), int(sr),
             subtype="PCM_16", format="WAV")


def save_chunks_json(path: Path, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Uzun metin → Qwen4 bölümleme/duygu etiketleme → XTTS-v2 → pedalboard → output/final.wav"
    )
    p.add_argument("--text", default=None, help="Seslendirilecek metin (doğrudan)")
    p.add_argument("--text-file", default=None, help="Seslendirilecek metin dosyası (UTF-8)")
    p.add_argument("--out", default=None, help="Çıktı WAV (default: <root>/output/final.wav)")
    p.add_argument("--root", type=Path, default=None, help="Proje kökü (default: scripts/..'nin atası)")
    p.add_argument("--refs-dir", default=None, help="Duygu + nefes referans klasörü (default: <root>/refs)")
    p.add_argument("--model-dir", default=None,
                   help="Fine-tune XTTS model klasörü (default: Drive → output/tts_kadin_modeli → output/training)")
    p.add_argument("--speaker-wav", default=None, help="sakin referansı yerine kullanılacak ses (opsiyonel)")
    p.add_argument("--device", default="auto", help="cuda / cpu / auto (default: auto)")
    p.add_argument("--seed", type=int, default=42, help="Tohum (duraklama/nefes/oda tonu/XTTS) (default: 42)")
    p.add_argument("--dry-run", action="store_true",
                   help="Sadece bölümle + okunuşları yazdır (XTTS/ses üretimi yapma)")
    p.add_argument("--chunks-out", default=None, help="Parça listesini JSON olarak kaydet")

    # Bölümleme
    p.add_argument("--min-words", type=int, default=6, help="Parça başına min kelime (default: 6)")
    p.add_argument("--max-words", type=int, default=10, help="Parça başına max kelime (default: 10)")

    # Qwen4 (OpenAI uyumlu)
    p.add_argument("--llm-base-url", default=None, help="OpenAI uyumlu API kökü (env: QWEN_BASE_URL)")
    p.add_argument("--llm-model", default=None, help="Model adı (env: QWEN_MODEL; boşsa otomatik bulunur)")
    p.add_argument("--llm-api-key", default=None, help="API anahtarı (env: QWEN_API_KEY / OPENAI_API_KEY)")
    p.add_argument("--llm-timeout", type=float, default=120.0, help="İstek zaman aşımı sn (default: 120)")
    p.add_argument("--llm-temperature", type=float, default=0.2, help="Örnekleme sıcaklığı (default: 0.2)")
    p.add_argument("--llm-attempts", type=int, default=3, help="Geçersiz JSON'da deneme sayısı (default: 3)")
    p.add_argument("--llm-batch-words", type=int, default=500,
                   help="Tek LLM isteğine girecek yaklaşık kelime (default: 500)")
    p.add_argument("--no-llm", action="store_true", help="LLM'i atla, yerel bölümleyiciyi kullan")
    p.add_argument("--allow-llm-edits", action="store_true",
                   help="LLM metni değiştirse bile kabul et (varsayılan: kelimeler birebir korunmalı)")

    # XTTS
    p.add_argument("--gpt-cond-len", type=int, default=30, help="Koşullama sesi uzunluğu sn (default: 30)")
    p.add_argument("--gpt-cond-chunk-len", type=int, default=6, help="Koşullama parça uzunluğu sn (default: 6)")
    p.add_argument("--max-ref-len", type=int, default=30, help="Referans sesin maks. kullanılacak sn'si (default: 30)")
    p.add_argument("--no-ref-norm", dest="ref_norm", action="store_false",
                   help="Referans sesi 0.75 tepeye normalize etme (sound_norm_refs=False)")
    p.set_defaults(ref_norm=True)
    p.add_argument("--temperature", type=float, default=0.70, help="XTTS örnekleme sıcaklığı (default: 0.70)")
    p.add_argument("--length-penalty", type=float, default=1.0, help="Uzunluk cezası (default: 1.0)")
    p.add_argument("--repetition-penalty", type=float, default=10.0, help="Tekrar cezası (default: 10.0)")
    p.add_argument("--top-k", type=int, default=50, help="top_k (default: 50)")
    p.add_argument("--top-p", type=float, default=0.85, help="top_p (default: 0.85)")
    p.add_argument("--speed", type=float, default=1.0, help="Konuşma hızı çarpanı (default: 1.0)")
    p.add_argument("--trim-db", type=float, default=38.0,
                   help="Parça başı sessizlik kırpma eşiği dB (default: 38; düşük=az kırp)")

    # Birleştirme + parlatma
    p.add_argument("--breath-gain", type=float, default=0.06,
                   help="Nefes seviyesi (tepe çarpanı, default: 0.06 ≈ -24 dB)")
    p.add_argument("--target-lufs", type=float, default=TARGET_LUFS,
                   help="Hedef loudness (default: -16 LUFS)")
    p.add_argument("--room-tone-db", type=float, default=ROOM_TONE_DB,
                   help="Oda tonu RMS seviyesi (default: -48 dBFS)")
    return p.parse_args(argv)


# ---------------------------------------------------------------------------
# Ana akış
# ---------------------------------------------------------------------------

def run(args) -> int:
    t_start = time.time()
    paths = _resolve_paths(args)
    print("=" * 70)
    print(" XTTS-v2 iki dilli (TR/EN) seslendirme — Qwen4 + pedalboard")
    print("=" * 70)
    text = _load_text(args).lstrip("\ufeff").strip()
    if not text:
        print("[hata] Metin boş.")
        return 1

    # --- 1) Bölümleme + etiketleme ---
    min_w, max_w = int(args.min_words), int(args.max_words)
    if args.no_llm:
        chunks = fallback_segment(text, min_w, max_w)
        source = "yerel bölümleyici"
    else:
        try:
            llm_cfg = _build_llm_config(args)
            chunks = segment_with_llm(text, llm_cfg, min_w, max_w, allow_edits=bool(args.allow_llm_edits))
            source = f"qwen ({llm_cfg['model']})"
        except LLMUnavailable as exc:
            print(f"[llm] kullanılamadı: {exc}")
            print("[llm] → tüm metin için yerel bölümleyici kullanılıyor")
            chunks = fallback_segment(text, min_w, max_w)
            source = "yerel bölümleyici"
        except Exception as exc:
            print(f"[uyarı] LLM bölümleme hatası: {exc} → yerel bölümleyici")
            chunks = fallback_segment(text, min_w, max_w)
            source = "yerel bölümleyici"
    if not chunks:
        print("[hata] Metinden hiç parça üretilemedi.")
        return 1

    chunks = prepare_chunks(chunks)
    print_chunks(chunks, source)

    if args.dry_run:
        print("-" * 70)
        print(" Okunuşlar (TTS'e gidecek metin):")
        for i, ch in enumerate(chunks, 1):
            print(f"  {i:2d}. [{ch['lang']}] {ch['tts_text']}")
        payload = {"text": text, "source": source, "chunks": chunks}
        print("-" * 70)
        print(json.dumps(payload["chunks"], ensure_ascii=False, indent=2))
        if args.chunks_out:
            save_chunks_json(Path(args.chunks_out), payload)
            print(f"[json] {args.chunks_out}")
        return 0

    # --- 2) Referanslar ---
    refs = resolve_refs(paths["refs_dir"], paths["speaker_wav"], paths["model_dir"])

    # --- 3) XTTS-v2 yükle + nefesler + parçaları seslendir ---
    device = _pick_device(args.device)
    print(f"[model] yükleniyor: {paths['model_dir']} | cihaz: {device}")
    model, sr_out = load_xtts_model(paths["model_dir"], device)
    sr_out = int(sr_out or SR_OUT)
    breaths = load_breaths(paths["refs_dir"], sr_out)
    print(f"[ref] nefes sesleri: {len(breaths)} adet (refs/nefes_*.wav)")
    latents = load_conditioning_latents(model, refs, {c["emotion"] for c in chunks}, args)
    wavs = synthesize_chunks(model, chunks, latents, sr_out, args, seed=int(args.seed))
    for ch, wav in zip(chunks, wavs):
        ch["duration_sec"] = round(wav.size / sr_out, 2)

    # --- 4) Birleştir (duraklamalar + nefesler) ---
    rng = random.Random(int(args.seed))
    joined, n_breaths = assemble(chunks, wavs, breaths, sr_out, rng, breath_gain=float(args.breath_gain))
    print(f"[birleştir] {joined.size / sr_out:.2f} sn | {len(chunks)} parça | {n_breaths} nefes")

    # --- 5) Parlatma + oda tonu + loudness ---
    polished = polish(joined, sr_out)
    normalized = loudness_normalize(polished, sr_out, float(args.target_lufs))
    final = normalized

    if float(args.room_tone_db) > -120.0:
        tone = make_room_tone(final.size, sr_out, rng, float(args.room_tone_db))
        tone = _fade(tone, sr_out, 40.0, 60.0)
        final = final + tone
        peak = float(max(abs(float(final.max())), abs(float(final.min())))) if final.size else 0.0
        if peak > 0.98:
            final = final * (0.98 / peak)
        print(f"[oda tonu] RMS {float(args.room_tone_db):.1f} dBFS eklendi")

    # --- Yaz ---
    out_path = paths["out"]
    write_wav(out_path, final, sr_out)
    dur = final.size / sr_out
    sidecar = out_path.with_name(out_path.stem + ".chunks.json")
    save_chunks_json(sidecar, {
        "out": str(out_path),
        "source": source,
        "duration_sec": round(dur, 2),
        "sample_rate": sr_out,
        "chunks": chunks,
    })
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print("\n" + "=" * 70)
    print(" SESLENDİRME TAMAMLANDI")
    print("=" * 70)
    print(f"Çıktı       : {out_path}  ({dur:.2f} sn, {size_mb:.2f} MB, {sr_out} Hz PCM16)")
    print(f"Parça kaydı : {sidecar}")
    print(f"Süre        : {time.time() - t_start:.1f} sn | parça: {len(chunks)} | nefes: {n_breaths}")
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"[hata] {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
