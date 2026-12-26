# -*- coding: utf-8 -*-
"""
train_xtts_bilingual.py — TR/EN iki dilli kadın sesi XTTS-v2 fine-tune (Colab L4).

prepare_dataset.py'nin ürettiği dataset/ klasörünü (metadata_train.csv +
metadata_eval.csv + wavs/) alır ve Coqui XTTS-v2 GPT modelini tek konuşmacı
"kadin_sesi" üzerinde iki dilli (Türkçe + İngilizce) olarak fine-tune eder:

  * TR ve EN örnekleri her batch'te dönüşümlü (tr, en, tr, en ...) gelecek
    şekilde BilingualXTTSDataset + kendi DataLoader'ımızla beslenir
    (XTTSDataset'in rastgele dil seçimine güvenmek yerine kesin denge),
  * L4 (22.5 GB VRAM) için güvenli ayarlar: fp16 (autocast + GradScaler),
    gradient checkpointing, varsayılan batch_size=6, grad_accum=4,
    eval_batch_size=2,
  * en iyi model her iyileşmede Drive'a yedeklenir; eğitim sonunda
    /content/drive/MyDrive/tts_kadin_modeli içinde model.pth, config.json,
    vocab.json ve speaker.wav (referans ses) hazır olur.

Colab kullanımı:
    !nvidia-smi
    !pip install -q coqui-tts coqui-tts-trainer
    !python scripts/train_xtts_bilingual.py --epochs 10

Yerel Windows makinede sadece --help / sözdizimi kontrolü anlamlıdır; gerçek
eğitim CUDA'lı GPU (tercihen Colab L4) gerektirir.
"""

import argparse
import copy
import math
import os
import random
import shutil
import sys
from collections import Counter
from pathlib import Path

PROJECT_NAME = "XTTS_trainer"
RUN_NAME = "GPT_XTTS_KADIN_BILINGUAL"
SPEAKER_ID = "kadin_sesi"
DRIVE_FOLDER_NAME = "tts_kadin_modeli"

# XTTS-v2 temel (pretrained) dosyaları — Hugging Face: coqui/XTTS-v2
BASE_FILES = {
    "dvae.pth": "https://huggingface.co/coqui/XTTS-v2/resolve/main/dvae.pth",
    "mel_stats.pth": "https://huggingface.co/coqui/XTTS-v2/resolve/main/mel_stats.pth",
    "model.pth": "https://huggingface.co/coqui/XTTS-v2/resolve/main/model.pth",
    "config.json": "https://huggingface.co/coqui/XTTS-v2/resolve/main/config.json",
    "vocab.json": "https://huggingface.co/coqui/XTTS-v2/resolve/main/vocab.json",
}


# ---------------------------------------------------------------------------
# Yol yardımcıları
# ---------------------------------------------------------------------------

def _resolve_paths(args) -> dict:
    """CLI argümanlarından (ya da varsayılanlardan) tüm çalışma yollarını üretir."""
    root = (args.root or Path(__file__).resolve().parent.parent).resolve()
    dataset_dir = (args.dataset_dir or root / "dataset").resolve()
    pretrained_dir = (args.pretrained_dir or root / "output" / "pretrained_xtts_v2").resolve()
    output_dir = (args.output_dir or root / "output" / "training").resolve()
    if args.drive_dir is not None:
        drive_dir = Path(args.drive_dir).resolve()
    else:
        colab_drive = Path("/content/drive/MyDrive")
        if colab_drive.is_dir():
            drive_dir = colab_drive / DRIVE_FOLDER_NAME
        else:
            # Colab dışı (ör. yerel deneme): proje içindeki output/ klasörü
            drive_dir = root / "output" / DRIVE_FOLDER_NAME
    return {
        "root": root,
        "dataset_dir": dataset_dir,
        "pretrained_dir": pretrained_dir,
        "output_dir": output_dir,
        "drive_dir": drive_dir,
    }


