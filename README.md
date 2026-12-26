# VoxFormant

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Aliemreatan/VoxFormant/blob/main/colab_voxformant_studio.ipynb)
[![License: MIT](https://img.shields.io/badge/License-MIT-teal.svg)](LICENSE)

**Türkçe öncelikli, çok dilli interaktif IPA & anatomik formant ses stüdyosu.**
*Turkish-first multilingual interactive IPA & anatomical formant voice studio powered by VoxCPM2 (48 kHz), Direct-IPA Neural VITS (ONNX), and Praat TD-PSOLA.*

---

## Özellikler / Highlights

- **Üçlü Hibrit Ses Motoru**
  1. **`VoxCPM2 48 kHz + Praat TD-PSOLA`**: 6 gerçek Türkçe stüdyo referans ses (`kadin`, `erkek`, `genc_kiz`, `bas_erkek`, `cocuk`, `fisilti`), duygu etiketleri (`Doğal`, `Fısıltı`, `Heyecanlı`, `Vurgulu`, `Bağırma`, `Üzgün`) ve kalite seçimi (`8 / 12 / 16` adım).
  2. **`Doğrudan IPA Nöral (VITS + Praat)`**: Düzenlediğiniz **IPA sembollerini harfiyen** nöral `tr_TR-dfki-medium.onnx` modeliyle anlık seslendirir; tuş tıklamaları ~50–100 ms içinde gerçek insan sesi üretir.
  3. **`Klatt Lab (Tarayıcı İçi)`**: 0 ms gecikmeli, *Pink Trombone* tarzı canlı larenks/farenks/dil/dudak/velum sürükleme ve ünlüye bağlı ünsüz lokus koartikülasyonu (`iki` vs `aka`, `ihi` vs `aha`).
- **Gerçek Anatomik Kontrol & Ölçüm**
  - Sagittal ses yolu çizimi üzerinde dil, dudak, velum ve larenks sürükleme.
  - Ters eksenli `F2 × F1` ünlü dörtgeni ve canlı formant spektrumu.
  - **Praat `To Pitch` + `To Formant (burg)`** ile üretilen her sesten gerçek `F0–F5` ölçümü.
- **Bağlı Ünlü & Hece Banka Mimarisi**
  - Ünsüzler tek başına değil, seçili bağlı ünlüyle (`a, e, ı, i, o, ö, u, ü`) `V·C·V`, `C·V` veya `V·C` çerçevesinde eklemlenerek çalınır.
  - `scripts/build_syllable_bank.py` ile tüm Türkçe ünsüzler için disk önbellekli hece bankası önceden üretilebilir.
- **Çok Dilli G2P**: Türkçe (öncelikli), İngilizce, Almanca, İspanyolca, Fransızca, İtalyanca, Japonca (Romaji), Arapça.
- **Hafıza & Veri İhracı**: IndexedDB kayıt hafızası, `WAV` / `JSON` / `CSV` indirme ve `saved_sessions/` disk kaydı.

---

## Mimari

```mermaid
flowchart LR
    UI["Web Studio (HTML/CSS/ESM Canvas)"] --> API["server.py (HTTP API :8765)"]
    UI --> Klatt["Klatt + AudioWorklet (0 ms)"]
    API --> V1["VoxCPM2 48 kHz (llama-server / Colab Python)"]
    API --> V2["Direct-IPA VITS (ONNX)"]
    API --> Voices["voices/*.wav (6 Türkçe Referans)"]
    V1 --> Praat["Praat TD-PSOLA + Burg F0-F5"]
    V2 --> Praat
    Praat --> Cache["RAM & Disk Hece Önbelleği"]
    Praat --> Out["48 kHz WAV + JSON/CSV"]
```

---

## Motor Karşılaştırması

| Motor | Gecikme | Girdi | Doğallık | Kullanım |
|---|---|---|---|---|
| **VoxCPM2 48 kHz + Praat** | ~4–12 sn (GPU) / `~0.18 sn` önbellekten | Düz yazı (TR/EN/...) + Duygu | Stüdyo | Uzun anlatım, duygulu konuşma |
| **Doğrudan IPA Nöral (VITS + Praat)** | ~50–250 ms (CPU) | Harfiyen IPA | Çok Yüksek | IPA tuşları, doğrudan fonem sentezi |
| **Klatt Lab** | 0 ms (tarayıcı) | IPA + canlı sürükleme | Sentetik (Eğitim) | Canlı ses yolu & koartikülasyon |

---

## Hızlı Başlangıç (Yerel)

```bash
git clone https://github.com/Aliemreatan/VoxFormant.git
cd VoxFormant
pip install -r requirements.txt

# 1) 6 gerçek Türkçe referans sesi hazırla (CC BY 4.0)
python scripts/prepare_reference_voices.py

# 2) Sunucuyu başlat (VITS ONNX ilk kullanımda otomatik iner)
python ipa_studio/server.py
```

Ardından tarayıcıda **`http://127.0.0.1:8765`** adresini açın.

> **Not:** Yerel `VoxCPM2` motoru için `llama-server` ve `VoxCPM2-Q8_0.gguf` dosyalarını ortam değişkenleriyle (`VOX_LLAMA_SERVER`, `VOX_MODEL_GGUF`, `VOX_MMPROJ_GGUF`) gösterebilirsiniz. **Google Colab** üzerinde ise hiçbir yerel kurulum gerekmeden `VOXFORMANT_BACKEND=voxcpm_python` otomatik çalışır.

### İsteğe Bağlı: Hece Bankasını Önceden Üretme

```bash
python scripts/build_syllable_bank.py --engine ipa_vits --vowels a,e,i --frame vcv
```

---

## Google Colab ile Çalıştırma

Yukarıdaki **Open in Colab** rozetine tıklayın veya [`colab_voxformant_studio.ipynb`](colab_voxformant_studio.ipynb) dosyasını açın:
- T4/L4 GPU üzerinde `VoxCPM2` + `Direct-IPA VITS` + `Praat TD-PSOLA` web arayüzünü Cloudflare tüneliyle açar.
- İsteğe bağlı **Seed-VC zero-shot nöral ses dönüştürme** örneği içerir.

---

## REST API

| Uç | Yöntem | Açıklama |
|---|---|---|
| `/api/engine_status` | `GET` | Motor, VRAM, Praat, VITS ve hazır referans ses durumunu döndürür |
| `/api/synthesize_neural` | `POST` | VoxCPM2 48 kHz + Praat TD-PSOLA + Burg `F0–F5` ölçümü |
| `/api/synthesize_ipa_vits` | `POST` | Harfiyen IPA dizgisini VITS ONNX + Praat TD-PSOLA ile sentezler |
| `/api/synthesize_syllable` | `POST` | `engine: "ipa_vits" \| "voxcpm2"` ile bağlı ünlü-ünsüz hecesi üretir |
| `/api/save` | `POST` | `saved_sessions/` altına `WAV`, `JSON`, `CSV` kaydeder |

---

## Lisans ve Atıflar

- Kaynak kod: **MIT License** ([LICENSE](LICENSE))
- Türkçe referans sesler (`scripts/prepare_reference_voices.py`): **`Anilosan15/Synthetic_Turkish_TTS_Data`** — **CC BY 4.0**
- Doğrudan IPA VITS ONNX modeli: **`rhasspy/piper-voices`** (`tr_TR-dfki-medium`)
- Nöral 48 kHz TTS: **`openbmb/VoxCPM2`**
- Formant & TD-PSOLA: **Praat / `praat-parselmouth`**
