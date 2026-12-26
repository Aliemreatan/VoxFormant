# -*- coding: utf-8 -*-
"""
VoxFormant — Türkçe IPA & Formant Ses Stüdyosu Yerel HTTP Sunucusu.

Üçlü motor mimarisi:
  1. VoxCPM2 48 kHz + Praat TD-PSOLA  (POST /api/synthesize_neural)
     - Yerel `llama-server.exe` veya Colab `VOXFORMANT_BACKEND=voxcpm_python`
     - Tüm 6 profil için gerçek Türkçe referans ses (voices/*.wav)
  2. Doğrudan IPA Nöral VITS + Praat  (POST /api/synthesize_ipa_vits)
     - Harfiyen IPA fonem ID'si ile anlık nöral sentez (tr_TR-dfki-medium.onnx)
  3. Önbellekli Hece API'si           (POST /api/synthesize_syllable)
     - `engine: "ipa_vits"` (anlık, sıfır gecikmeli) veya `"voxcpm2"` (disk önbellekli 48 kHz)

Ek uçlar:
  - GET  /api/engine_status : Motor, VRAM, Praat, VITS ve hazır referans ses durumu
  - GET  /api/sessions      : saved_sessions/ altındaki kayıtları listeler
  - POST /api/save          : WAV + JSON + CSV olarak diske kaydeder
"""
from __future__ import annotations

import atexit
import base64
import io
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import numpy as np

try:
    import requests
except ImportError:
    requests = None

try:
    import parselmouth
    from parselmouth.praat import call as praat_call
except ImportError:
    parselmouth = None
    praat_call = None

try:
    from scipy import signal as sp_signal
except ImportError:
    sp_signal = None

try:
    import onnxruntime as ort
except ImportError:
    ort = None

try:
    from huggingface_hub import hf_hub_download
except ImportError:
    hf_hub_download = None

try:
    import librosa
except ImportError:
    librosa = None

ROOT = Path(__file__).resolve().parent
SAVED_DIR = ROOT / "saved_sessions"
SYLLABLE_CACHE_DIR = ROOT / "syllable_cache"
VOICES_DIR = ROOT / "voices"
MODELS_DIR = ROOT / "models"
SCRIPTS_DIR = ROOT.parent / "scripts"
HOST = os.environ.get("VOXFORMANT_HOST", "127.0.0.1")
PORT = int(os.environ.get("VOXFORMANT_PORT", "8765"))

# Backend seçimi: "llama_server" (yerel varsayılan) veya "voxcpm_python" (Colab GPU)
VOX_BACKEND = os.environ.get("VOXFORMANT_BACKEND", "llama_server").strip().lower()

# Yerel VoxCPM2 (d:\D\merak\ üzerinden)
LLAMA_SERVER_EXE = Path(os.environ.get("VOX_LLAMA_SERVER", r"d:\D\merak\tools\llama_voxcpm\llama-server.exe"))
MODEL_GGUF = Path(os.environ.get("VOX_MODEL_GGUF", r"d:\D\merak\assets\voxcpm_models\VoxCPM2-Q8_0.gguf"))
MMPROJ_GGUF = Path(os.environ.get("VOX_MMPROJ_GGUF", r"d:\D\merak\assets\voxcpm_models\mmproj-VoxCPM2-BF16.gguf"))
REF_SAKIN_PRIMARY = ROOT.parent / "refs" / "sakin.wav"
REF_SAKIN_FALLBACK = Path(r"d:\D\merak\assets\voxcpm_voices\sakin.wav")

VOX_HOST = "127.0.0.1"
VOX_PORT = 8095
VOX_URL = f"http://{VOX_HOST}:{VOX_PORT}"
DEFAULT_FLOW_STEPS = 12
SYLLABLE_FLOW_STEPS = 8

# Doğrudan IPA Nöral VITS (Piper ONNX — CC BY / MIT)
VITS_HF_REPO = "rhasspy/piper-voices"
VITS_ONNX_REMOTE = "tr/tr_TR/dfki/medium/tr_TR-dfki-medium.onnx"
VITS_JSON_REMOTE = "tr/tr_TR/dfki/medium/tr_TR-dfki-medium.onnx.json"
VITS_BASE_F0 = 125.0
VITS_BASE_VTL = 0.96 * (1.0 + 0.18 * (-0.15))

PRESET_PERSONAS = {
    "kadin": {
        "use_ref": True,
        "ref_file": "kadin.wav",
        "desc": "young Turkish woman in her late twenties, warm clear studio voice",
        "base_f0": 224.0,
        "base_vtl": 1.15 * (1.0 + 0.18 * 0.15),
    },
    "genc_kiz": {
        "use_ref": True,
        "ref_file": "genc_kiz.wav",
        "desc": "bright young Turkish woman in her early twenties, clear lively studio voice",
        "base_f0": 288.0,
        "base_vtl": 1.24 * (1.0 + 0.18 * 0.22),
    },
    "fisilti": {
        "use_ref": True,
        "ref_file": "fisilti.wav",
        "desc": "soft intimate whispering voice, hushed and breathy",
        "base_f0": 224.0,
        "base_vtl": 1.12 * (1.0 + 0.18 * 0.10),
    },
    "erkek": {
        "use_ref": True,
        "ref_file": "erkek.wav",
        "desc": "deep natural Turkish male narrator in his thirties, warm clear studio voice",
        "base_f0": 127.0,
        "base_vtl": 0.96 * (1.0 + 0.18 * (-0.15)),
    },
    "bas_erkek": {
        "use_ref": True,
        "ref_file": "bas_erkek.wav",
        "desc": "very deep resonant bass Turkish male voice in his forties, rich authoritative studio voice",
        "base_f0": 86.0,
        "base_vtl": 0.88 * (1.0 + 0.18 * (-0.35)),
    },
    "cocuk": {
        "use_ref": True,
        "ref_file": "cocuk.wav",
        "desc": "cheerful young child voice, light high-pitched clear studio voice",
        "base_f0": 310.0,
        "base_vtl": 1.38 * (1.0 + 0.18 * 0.35),
    },
}

EMOTION_MAP = {
    "dogal": {"style": "calm, warm natural storytelling voice, clear pronunciation", "cfg": 2.0},
    "fisilti": {"style": "very soft whispering voice, hushed, breathy, intimate, slow pace", "cfg": 2.2},
    "heyecanli": {"style": "excited, energetic, lively, enthusiastic, slightly faster pace", "cfg": 2.2},
    "vurgulu": {"style": "emphatic, firm, serious, strong deliberate stress on key words", "cfg": 2.2},
    "bagir": {"style": "shouting loudly, intense, powerful angry voice, high vocal energy", "cfg": 2.4},
    "uzgun": {"style": "sad, soft, emotional, slightly trembling, slow reflective pace", "cfg": 2.1},
}