def _copy_atomic(src: Path, dst: Path) -> None:
    """Dosyayı hedefe önce '<ad>.part' olarak kopyalayıp sonra yerine taşır.
    Böylece Drive'a yazarken yarım kalan bozuk bir model dosyası bırakmaz."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    shutil.copy2(str(src), str(tmp))
    os.replace(str(tmp), str(dst))


def _file_size_mb(path: Path) -> float:
    return Path(path).stat().st_size / (1024 * 1024)


# ---------------------------------------------------------------------------
# Veri seti kontrolleri
# ---------------------------------------------------------------------------

def check_metadata_file(path: Path) -> None:
    """Metadata CSV'si var mı ve coqui formatter'ın beklediği başlıkla mı başlıyor?"""
    if not path.is_file():
        raise FileNotFoundError(
            f"[hata] Metadata bulunamadı: {path}\n"
            "        Önce veri setini üretin: py -3 scripts/prepare_dataset.py"
        )
    with open(path, encoding="utf-8-sig") as fh:
        first = fh.readline().strip()
    if not first.startswith("audio_file|"):
        raise ValueError(
            f"[hata] {path.name} coqui başlık satırıyla başlamalı: 'audio_file|text|speaker_name'.\n"
            "        prepare_dataset.py'nin güncel sürümüyle veri setini yeniden üretin."
        )


def count_metadata_rows(path: Path) -> int:
    """Başlık hariç veri satırı sayısı."""
    with open(path, encoding="utf-8") as fh:
        return max(0, sum(1 for _ in fh) - 1)


def assign_languages(samples: list) -> tuple[Counter, int]:
    """Her örneğin dilini dosya adı ön ekinden söyler: tr_0001.wav -> 'tr',
    en_0001.wav -> 'en'. Tanınmayan adlar dataset config'indeki dili korur."""
    counts = Counter()
    unknown = 0
    for sample in samples:
        name = Path(str(sample["audio_file"])).name.lower()
        if name.startswith("tr_"):
            lang = "tr"
        elif name.startswith("en_"):
            lang = "en"
        else:
            unknown += 1
            lang = sample.get("language") or "tr"
        sample["language"] = lang
        counts[lang] += 1
    return counts, unknown


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="TR/EN iki dilli kadın sesi için XTTS-v2 GPT fine-tune (Colab L4)"
    )
    parser.add_argument("--root", type=Path, default=None,
                        help="Proje kökü (default: scripts/..'nin atası)")
    parser.add_argument("--dataset-dir", type=Path, default=None,
                        help="prepare_dataset çıktısı (default: <root>/dataset)")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Yerel eğitim çıktıları (default: <root>/output/training)")
    parser.add_argument("--pretrained-dir", type=Path, default=None,
                        help="XTTS-v2 temel dosyaları önbelleği (default: <root>/output/pretrained_xtts_v2)")
    parser.add_argument("--drive-dir", type=Path, default=None,
                        help="Yedek klasörü (default: Colab'da /content/drive/MyDrive/tts_kadin_modeli)")
    parser.add_argument("--epochs", type=int, default=10,
                        help="Epoch sayısı (default: 10)")
    parser.add_argument("--batch-size", type=int, default=6,
                        help="Eğitim batch boyutu (L4 için güvenli varsayılan: 6)")
    parser.add_argument("--eval-batch-size", type=int, default=2,
                        help="Değerlendirme batch boyutu (default: 2)")
    parser.add_argument("--grad-accum", type=int, default=4,
                        help="Gradyan biriktirme adımı; etkin batch = batch_size × grad_accum (default: 4)")
    parser.add_argument("--lr", type=float, default=5e-6,
                        help="Öğrenme oranı (default: 5e-6)")
    parser.add_argument("--save-step", type=int, default=0,
                        help="Kaç adımda bir checkpoint (0 = otomatik: adım/epoch)")
    parser.add_argument("--num-workers", type=int, default=2,
                        help="Veri yükleyici işçi sayısı (default: 2)")
    parser.add_argument("--max-audio-length", type=int, default=255995,
                        help="Maks. ses örneği sayısı (~11.6 sn @ 22050 Hz) (default: 255995)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Rastgelelik tohumu (default: 42)")
    parser.add_argument("--no-fp16", dest="fp16", action="store_false",
                        help="fp16 (autocast + GradScaler) kapalı, fp32 eğit")
    parser.add_argument("--no-grad-checkpointing", dest="grad_checkpointing", action="store_false",
                        help="GPT gradient checkpointing kapalı, daha fazla VRAM kullanır")
    parser.add_argument("--backup-latest", action="store_true",
                        help="Her checkpoint'te en son checkpoint'i de Drive'a kopyala")
    parser.set_defaults(fp16=True, grad_checkpointing=True)
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Ana eğitim akışı
# ---------------------------------------------------------------------------