_VOX_LOCK = threading.Lock()
_VOX_PROC: subprocess.Popen | None = None
_VOX_DEVICE_MODE: str = "unknown"
_VOX_PY_MODEL = None

_VITS_LOCK = threading.Lock()
_VITS_SESSION = None
_VITS_CONFIG: dict | None = None

_REF_B64_CACHE: dict[str, str] = {}
_BASE_SPEECH_CACHE: dict[tuple, np.ndarray] = {}
_BASE_SPEECH_CACHE_MAX = 16
_BASE_VITS_CACHE: dict[str, np.ndarray] = {}
_BASE_VITS_CACHE_MAX = 32
_SYLLABLE_SHAPED_CACHE: dict[tuple, dict] = {}
_SYLLABLE_SHAPED_CACHE_MAX = 256

_IPA_TR_ORTHO = {
    "a": "a", "ɑ": "a", "e": "e", "ɛ": "e", "æ": "e", "ə": "ı", "ɜ": "ö", "ɐ": "a",
    "ɯ": "ı", "i": "i", "ɪ": "i", "o": "o", "ɔ": "o", "œ": "ö", "ø": "ö",
    "u": "u", "ʊ": "u", "y": "ü",
    "ɑ̃": "an", "ɛ̃": "en", "ɔ̃": "on",
    "p": "p", "b": "b", "t": "t", "d": "d", "k": "k", "ɡ": "g", "c": "k", "ɟ": "g",
    "tʃ": "ç", "dʒ": "c", "ts": "ts", "dz": "dz",
    "f": "f", "v": "v", "s": "s", "z": "z", "ʃ": "ş", "ʒ": "j", "h": "h",
    "m": "m", "n": "n", "ŋ": "ng", "ɲ": "ny",
    "l": "l", "ɫ": "l", "ɾ": "r", "r": "r", "ɹ": "r", "ʎ": "ly",
    "j": "y", "ɰ": "ğ", "w": "v",
    "θ": "t", "ð": "d", "x": "h", "ç": "h", "ʁ": "r",
    "ɕ": "ş", "ʑ": "j", "q": "k", "ʔ": "", "ʕ": "a", "ħ": "h",
}

_IPA_MULTI_KEYS = ("ɑ̃", "ɛ̃", "ɔ̃", "tʃ", "dʒ", "ts", "dz")
_IPA_VOWELS = {"a", "ɑ", "e", "ɛ", "æ", "ə", "ɜ", "ɐ", "ɯ", "i", "ɪ", "o", "ɔ", "œ", "ø", "u", "ʊ", "y", "ɑ̃", "ɛ̃", "ɔ̃"}

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("audio/wav", ".wav")


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _slugify(value: str) -> str:
    s = value.strip().lower()
    tr_map = str.maketrans("çğıöşü", "cgiosu")
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return (s or "kayit")[:48]


def _resolve_base_persona_id(payload: dict, params: dict) -> str:
    cand = str(payload.get("basePersonaId") or payload.get("presetId") or "").strip().lower()
    if cand in PRESET_PERSONAS:
        return cand
    f0 = float(params.get("f0", 224.0))
    if f0 < 100.0:
        return "bas_erkek"
    if f0 < 155.0:
        return "erkek"
    if f0 > 295.0:
        return "cocuk"
    if f0 > 260.0:
        return "genc_kiz"
    return "kadin"


def _voices_ready() -> list[str]:
    ready = []
    for pid, meta in PRESET_PERSONAS.items():
        if (VOICES_DIR / meta["ref_file"]).is_file():
            ready.append(pid)
    return ready


def _get_persona_ref_path(persona_id: str) -> Path | None:
    meta = PRESET_PERSONAS.get(persona_id)
    if meta:
        cand = VOICES_DIR / meta["ref_file"]
        if cand.is_file():
            return cand
    if persona_id in ("kadin", "fisilti", "genc_kiz"):
        if REF_SAKIN_PRIMARY.is_file():
            return REF_SAKIN_PRIMARY
        if REF_SAKIN_FALLBACK.is_file():
            return REF_SAKIN_FALLBACK
    return None


def _get_ref_b64_for_persona(persona_id: str) -> tuple[str | None, Path | None]:
    p = _get_persona_ref_path(persona_id)
    if p is None:
        return None, None
    key = str(p.resolve())
    if key not in _REF_B64_CACHE:
        _REF_B64_CACHE[key] = base64.b64encode(p.read_bytes()).decode("ascii")
    return _REF_B64_CACHE[key], p


def _ipa_syllable_to_text(symbol: str, carrier_vowel: str = "a", frame_mode: str = "vcv") -> str:
    sym = symbol.strip()
    v_ipa = carrier_vowel.strip() or "a"
    v_txt = _IPA_TR_ORTHO.get(v_ipa, "a") or "a"
    c_txt = _IPA_TR_ORTHO.get(sym, sym)
    if sym in _IPA_VOWELS:
        return f"{c_txt}{c_txt}."
    if frame_mode == "cv":
        return f"{c_txt}{v_txt}."
    if frame_mode == "vc":
        return f"{v_txt}{c_txt}."
    return f"{v_txt}{c_txt}{v_txt}."


def _ipa_syllable_to_ipa(symbol: str, carrier_vowel: str = "a", frame_mode: str = "vcv") -> str:
    sym = symbol.strip()
    v_ipa = carrier_vowel.strip() if carrier_vowel.strip() in _IPA_VOWELS else "a"
    if sym in _IPA_VOWELS:
        return f"{sym}ː"
    if frame_mode == "cv":
        return f"{sym}{v_ipa}"
    if frame_mode == "vc":
        return f"{v_ipa}{sym}"
    return f"{v_ipa}{sym}{v_ipa}"


def _ipa_string_to_turkish_text(ipa: str) -> str:
    s = re.sub(r"[ˈˌˑː/]", "", ipa.strip())
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        matched = False
        for mk in _IPA_MULTI_KEYS:
            if s.startswith(mk, i):
                out.append(_IPA_TR_ORTHO[mk])
                i += len(mk)
                matched = True
                break
        if matched:
            continue
        ch = s[i]
        if ch in _IPA_TR_ORTHO:
            out.append(_IPA_TR_ORTHO[ch])
        elif ch.isspace() or ch in ".,!?;:-()…":
            out.append(ch)
        else:
            out.append(ch)
        i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _vox_files_present() -> bool:
    if VOX_BACKEND == "voxcpm_python":
        try:
            import importlib.util
            return importlib.util.find_spec("voxcpm") is not None
        except Exception:
            return False
    return (
        LLAMA_SERVER_EXE.is_file()
        and MODEL_GGUF.is_file()
        and MMPROJ_GGUF.is_file()
        and requests is not None
    )


def _vox_healthy(timeout: float = 1.5) -> bool:
    if VOX_BACKEND == "voxcpm_python":
        return _VOX_PY_MODEL is not None
    if requests is None:
        return False
    try:
        r = requests.get(f"{VOX_URL}/health", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def _stop_voxcpm_server() -> None:
    global _VOX_PROC
    proc = _VOX_PROC
    _VOX_PROC = None
    if proc is None:
        return
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


atexit.register(_stop_voxcpm_server)


def _free_vram_mib() -> int | None:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            timeout=2.0,
            stderr=subprocess.DEVNULL,
        ).decode("utf-8", errors="ignore").strip()
        first = out.splitlines()[0].strip() if out else ""
        return int(first) if first.isdigit() else None
    except Exception:
        return None


def _ensure_voxcpm_server(startup_timeout: float = 120.0) -> None:
    global _VOX_PROC, _VOX_DEVICE_MODE, _VOX_PY_MODEL
    if VOX_BACKEND == "voxcpm_python":
        if _VOX_PY_MODEL is not None:
            return
        with _VOX_LOCK:
            if _VOX_PY_MODEL is not None:
                return
            from voxcpm import VoxCPM  # type: ignore
            print("[voxcpm2] Python backend yükleniyor (openbmb/VoxCPM2) ...", flush=True)
            _VOX_PY_MODEL = VoxCPM.from_pretrained("openbmb/VoxCPM2")
            _VOX_DEVICE_MODE = "colab_gpu"
            print("[voxcpm2] Python backend hazır.", flush=True)
        return

    if _vox_healthy(timeout=1.2):
        return
    with _VOX_LOCK:
        if _vox_healthy(timeout=1.2):
            return
        if not _vox_files_present():
            raise FileNotFoundError(
                "VoxCPM2 yerel dosyaları bulunamadı "
                f"(exe={LLAMA_SERVER_EXE.is_file()}, model={MODEL_GGUF.is_file()}, "
                f"mmproj={MMPROJ_GGUF.is_file()}, requests={requests is not None})."
            )
        free_vram = _free_vram_mib()
        if free_vram is not None and free_vram >= 2800:
            gpu_args = ["-ngl", "0", "--mmproj-offload"]
            _VOX_DEVICE_MODE = "gpu"
        else:
            gpu_args = ["-ngl", "0", "--no-mmproj-offload"]
            _VOX_DEVICE_MODE = "cpu"
        cmd = [
            str(LLAMA_SERVER_EXE),
            "--host", VOX_HOST,
            "--port", str(VOX_PORT),
            "-m", str(MODEL_GGUF),
            "-mm", str(MMPROJ_GGUF),
            *gpu_args,
        ]
        vram_lbl = f"{free_vram} MiB boş" if free_vram is not None else "bilinmiyor"
        print(f"[voxcpm2] başlatılıyor ({VOX_URL}) mod={_VOX_DEVICE_MODE.upper()} (VRAM: {vram_lbl}) ...", flush=True)
        t0 = time.time()
        log_path = ROOT / "llama_server.log"
        log_f = open(log_path, "wb")
        _VOX_PROC = subprocess.Popen(
            cmd,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            cwd=str(LLAMA_SERVER_EXE.parent),
        )
        deadline = t0 + startup_timeout
        while time.time() < deadline:
            if _VOX_PROC.poll() is not None:
                try:
                    log_f.close()
                except Exception:
                    pass
                err = log_path.read_text(encoding="utf-8", errors="ignore")[-1200:] if log_path.is_file() else ""
                _VOX_PROC = None
                raise RuntimeError(f"llama-server başlatılamadı:\n{err}")
            if _vox_healthy(timeout=1.0):
                print(f"[voxcpm2] hazır ({time.time() - t0:.1f} sn)", flush=True)
                return
            time.sleep(0.5)
        _stop_voxcpm_server()
        try:
            log_f.close()
        except Exception:
            pass
        tail = log_path.read_text(encoding="utf-8", errors="ignore")[-600:] if log_path.is_file() else ""
        raise RuntimeError(f"llama-server {startup_timeout:.0f} sn içinde hazır olmadı.\n{tail}")


def _ensure_vits_session():
    global _VITS_SESSION, _VITS_CONFIG
    if _VITS_SESSION is not None and _VITS_CONFIG is not None:
        return _VITS_SESSION, _VITS_CONFIG
    with _VITS_LOCK:
        if _VITS_SESSION is not None and _VITS_CONFIG is not None:
            return _VITS_SESSION, _VITS_CONFIG
        if ort is None:
            raise RuntimeError("onnxruntime kurulu değil (`pip install onnxruntime`).")
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        onnx_local = MODELS_DIR / "tr_TR-dfki-medium.onnx"
        json_local = MODELS_DIR / "tr_TR-dfki-medium.onnx.json"
        if not onnx_local.is_file() or not json_local.is_file():
            if hf_hub_download is None:
                raise RuntimeError("huggingface_hub kurulu değil; VITS ONNX indirilemedi.")
            print("[vits] tr_TR-dfki-medium.onnx indiriliyor ...", flush=True)
            onnx_dl = Path(hf_hub_download(VITS_HF_REPO, VITS_ONNX_REMOTE))
            json_dl = Path(hf_hub_download(VITS_HF_REPO, VITS_JSON_REMOTE))
            if not onnx_local.is_file():
                onnx_local.write_bytes(onnx_dl.read_bytes())
            if not json_local.is_file():
                json_local.write_bytes(json_dl.read_bytes())
        _VITS_CONFIG = json.loads(json_local.read_text(encoding="utf-8"))
        _VITS_SESSION = ort.InferenceSession(str(onnx_local), providers=["CPUExecutionProvider"])
        print("[vits] Doğrudan IPA Nöral VITS hazır.", flush=True)
        return _VITS_SESSION, _VITS_CONFIG