def run_training(args) -> int:
    # --- Ağır bağımlılıklar (Colab ortamı) — --help'in her yerde çalışması için
    #     içeride içe aktarılır.
    try:
        import torch
        from torch.utils.data import DataLoader
        from trainer import Trainer, TrainerArgs
        from TTS.config.shared_configs import BaseDatasetConfig
        from TTS.tts.configs.xtts_config import XttsAudioConfig
        from TTS.tts.datasets import load_tts_samples
        from TTS.tts.layers.xtts.trainer.dataset import XTTSDataset
        from TTS.tts.layers.xtts.trainer.gpt_trainer import GPTArgs, GPTTrainer, GPTTrainerConfig
        from TTS.utils.manage import ModelManager
    except ImportError as exc:
        print(f"[hata] Eğitim bağımlılıkları eksik: {exc}\n"
              "       Colab'da: !pip install -q coqui-tts coqui-tts-trainer")
        return 1

    paths = _resolve_paths(args)
    dataset_dir = paths["dataset_dir"]
    drive_dir = paths["drive_dir"]
    print("=" * 70)
    print(" XTTS-v2 iki dilli (TR/EN) kadın sesi fine-tune")
    print("=" * 70)
    print(f"[yol] proje kökü     : {paths['root']}")
    print(f"[yol] dataset        : {dataset_dir}")
    print(f"[yol] yerel çıktı    : {paths['output_dir']}")
    print(f"[yol] drive yedeği   : {drive_dir}")

    # --- Ortam bilgisi ---
    use_cuda = torch.cuda.is_available()
    if use_cuda:
        props = torch.cuda.get_device_properties(0)
        print(f"[ortam] GPU: {props.name} | {props.total_memory / (1024 ** 3):.1f} GB VRAM | torch {torch.__version__}")
    else:
        print(f"[uyarı] CUDA yok (torch {torch.__version__}); eğitim CPU'da çok yavaş olur. "
              "Colab L4 GPU önerilir.")

    # --- Metadata kontrolü ---
    train_csv = dataset_dir / "metadata_train.csv"
    eval_csv = dataset_dir / "metadata_eval.csv"
    check_metadata_file(train_csv)
    check_metadata_file(eval_csv)
    print(f"[veri] train CSV: {count_metadata_rows(train_csv)} satır | "
          f"eval CSV: {count_metadata_rows(eval_csv)} satır")

    # --- XTTS-v2 temel dosyaları (indir / önbellekten kullan) ---
    pretrained_dir = paths["pretrained_dir"]
    pretrained_dir.mkdir(parents=True, exist_ok=True)
    missing_urls = [url for name, url in BASE_FILES.items() if not (pretrained_dir / name).is_file()]
    if missing_urls:
        print(f"[indir] XTTS-v2 temel dosyaları indiriliyor ({len(missing_urls)} dosya) -> {pretrained_dir}")
        ModelManager._download_model_files(missing_urls, str(pretrained_dir), progress_bar=True)
    base = {name: pretrained_dir / name for name in BASE_FILES}
    missing_files = [name for name, p in base.items() if not p.is_file()]
    if missing_files:
        print(f"[hata] Temel dosyalar indirilemedi: {missing_files}")
        return 1

    # --- Dataset config (tek CSV; dil her örnekte dosya adından atanır) ---
    ds_config = BaseDatasetConfig(
        formatter="coqui",
        dataset_name=SPEAKER_ID,
        path=str(dataset_dir),
        meta_file_train=str(train_csv),
        meta_file_val=str(eval_csv),
        language="tr",  # varsayılan; gerçek dil load_tts_samples sonrası atanır
    )

    # --- fp16 yalnız CUDA'da (CPU'da Trainer zaten bfloat16'ya düşer, scaler yok) ---
    use_fp16 = bool(args.fp16) and use_cuda
    use_grad_ckpt = bool(args.grad_checkpointing)

    model_args = GPTArgs(
        max_conditioning_length=132300,  # 6 sn koşullama
        min_conditioning_length=66150,   # 3 sn
        debug_loading_failures=False,
        max_wav_length=args.max_audio_length,
        max_text_length=200,
        mel_norm_file=str(base["mel_stats.pth"]),
        dvae_checkpoint=str(base["dvae.pth"]),
        xtts_checkpoint=str(base["model.pth"]),
        tokenizer_file=str(base["vocab.json"]),
        gpt_num_audio_tokens=1026,
        gpt_start_audio_token=1024,
        gpt_stop_audio_token=1025,
        gpt_use_masking_gt_prompt_approach=True,
        gpt_use_perceiver_resampler=True,
    )
    audio_config = XttsAudioConfig(sample_rate=22050, dvae_sample_rate=22050, output_sample_rate=24000)

    config = GPTTrainerConfig(
        epochs=args.epochs,
        output_path=str(paths["output_dir"]),
        model_args=model_args,
        run_name=RUN_NAME,
        project_name=PROJECT_NAME,
        run_description="XTTS-v2 TR/EN iki dilli kadin sesi fine-tune (dengeli batch)",
        datasets=[ds_config],
        dashboard_logger="tensorboard",
        logger_uri=None,
        audio=audio_config,
        batch_size=args.batch_size,
        batch_group_size=48,
        eval_batch_size=args.eval_batch_size,
        num_loader_workers=args.num_workers,
        num_eval_loader_workers=0,
        eval_split_max_size=256,
        print_step=10,
        plot_step=50,
        save_step=1000,      # aşağıda adım/epoch'a göre güncellenir
        log_model_step=1000,
        save_n_checkpoints=1,
        save_checkpoints=True,
        print_eval=False,
        run_eval=True,
        optimizer="AdamW",
        optimizer_wd_only_on_weights=True,
        optimizer_params={"betas": [0.9, 0.96], "eps": 1e-8, "weight_decay": 1e-2},
        lr=args.lr,
        lr_scheduler="MultiStepLR",
        lr_scheduler_params={"milestones": [50000 * 18, 150000 * 18, 300000 * 18], "gamma": 0.5, "last_epoch": -1},
        test_sentences=[],
        mixed_precision=use_fp16,
        precision="fp16",
        training_seed=args.seed,
    )

    # --- Örnekleri yükle (coqui formatter: audio_file|text|speaker_name) ---
    print("[veri] Örnekler yükleniyor (load_tts_samples)...")
    train_samples, eval_samples = load_tts_samples(
        config,
        eval_split=True,
        eval_split_max_size=config.eval_split_max_size,
        eval_split_size=config.eval_split_size,
    )
    train_counts, train_unknown = assign_languages(train_samples)
    eval_counts, eval_unknown = assign_languages(eval_samples)
    print(f"[veri] train: {len(train_samples)} örnek -> {dict(train_counts)}"
          + (f" ({train_unknown} dosya adından tanınamadı)" if train_unknown else ""))
    print(f"[veri] eval : {len(eval_samples)} örnek -> {dict(eval_counts)}"
          + (f" ({eval_unknown} dosya adından tanınamadı)" if eval_unknown else ""))
    if not train_samples or not eval_samples:
        print("[hata] train veya eval örnek listesi boş (ses dosyaları eksik olabilir).")
        return 1
    if len(train_counts) < 2:
        print(f"[veri] Tek dil modu ({next(iter(train_counts))}): tüm batch'ler bu dilden beslenecek.")

    # --- Adım/checkpoint planı ---
    steps_per_epoch = math.ceil(len(train_samples) / max(1, args.batch_size))
    save_step = args.save_step if (args.save_step and args.save_step > 0) else max(10, steps_per_epoch)
    config.save_step = save_step
    config.log_model_step = save_step

    # --- Referans ses: en uzun metinli eğitim örneği (şablonla aynı mantık) ---
    speaker_ref = Path(str(max(train_samples, key=lambda s: len(str(s["text"]).split()))["audio_file"]))

    # --- Özel veri seti: TR/EN dönüşümlü (tr, en, tr, en ...) ---
    class BilingualXTTSDataset(XTTSDataset):
        """XTTSDataset üzerine kesin TR/EN dönüşümlü örnekleme.

        Üst sınıf (is_eval=False) her __getitem__ çağrısında rastgele dil seçer
        (random.choice). Bu sınıf bunun yerine dili indeksten belirler:
        index 0 -> tr, 1 -> en, 2 -> tr, ... Böylece her batch'te ve her
        epoch'ta TR/EN oranı tam dengelidir (batch_size çiftken her batch
        yarı yarıya). Örnek seçimi her dilin kendi havuzundan rastgele
        başlangıçla (+varsa başarısızları atlayarak) yapılır.
        """

        def __init__(self, cfg, samples, tokenizer, sample_rate, is_eval=False):
            super().__init__(cfg, samples, tokenizer, sample_rate, is_eval=is_eval)
            self._langs = []
            if not is_eval:
                # "tr" önce olacak şekilde sırala; başka dil varsa sona eklenir
                self._langs = sorted(self.samples.keys(), key=lambda k: (k != "tr", k))
                print("[veri] dönüşümlü dil sırası: "
                      + ", ".join(f"{k}={len(self.samples[k])}" for k in self._langs))

        def __getitem__(self, index):
            if self.is_eval:
                return super().__getitem__(index)
            n_lang = len(self._langs)
            lang = self._langs[index % n_lang]
            pool = self.samples[lang]
            start = random.randrange(len(pool))
            for offset in range(len(pool)):
                idx = (start + offset) % len(pool)
                sample_id = f"{lang}_{idx}"
                if sample_id in self.failed_samples:
                    continue
                try:
                    tseq, audiopath, wav, cond, cond_len, cond_idxs = self.load_item(pool[idx])
                except Exception:
                    self.failed_samples.add(sample_id)
                    continue
                if (
                    wav is None
                    or (self.max_wav_len is not None and wav.shape[-1] > self.max_wav_len)
                    or (self.max_text_len is not None and tseq.shape[0] > self.max_text_len)
                ):
                    self.failed_samples.add(sample_id)
                    continue
                return {
                    "text": tseq,
                    "text_lengths": torch.tensor(tseq.shape[0], dtype=torch.long),
                    "wav": wav,
                    "wav_lengths": torch.tensor(wav.shape[-1], dtype=torch.long),
                    "filenames": audiopath,
                    "conditioning": cond.unsqueeze(1),
                    "cond_lens": (
                        torch.tensor([cond_len])
                        if cond_len is torch.nan
                        else torch.tensor(cond_len, dtype=torch.long)
                    ),
                    "cond_idxs": (
                        torch.tensor([cond_idxs])
                        if cond_idxs is torch.nan
                        else torch.tensor(cond_idxs)
                    ),
                }
            raise RuntimeError(
                f"[hata] '{lang}' dilinde kullanılabilir örnek kalmadı ({len(pool)} örnek, tümü başarısız)."
            )

    # --- Drive yedekli Trainer ---
    class DriveBackupTrainer(Trainer):
        """Trainer + Drive yedeği.

        * save_best_model(): en iyi model her iyileştiğinde
          <drive>/checkpoints/best_model.pth güncellenir; eğitim yarıda kalsa bile
          Drive'da çalışan bir model kalır.
        * save_checkpoint(): backup_latest açıksa en son checkpoint
          <drive>/checkpoints/latest/ altına (checkpoint_<adim>.pth + config.json)
          kopyalanır.
        """

        def __init__(self, *t_args, drive_dir=None, backup_latest=False, **t_kwargs):
            self._drive_dir = Path(drive_dir) if drive_dir else None
            self._backup_latest = bool(backup_latest)
            super().__init__(*t_args, **t_kwargs)

        def _ensure_drive(self):
            if self._drive_dir is None:
                return None
            self._drive_dir.mkdir(parents=True, exist_ok=True)
            return self._drive_dir

        def save_best_model(self) -> None:
            prev = copy.deepcopy(self.best_loss)
            super().save_best_model()
            drive = self._ensure_drive()
            if drive is None or self.best_loss == prev:
                return
            src = Path(self.output_path) / "best_model.pth"
            if not src.is_file():
                return
            dst = drive / "checkpoints" / "best_model.pth"
            print(f"[drive] en iyi model güncellendi (epoch {self.epochs_done}, adım {self.total_steps_done}) "
                  f"-> {dst}")
            _copy_atomic(src, dst)

        def save_checkpoint(self, *, log_artifact: bool = True) -> None:
            super().save_checkpoint(log_artifact=log_artifact)
            drive = self._ensure_drive()
            if drive is None or not self._backup_latest:
                return
            ckpt = Path(self.output_path) / f"checkpoint_{self.total_steps_done}.pth"
            if not ckpt.is_file():
                return
            latest_dir = drive / "checkpoints" / "latest"
            latest_dir.mkdir(parents=True, exist_ok=True)
            for old in latest_dir.glob("checkpoint_*.pth"):
                old.unlink()
            _copy_atomic(ckpt, latest_dir / ckpt.name)
            cfg = Path(self.output_path) / "config.json"
            if cfg.is_file():
                _copy_atomic(cfg, latest_dir / "config.json")
            print(f"[drive] son checkpoint yedeklendi -> {latest_dir / ckpt.name}")

    # --- Model ---
    print("[model] GPTTrainer başlatılıyor (XTTS-v2 temel ağırlıkları yükleniyor)...")
    model = GPTTrainer(config)
    if use_grad_ckpt:
        hf_gpt = getattr(getattr(model.xtts, "gpt", None), "gpt", None)
        if hf_gpt is not None and hasattr(hf_gpt, "gradient_checkpointing_enable"):
            if hasattr(hf_gpt, "config"):
                hf_gpt.config.use_cache = False
            try:
                hf_gpt.gradient_checkpointing_enable(
                    gradient_checkpointing_kwargs={"use_reentrant": False}
                )
            except TypeError:
                hf_gpt.gradient_checkpointing_enable()
            print("[model] GPT2 gradient checkpointing etkinleştirildi (use_cache=False)")

    # --- Eğitim DataLoader'ı (kendi dengeli veri setimizle) ---
    train_dataset = BilingualXTTSDataset(
        config, train_samples, model.xtts.tokenizer, config.audio.sample_rate, is_eval=False
    )
    train_loader = DataLoader(
        train_dataset,
        batch_size=config.batch_size,
        shuffle=False,           # sıra BilingualXTTSDataset içinde dönüşümlü
        drop_last=False,
        collate_fn=train_dataset.collate_fn,
        num_workers=config.num_loader_workers,
        persistent_workers=config.num_loader_workers > 0,
        pin_memory=False,
    )

    print(f"[plan] {args.epochs} epoch × {steps_per_epoch} adım | batch={args.batch_size} × "
          f"grad_accum={args.grad_accum} (etkin {args.batch_size * args.grad_accum}) | "
          f"eval_batch={args.eval_batch_size} | fp16={'açık' if use_fp16 else 'kapalı'} | "
          f"grad_checkpointing={'açık' if use_grad_ckpt else 'kapalı'} | save_step={save_step}")
    print(f"[plan] referans ses: {speaker_ref.name}")

    trainer = DriveBackupTrainer(
        TrainerArgs(
            restore_path=None,   # XTTS checkpoint model_args.xtts_checkpoint ile yüklenir
            skip_train_epoch=False,
            start_with_eval=False,
            grad_accum_steps=args.grad_accum,
        ),
        config,
        output_path=str(paths["output_dir"]),
        model=model,
        eval_samples=eval_samples,
        train_loader=train_loader,
        parse_command_line_args=False,   # notebook argv'si config'i kirletmesin
        drive_dir=str(drive_dir),
        backup_latest=bool(args.backup_latest),
    )

    trainer.fit()

    # --- Eğitim bitti: nihai çıktıları Drive'a koy ---
    trainer_out = Path(trainer.output_path)
    best_path = trainer_out / "best_model.pth"
    if not best_path.is_file():
        ckpts = sorted(trainer_out.glob("checkpoint_*.pth"), key=lambda p: p.stat().st_mtime)
        if not ckpts:
            print(f"[hata] Ne best_model.pth ne checkpoint bulundu: {trainer_out}")
            return 1
        best_path = ckpts[-1]

    drive_dir.mkdir(parents=True, exist_ok=True)
    exported = []

    # 1) model.pth = en iyi checkpoint (Trainer state dict'i; Xtts.load_checkpoint
    #    checkpoint_dir içindeki model.pth'ı doğrudan okur, dönüşümü kendisi yapar)
    _copy_atomic(best_path, drive_dir / "model.pth")
    exported.append(drive_dir / "model.pth")

    # 2) config.json (inference için temiz baz XTTS config; GPTTrainerConfig
    #    dosyası Colab/eğitim yolları içerdiğinden train_config.json olarak saklanır)
    _copy_atomic(base["config.json"], drive_dir / "config.json")
    exported.append(drive_dir / "config.json")
    cfg_src = trainer_out / "config.json"
    if cfg_src.is_file():
        _copy_atomic(cfg_src, drive_dir / "train_config.json")
        exported.append(drive_dir / "train_config.json")

    # 3) vocab.json
    _copy_atomic(base["vocab.json"], drive_dir / "vocab.json")
    exported.append(drive_dir / "vocab.json")

    # 4) speaker.wav (referans ses)
    if speaker_ref.is_file():
        _copy_atomic(speaker_ref, drive_dir / "speaker.wav")
        exported.append(drive_dir / "speaker.wav")

    # Eğitim sırasındaki ara yedek artık model.pth ile aynı: Drive'da çift büyük dosya bırakma
    dup = drive_dir / "checkpoints" / "best_model.pth"
    if dup.is_file():
        dup.unlink()

    print("\n" + "=" * 70)
    print(" EĞİTİM TAMAMLANDI")
    print("=" * 70)
    print(f"Yerel çıktı klasörü : {trainer_out}")
    print(f"Drive model klasörü : {drive_dir}")
    for p in exported:
        print(f"  - {p.name:<14} {_file_size_mb(p):8.1f} MB  ({p})")
    print("Drive içeriği: model.pth (fine-tune XTTS-v2), config.json (XttsConfig), "
          "train_config.json (eğitim ayarları), vocab.json, speaker.wav")
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    return run_training(args)


if __name__ == "__main__":
    sys.exit(main())