def _ipa_to_vits_ids(ipa_text: str, phoneme_id_map: dict) -> list[int]:
    """IPA dizgisini doğrudan Piper-VITS phoneme_id dizisine dönüştürür."""
    s = ipa_text.strip()
    # VITS haritasındaki eşleşmeyen yaygın sembol karşılıkları
    alias = {
        "g": "ɡ",
        "…": ".",
        "\n": " ",
        "\r": " ",
        "\t": " ",
        "/": "",
        "[": "",
        "]": "",
    }
    pad = phoneme_id_map.get("_", [0])
    ids: list[int] = []
    ids.extend(phoneme_id_map.get("^", [1]))
    ids.extend(pad)

    i = 0
    while i < len(s):
        ch = alias.get(s[i], s[i])
        if not ch:
            i += 1
            continue
        if ch in phoneme_id_map:
            ids.extend(phoneme_id_map[ch])
            ids.extend(pad)
        elif ch == "t" and i + 1 < len(s) and s[i + 1] == "ʃ":
            ids.extend(phoneme_id_map.get("t", [32]))
            ids.extend(pad)
            ids.extend(phoneme_id_map.get("ʃ", [96]))
            ids.extend(pad)
            i += 1
        elif ch == "d" and i + 1 < len(s) and s[i + 1] == "ʒ":
            ids.extend(phoneme_id_map.get("d", [17]))
            ids.extend(pad)
            ids.extend(phoneme_id_map.get("ʒ", [108]))
            ids.extend(pad)
            i += 1
        i += 1

    ids.extend(phoneme_id_map.get("$", [2]))
    return ids


def _normalize_text(text: str, language: str = "tr") -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ""
    if str(SCRIPTS_DIR) not in sys.path and SCRIPTS_DIR.is_dir():
        sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        from text_normalizer import adapt_inline_english, normalize_en, normalize_tr
        if language == "en":
            return normalize_en(cleaned)
        if language == "tr":
            return adapt_inline_english(normalize_tr(cleaned))
    except Exception:
        pass
    return cleaned


def _split_chunks(text: str, max_chars: int = 190) -> list[str]:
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
            buf = ""
            for w in s.split():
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


def _read_wav_bytes(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sw == 1:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Desteklenmeyen WAV bit derinliği: {sw * 8}-bit")
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    return arr.reshape(-1).astype(np.float32), int(sr)


def _wav_bytes_pcm16(wav: np.ndarray, sr: int) -> bytes:
    pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype(np.int16)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm.tobytes())
    return bio.getvalue()


def _trim_silence(wav: np.ndarray, sr: int, thresh_ratio: float = 0.012, pad_ms: float = 28.0) -> np.ndarray:
    if wav.size == 0:
        return wav
    peak = float(np.max(np.abs(wav)))
    if peak < 1e-5:
        return wav
    win = max(1, int(sr * 0.01))
    n_win = wav.size // win
    if n_win < 2:
        return wav
    frames = wav[: n_win * win].reshape(n_win, win)
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    active = np.where(rms > max(1e-4, peak * thresh_ratio))[0]
    if active.size == 0:
        return wav
    pad = int(sr * pad_ms / 1000.0)
    start = max(0, int(active[0] * win) - pad)
    end = min(wav.size, int((active[-1] + 1) * win) + pad)
    return wav[start:end].astype(np.float32)


def _fade(wav: np.ndarray, sr: int, fade_in_ms: float = 10.0, fade_out_ms: float = 14.0) -> np.ndarray:
    out = np.array(wav, dtype=np.float32, copy=True)
    ni = min(out.size, int(sr * fade_in_ms / 1000.0))
    no = min(out.size, int(sr * fade_out_ms / 1000.0))
    if ni > 0:
        out[:ni] *= np.linspace(0.0, 1.0, ni, dtype=np.float32)
    if no > 0:
        out[out.size - no :] *= np.linspace(1.0, 0.0, no, dtype=np.float32)
    return out


def _resample_48k(wav: np.ndarray, sr_in: int) -> np.ndarray:
    sr_out = 48000
    if sr_in == sr_out or wav.size == 0:
        return wav.astype(np.float32)
    if sp_signal is not None:
        from math import gcd
        g = gcd(sr_out, int(sr_in))
        return sp_signal.resample_poly(wav, sr_out // g, int(sr_in) // g).astype(np.float32)
    n_out = max(1, int(round(wav.size * float(sr_out) / float(sr_in))))
    x_old = np.linspace(0.0, 1.0, wav.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(x_new, x_old, wav).astype(np.float32)


def _tts_request(
    prompt: str,
    ref_b64: str | None,
    ref_path: Path | None,
    cfg_scale: float,
    flow_steps: int,
    seed: int,
) -> tuple[np.ndarray, int]:
    if VOX_BACKEND == "voxcpm_python":
        kwargs: dict = {
            "text": prompt,
            "cfg_value": float(cfg_scale),
            "inference_timesteps": int(flow_steps),
        }
        if ref_path is not None and ref_path.is_file():
            kwargs["prompt_wav_path"] = str(ref_path)
        wav = _VOX_PY_MODEL.generate(**kwargs)
        sr_py = int(getattr(getattr(_VOX_PY_MODEL, "tts_model", None), "sample_rate", 48000))
        return np.asarray(wav, dtype=np.float32).reshape(-1), sr_py

    payload: dict = {
        "input": prompt,
        "cfg_scale": float(cfg_scale),
        "flow_steps": int(flow_steps),
        "seed": int(seed),
    }
    if ref_b64:
        payload["speaker_ref_b64"] = ref_b64
    r = requests.post(f"{VOX_URL}/tts", json=payload, timeout=180.0)
    if r.status_code != 200:
        raise RuntimeError(f"VoxCPM2 HTTP {r.status_code}: {r.text[:350]}")
    return _read_wav_bytes(r.content)


def _mix_breathiness(wav: np.ndarray, sr: int, breathiness: float) -> np.ndarray:
    if breathiness <= 0.22 or sp_signal is None or wav.size < int(sr * 0.04):
        return wav
    amount = _clamp((breathiness - 0.18) * 0.22, 0.0, 0.22)
    if amount <= 0.005:
        return wav
    win_len = max(16, int(sr * 0.02))
    kernel = np.ones(win_len, dtype=np.float32) / float(win_len)
    env = np.sqrt(np.convolve(wav * wav, kernel, mode="same") + 1e-10)
    rng = np.random.default_rng(12345)
    noise = rng.standard_normal(wav.size).astype(np.float32)
    sos = sp_signal.butter(3, [1200.0, min(7500.0, sr * 0.45)], btype="bandpass", fs=sr, output="sos")
    air = sp_signal.sosfilt(sos, noise).astype(np.float32)
    air /= float(np.sqrt(np.mean(air * air)) + 1e-8)
    out = wav + air * env * amount
    peak = float(np.max(np.abs(out)))
    if peak > 0.96:
        out = out * (0.96 / peak)
    return out.astype(np.float32)


def _apply_muscle_eq(wav: np.ndarray, sr: int, params: dict) -> np.ndarray:
    filters: list[str] = []

    pharynx = _clamp(float(params.get("pharynx", 0.0)), -1.0, 1.0)
    if abs(pharynx) > 0.05:
        filters.append(f"equalizer=f=950:t=q:w=1.4:g={pharynx * 4.0:.2f}")

    velum = _clamp(float(params.get("velum", 0.0)), 0.0, 1.0)
    if velum > 0.05:
        filters.append(f"equalizer=f=270:t=q:w=2.0:g={velum * 5.0:.2f}")
        filters.append(f"equalizer=f=650:t=q:w=1.8:g={-velum * 4.0:.2f}")

    lips = _clamp(float(params.get("lips", 0.0)), -1.0, 1.0)
    if abs(lips) > 0.05:
        filters.append(f"equalizer=f=2600:t=q:w=1.2:g={-lips * 3.5:.2f}")

    tongue_h = _clamp(float(params.get("tongueHeight", 0.0)), -1.0, 1.0)
    tongue_f = _clamp(float(params.get("tongueFront", 0.0)), -1.0, 1.0)
    f1_off = _clamp(float(params.get("f1Offset", 0.0)), -250.0, 300.0)
    f2_off = _clamp(float(params.get("f2Offset", 0.0)), -500.0, 500.0)
    f3_off = _clamp(float(params.get("f3Offset", 0.0)), -600.0, 600.0)
    f4_off = _clamp(float(params.get("f4Offset", 0.0)), -700.0, 700.0)
    f5_off = _clamp(float(params.get("f5Offset", 0.0)), -800.0, 800.0)

    eq_bands = [
        (550, 1.5, _clamp(-tongue_h * 2.5 + (f1_off / 250.0) * 3.5, -3.5, 3.5)),
        (1650, 1.4, _clamp(tongue_f * 2.8 + (f2_off / 500.0) * 3.5, -3.5, 3.5)),
        (2750, 1.6, _clamp((f3_off / 600.0) * 3.5, -3.5, 3.5)),
        (3600, 1.8, _clamp((f4_off / 700.0) * 3.0, -3.5, 3.5)),
        (4500, 1.8, _clamp((f5_off / 800.0) * 3.0, -3.5, 3.5)),
    ]
    for freq, q, gain in eq_bands:
        if abs(gain) > 0.25:
            filters.append(f"equalizer=f={freq}:t=q:w={q:.1f}:g={gain:.2f}")

    breathiness = _clamp(float(params.get("breathiness", 0.14)), 0.0, 1.0)
    tilt = _clamp(float(params.get("spectralTilt", 0.35)), 0.0, 1.0)
    shelf_db = _clamp((breathiness - 0.14) * 5.0 - (tilt - 0.35) * 4.0, -4.5, 4.5)
    if abs(shelf_db) > 0.3:
        filters.append(f"highshelf=f=5500:g={shelf_db:.2f}")

    if not filters:
        if sp_signal is not None:
            sos = sp_signal.butter(2, 65.0, btype="highpass", fs=sr, output="sos")
            out = sp_signal.sosfilt(sos, wav).astype(np.float32)
        else:
            out = wav.astype(np.float32)
        peak = float(np.max(np.abs(out))) if out.size else 0.0
        if peak > 0.95:
            out = out * (0.95 / peak)
        return out

    filters.append(f"highpass=f=65,alimiter=limit=0.95,aresample={int(sr)}")
    af_chain = ",".join(filters)

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf_in:
        in_path = Path(tf_in.name)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf_out:
        out_path = Path(tf_out.name)
    try:
        in_path.write_bytes(_wav_bytes_pcm16(wav, sr))
        ff = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(in_path), "-af", af_chain, "-c:a", "pcm_s16le", str(out_path)],
            capture_output=True,
        )
        if ff.returncode != 0 or not out_path.exists():
            err = ff.stderr.decode("utf-8", errors="ignore")
            raise RuntimeError(f"FFmpeg EQ hatası: {err}")
        shaped, _ = _read_wav_bytes(out_path.read_bytes())
        return shaped
    finally:
        in_path.unlink(missing_ok=True)
        out_path.unlink(missing_ok=True)


def apply_vocal_tract_shaping(
    wav: np.ndarray,
    sr: int,
    params: dict,
    persona_id: str,
    base_f0_override: float | None = None,
    base_vtl_override: float | None = None,
) -> np.ndarray:
    """Praat TD-PSOLA (`Change gender`) ile faz bozulması olmadan F0 / formant / hız dönüşümü."""
    persona = PRESET_PERSONAS.get(persona_id, PRESET_PERSONAS["kadin"])
    base_f0 = float(base_f0_override if base_f0_override is not None else persona["base_f0"])
    base_vtl = float(base_vtl_override if base_vtl_override is not None else persona["base_vtl"])

    target_f0 = _clamp(float(params.get("f0", base_f0)), 55.0, 480.0)
    f_scale = _clamp(float(params.get("formantScale", 1.15)), 0.72, 1.60)
    larynx = _clamp(float(params.get("larynxHeight", 0.0)), -1.0, 1.0)
    rate = _clamp(float(params.get("rate", 1.0)), 0.65, 1.65)

    vtl_cur = f_scale * (1.0 + 0.18 * larynx)
    formant_ratio = _clamp(vtl_cur / base_vtl, 0.72, 1.42)
    new_pitch_median = target_f0 if abs(target_f0 - base_f0) > 3.0 else 0.0
    duration_factor = (1.0 / rate) if abs(rate - 1.0) > 0.02 else 1.0

    out = wav.astype(np.float32)

    if parselmouth is not None and (
        abs(formant_ratio - 1.0) > 0.015
        or new_pitch_median > 0.0
        or abs(duration_factor - 1.0) > 0.015
    ):
        snd = parselmouth.Sound(out.astype(np.float64), sampling_frequency=float(sr))
        manipulated = praat_call(
            snd,
            "Change gender",
            55.0,
            600.0,
            float(formant_ratio),
            float(new_pitch_median),
            1.0,
            float(duration_factor),
        )
        vals = manipulated.values[0].astype(np.float32)
        vals = np.nan_to_num(vals, nan=0.0, posinf=0.0, neginf=0.0)
        if vals.size > 0:
            out = vals

    breathiness = _clamp(float(params.get("breathiness", 0.14)), 0.0, 1.0)
    out = _mix_breathiness(out, sr, breathiness)
    out = _apply_muscle_eq(out, sr, params)
    return out


def measure_real_formants(wav: np.ndarray, sr: int, target_f0: float = 215.0) -> tuple[dict, list[dict]]:
    """Praat `To Pitch` + `To Formant (burg)` ile F0–F5 ölçümü."""
    if wav.size < int(sr * 0.05):
        return ({"f0": 0, "F1": 0, "F2": 0, "F3": 0, "F4": 0, "F5": 0}, [])

    if parselmouth is not None:
        snd = parselmouth.Sound(wav.astype(np.float64), sampling_frequency=float(sr))
        max_formant = 5000.0 if float(target_f0) < 155.0 else 5500.0
        pitch = praat_call(snd, "To Pitch", 0.04, 55.0, 550.0)
        formant = praat_call(snd, "To Formant (burg)", 0.04, 5, max_formant, 0.025, 50.0)

        dur_s = float(snd.duration)
        times = np.arange(0.02, max(0.02, dur_s - 0.02), 0.04)
        timeline: list[dict] = []
        f0_vals: list[float] = []
        f_lists: list[list[float]] = [[], [], [], [], []]

        for t in times:
            t_f = float(t)
            f0_hz = float(praat_call(pitch, "Get value at time", t_f, "Hertz", "Linear"))
            if not np.isfinite(f0_hz) or not (55.0 <= f0_hz <= 550.0):
                continue
            freqs, bws = [], []
            for k in range(1, 6):
                fk = float(praat_call(formant, "Get value at time", k, t_f, "Hertz", "Linear"))
                bk = float(praat_call(formant, "Get bandwidth at time", k, t_f, "Hertz", "Linear"))
                freqs.append(fk if np.isfinite(fk) else 0.0)
                bws.append(bk if np.isfinite(bk) else 0.0)
            if not (freqs[0] > 100 and freqs[1] > freqs[0] and freqs[2] > freqs[1]):
                continue
            f0_vals.append(f0_hz)
            for k in range(5):
                if freqs[k] > 0:
                    f_lists[k].append(freqs[k])
            start_ms = round(max(0.0, (t_f - 0.02)) * 1000.0)
            timeline.append({
                "index": len(timeline) + 1,
                "symbol": "·",
                "type": "frame",
                "startMs": start_ms,
                "endMs": start_ms + 40,
                "durMs": 40,
                "f0": round(f0_hz, 1),
                "f": [round(x) for x in freqs],
                "b": [round(x) for x in bws],
                "velum": 0.0,
                "voiced": 1.0,
            })

        if len(timeline) > 300:
            step = max(1, len(timeline) // 300)
            timeline = timeline[::step][:300]

        def _med(arr: list[float]) -> int:
            return int(round(float(np.median(arr)))) if arr else 0

        return (
            {"f0": _med(f0_vals), "F1": _med(f_lists[0]), "F2": _med(f_lists[1]), "F3": _med(f_lists[2]), "F4": _med(f_lists[3]), "F5": _med(f_lists[4])},
            timeline,
        )

    return ({"f0": 0, "F1": 0, "F2": 0, "F3": 0, "F4": 0, "F5": 0}, [])


def _run_vits_raw(ipa_text: str) -> tuple[np.ndarray, bool]:
    key = ipa_text.strip()
    if key in _BASE_VITS_CACHE:
        return _BASE_VITS_CACHE[key], True
    sess, cfg = _ensure_vits_session()
    ids = _ipa_to_vits_ids(key, cfg["phoneme_id_map"])
    if len(ids) < 3:
        raise ValueError("Geçerli IPA fonemi bulunamadı.")
    inp = np.array([ids], dtype=np.int64)
    lengths = np.array([len(ids)], dtype=np.int64)
    inf = cfg.get("inference", {})
    scales = np.array(
        [
            float(inf.get("noise_scale", 0.5)),
            float(inf.get("length_scale", 1.0)),
            float(inf.get("noise_w", 0.333)),
        ],
        dtype=np.float32,
    )
    out = sess.run(None, {"input": inp, "input_lengths": lengths, "scales": scales})[0]
    wav_22k = np.asarray(out, dtype=np.float32).reshape(-1)
    sr_in = int(cfg.get("audio", {}).get("sample_rate", 22050))
    wav_48k = _fade(_trim_silence(_resample_48k(wav_22k, sr_in), 48000, thresh_ratio=0.015, pad_ms=20.0), 48000, 6.0, 12.0)
    if len(_BASE_VITS_CACHE) >= _BASE_VITS_CACHE_MAX:
        _BASE_VITS_CACHE.pop(next(iter(_BASE_VITS_CACHE)))
    _BASE_VITS_CACHE[key] = wav_48k
    return wav_48k, False


def synthesize_ipa_vits(payload: dict) -> dict:
    """Harfiyen IPA dizgisini VITS ONNX + Praat TD-PSOLA ile sentezler."""
    t0 = time.time()
    ipa_text = str(payload.get("ipaText", "")).strip()
    if not ipa_text:
        raise ValueError("Sentezlenecek IPA metni boş.")
    params = payload.get("params") or {}
    raw_wav, base_cached = _run_vits_raw(ipa_text)
    shaped = apply_vocal_tract_shaping(
        raw_wav,
        48000,
        params,
        "erkek",
        base_f0_override=VITS_BASE_F0,
        base_vtl_override=VITS_BASE_VTL,
    )
    target_f0 = float(params.get("f0", VITS_BASE_F0))
    avg_formants, timeline = measure_real_formants(shaped, 48000, target_f0=target_f0)
    wav_b64 = base64.b64encode(_wav_bytes_pcm16(shaped, 48000)).decode("ascii")
    return {
        "ok": True,
        "wavBase64": wav_b64,
        "sampleRate": 48000,
        "durationSec": round(shaped.size / 48000.0, 2),
        "avgFormants": avg_formants,
        "timeline": timeline,
        "engine": "ipa_vits_praat",
        "baseCached": base_cached,
        "elapsedSec": round(time.time() - t0, 2),
    }


def synthesize_syllable(payload: dict) -> dict:
    symbol = str(payload.get("symbol", "p")).strip()
    carrier_vowel = str(payload.get("carrierVowel", "a")).strip() or "a"
    frame_mode = str(payload.get("frameMode", "vcv")).strip().lower()
    if frame_mode not in ("vcv", "cv", "vc"):
        frame_mode = "vcv"
    engine = str(payload.get("engine", "ipa_vits")).strip().lower()
    emotion_id = str(payload.get("emotion", "dogal")).strip().lower()
    params = payload.get("params") or {}
    base_persona_id = _resolve_base_persona_id(payload, params)

    syllable_text = _ipa_syllable_to_text(symbol, carrier_vowel, frame_mode)
    syllable_ipa = _ipa_syllable_to_ipa(symbol, carrier_vowel, frame_mode)

    if engine == "ipa_vits":
        t0 = time.time()
        raw_wav, base_cached = _run_vits_raw(syllable_ipa)
        shaped = apply_vocal_tract_shaping(
            raw_wav,
            48000,
            params,
            "erkek",
            base_f0_override=VITS_BASE_F0,
            base_vtl_override=VITS_BASE_VTL,
        )
        wav_b64 = base64.b64encode(_wav_bytes_pcm16(shaped, 48000)).decode("ascii")
        return {
            "ok": True,
            "wavBase64": wav_b64,
            "sampleRate": 48000,
            "durationSec": round(shaped.size / 48000.0, 2),
            "syllableText": syllable_ipa,
            "engine": "ipa_vits",
            "basePersonaId": "dfki",
            "baseCached": base_cached,
            "cached": base_cached,
            "elapsedSec": round(time.time() - t0, 3),
        }

    shaping_key = (
        round(float(params.get("f0", 224.0)), 0),
        round(float(params.get("formantScale", 1.15)), 2),
        round(float(params.get("larynxHeight", 0.0)), 2),
        round(float(params.get("pharynx", 0.0)), 2),
        round(float(params.get("velum", 0.0)), 2),
        round(float(params.get("lips", 0.0)), 2),
        round(float(params.get("breathiness", 0.14)), 2),
        round(float(params.get("rate", 1.0)), 2),
    )
    cache_key = ("voxcpm2", syllable_text, base_persona_id, emotion_id, shaping_key)
    if cache_key in _SYLLABLE_SHAPED_CACHE:
        cached = dict(_SYLLABLE_SHAPED_CACHE[cache_key])
        cached["cached"] = True
        return cached

    SYLLABLE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    base_wav_path = SYLLABLE_CACHE_DIR / f"{base_persona_id}_{_slugify(syllable_text)}.wav"
    sr_out = 48000
    base_cached = False

    if base_wav_path.is_file():
        raw_wav, sr_got = _read_wav_bytes(base_wav_path.read_bytes())
        raw_wav = _resample_48k(raw_wav, sr_got)
        base_cached = True
    else:
        persona = PRESET_PERSONAS.get(base_persona_id, PRESET_PERSONAS["kadin"])
        ref_b64, ref_path = _get_ref_b64_for_persona(base_persona_id)
        _ensure_voxcpm_server()

        if ref_b64 or ref_path:
            prompt = f"(calm clear Turkish pronunciation){syllable_text}"
        else:
            prompt = f"({persona['desc']}, calm clear Turkish pronunciation){syllable_text}"

        best_wav: np.ndarray | None = None
        best_dur = float("inf")
        for attempt in range(3):
            wav_c, sr_got = _tts_request(prompt, ref_b64, ref_path, 2.0, SYLLABLE_FLOW_STEPS, 42 + 101 * attempt)
            wav_c = _resample_48k(wav_c, sr_got)
            dur = wav_c.size / float(sr_out)
            if wav_c.size > 0 and dur < best_dur:
                best_wav = wav_c
                best_dur = dur
            if wav_c.size > 0 and dur <= 2.6:
                break

        raw_wav = best_wav if best_wav is not None else np.zeros(int(0.2 * sr_out), dtype=np.float32)
        raw_wav = _fade(_trim_silence(raw_wav, sr_out, thresh_ratio=0.02, pad_ms=20.0), sr_out, 8.0, 14.0)
        base_wav_path.write_bytes(_wav_bytes_pcm16(raw_wav, sr_out))

    shaped = apply_vocal_tract_shaping(raw_wav, sr_out, params, base_persona_id)
    wav_b64 = base64.b64encode(_wav_bytes_pcm16(shaped, sr_out)).decode("ascii")

    res = {
        "ok": True,
        "wavBase64": wav_b64,
        "sampleRate": sr_out,
        "durationSec": round(shaped.size / float(sr_out), 2),
        "syllableText": syllable_text,
        "engine": "voxcpm2",
        "basePersonaId": base_persona_id,
        "baseCached": base_cached,
        "cached": False,
    }
    if len(_SYLLABLE_SHAPED_CACHE) >= _SYLLABLE_SHAPED_CACHE_MAX:
        _SYLLABLE_SHAPED_CACHE.pop(next(iter(_SYLLABLE_SHAPED_CACHE)))
    _SYLLABLE_SHAPED_CACHE[cache_key] = dict(res)
    return res


def synthesize_neural(payload: dict) -> dict:
    t0 = time.time()
    plain_text = str(payload.get("text", "")).strip()
    ipa_text = str(payload.get("ipaText", "")).strip()
    prefer_ipa = bool(payload.get("preferIpa", False))

    if (prefer_ipa and ipa_text) or (not plain_text and ipa_text):
        text = _ipa_string_to_turkish_text(ipa_text)
    else:
        text = plain_text

    if not text:
        raise ValueError("Seslendirilecek metin veya IPA boş.")

    language = str(payload.get("language", "tr")).strip().lower()
    emotion_id = str(payload.get("emotion", "dogal")).strip().lower()
    params = payload.get("params") or {}
    base_persona_id = _resolve_base_persona_id(payload, params)
    seed = int(payload.get("seed", 42))
    flow_steps = int(_clamp(payload.get("flowSteps", DEFAULT_FLOW_STEPS), 4, 32))

    persona = PRESET_PERSONAS.get(base_persona_id, PRESET_PERSONAS["kadin"])
    emo = EMOTION_MAP.get(emotion_id, EMOTION_MAP["dogal"])
    norm_text = _normalize_text(text, language)
    sr_out = 48000

    base_cache_key = (norm_text, language, base_persona_id, emotion_id, flow_steps)
    base_cached = False

    if base_cache_key in _BASE_SPEECH_CACHE:
        joined = _BASE_SPEECH_CACHE[base_cache_key]
        base_cached = True
    else:
        ref_b64, ref_path = _get_ref_b64_for_persona(base_persona_id)
        chunks = _split_chunks(norm_text, max_chars=190)
        if not chunks:
            raise ValueError("İşlenecek cümle bulunamadı.")

        _ensure_voxcpm_server()

        parts: list[np.ndarray] = [np.zeros(int(0.06 * sr_out), dtype=np.float32)]
        for idx, chunk in enumerate(chunks, start=1):
            if ref_b64 or ref_path:
                prompt = f"({emo['style']}){chunk}"
            else:
                prompt = f"({persona['desc']}, {emo['style']}){chunk}"

            max_expected = max(5.0, len(chunk) * 0.24)
            best_wav: np.ndarray | None = None
            best_dur = float("inf")
            for attempt in range(3):
                wav_c, sr_got = _tts_request(prompt, ref_b64, ref_path, emo["cfg"], flow_steps, seed + idx + 101 * attempt)
                wav_c = _resample_48k(wav_c, sr_got)
                dur = wav_c.size / float(sr_out)
                if wav_c.size > 0 and dur < best_dur:
                    best_wav = wav_c
                    best_dur = dur
                if wav_c.size > 0 and dur <= max_expected:
                    break

            wav_c = best_wav if best_wav is not None else np.zeros(int(0.2 * sr_out), dtype=np.float32)
            wav_c = _fade(_trim_silence(wav_c, sr_out), sr_out, 10.0, 14.0)
            parts.append(wav_c)
            if idx < len(chunks):
                parts.append(np.zeros(int(0.28 * sr_out), dtype=np.float32))

        parts.append(np.zeros(int(0.14 * sr_out), dtype=np.float32))
        joined = np.concatenate(parts).astype(np.float32)

        if len(_BASE_SPEECH_CACHE) >= _BASE_SPEECH_CACHE_MAX:
            _BASE_SPEECH_CACHE.pop(next(iter(_BASE_SPEECH_CACHE)))
        _BASE_SPEECH_CACHE[base_cache_key] = joined

    shaped = apply_vocal_tract_shaping(joined, sr_out, params, base_persona_id)
    target_f0 = float(params.get("f0", persona["base_f0"]))
    avg_formants, timeline = measure_real_formants(shaped, sr_out, target_f0=target_f0)
    wav_b64 = base64.b64encode(_wav_bytes_pcm16(shaped, sr_out)).decode("ascii")

    return {
        "ok": True,
        "wavBase64": wav_b64,
        "sampleRate": sr_out,
        "durationSec": round(shaped.size / float(sr_out), 2),
        "avgFormants": avg_formants,
        "timeline": timeline,
        "engine": "voxcpm2_praat",
        "basePersonaId": base_persona_id,
        "baseCached": base_cached,
        "elapsedSec": round(time.time() - t0, 2),
    }


class StudioHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/engine_status":
            self._send_json({
                "neuralAvailable": _vox_files_present(),
                "serverRunning": _vox_healthy(timeout=0.8),
                "backend": VOX_BACKEND,
                "deviceMode": _VOX_DEVICE_MODE,
                "vitsAvailable": ort is not None,
                "voicesReady": _voices_ready(),
                "hasParselmouth": parselmouth is not None,
                "hasLibrosa": librosa is not None,
            })
            return

        if parsed.path == "/api/sessions":
            SAVED_DIR.mkdir(parents=True, exist_ok=True)
            items = []
            for jf in sorted(SAVED_DIR.glob("*.json"), reverse=True):
                try:
                    data = json.loads(jf.read_text(encoding="utf-8"))
                    items.append({
                        "file": jf.name,
                        "wavFile": jf.with_suffix(".wav").name if jf.with_suffix(".wav").is_file() else None,
                        "csvFile": jf.with_suffix(".csv").name if jf.with_suffix(".csv").is_file() else None,
                        "name": data.get("name", jf.stem),
                        "voiceProfileName": data.get("voiceProfileName", ""),
                        "engine": data.get("engine", ""),
                        "durationSec": data.get("durationSec", 0),
                        "avgFormants": data.get("avgFormants", {}),
                        "createdAt": data.get("createdAt", ""),
                    })
                except Exception:
                    continue
            self._send_json({"sessions": items, "savedDir": str(SAVED_DIR)})
            return
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/synthesize_ipa_vits":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 1024 * 1024:
                    self._send_json({"ok": False, "error": "Geçersiz istek boyutu"}, HTTPStatus.BAD_REQUEST)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                self._send_json(synthesize_ipa_vits(body))
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if parsed.path == "/api/synthesize_syllable":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 256 * 1024:
                    self._send_json({"ok": False, "error": "Geçersiz istek boyutu"}, HTTPStatus.BAD_REQUEST)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                self._send_json(synthesize_syllable(body))
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if parsed.path == "/api/synthesize_neural":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 2 * 1024 * 1024:
                    self._send_json({"ok": False, "error": "Geçersiz istek boyutu"}, HTTPStatus.BAD_REQUEST)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                self._send_json(synthesize_neural(body))
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if parsed.path != "/api/save":
            self._send_json({"error": "Bulunamadı"}, HTTPStatus.NOT_FOUND)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 150 * 1024 * 1024:
                self._send_json({"error": "Geçersiz veri boyutu"}, HTTPStatus.BAD_REQUEST)
                return
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            SAVED_DIR.mkdir(parents=True, exist_ok=True)

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            slug = _slugify(str(body.get("name", "kayit")))
            stem = f"{ts}_{slug}"

            wav_b64 = body.get("wavBase64")
            csv_text = body.get("csvText", "")
            meta = body.get("metadata", {})

            written = {}
            if wav_b64:
                wav_path = SAVED_DIR / f"{stem}.wav"
                wav_path.write_bytes(base64.b64decode(wav_b64))
                written["wav"] = str(wav_path)
            if csv_text:
                csv_path = SAVED_DIR / f"{stem}.csv"
                csv_path.write_text(csv_text, encoding="utf-8")
                written["csv"] = str(csv_path)
            json_path = SAVED_DIR / f"{stem}.json"
            json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            written["json"] = str(json_path)

            self._send_json({"ok": True, "stem": stem, "files": written, "savedDir": str(SAVED_DIR)})
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def log_message(self, format, *args):  # noqa: A002
        return


def main() -> None:
    SAVED_DIR.mkdir(parents=True, exist_ok=True)
    SYLLABLE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), StudioHandler)
    print(f"VoxFormant -> http://{HOST}:{PORT}")
    print(f"  Backend       : {VOX_BACKEND} ({'HAZIR' if _vox_files_present() else 'EKSİK'})")
    print(f"  Direct-IPA    : VITS ONNX ({'HAZIR' if ort is not None else 'YOK'})")
    print(f"  Praat TD-PSOLA: {'HAZIR' if parselmouth is not None else 'YOK'}")
    print(f"  Referans ses  : {_voices_ready()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatıldı.")
    finally:
        _stop_voxcpm_server()
        server.server_close()


if __name__ == "__main__":
    main()
