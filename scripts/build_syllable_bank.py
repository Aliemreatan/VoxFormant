# -*- coding: utf-8 -*-
"""
build_syllable_bank.py — VoxFormant için Türkçe ünsüz-ünlü (VCV/CV/VC) hece bankası üretici.

Kullanım:
  py -3.14 scripts/build_syllable_bank.py --engine ipa_vits --vowels a,e,i --frame vcv
  py -3.14 scripts/build_syllable_bank.py --engine voxcpm2 --persona kadin --vowels a,e,i --frame vcv
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ipa_studio"))

import server  # noqa: E402

TR_CONSONANTS = [
    "p", "b", "t", "d", "k", "ɡ", "c", "ɟ",
    "tʃ", "dʒ", "f", "v", "s", "z", "ʃ", "ʒ", "h",
    "m", "n", "ŋ", "l", "ɫ", "ɾ", "j", "ɰ",
]


def main() -> int:
    ap = argparse.ArgumentParser(description="Türkçe VCV/CV/VC hece bankası ön-üretici")
    ap.add_argument("--engine", default="ipa_vits", choices=["ipa_vits", "voxcpm2"])
    ap.add_argument("--persona", default="kadin", choices=list(server.PRESET_PERSONAS.keys()))
    ap.add_argument("--vowels", default="a,e,i")
    ap.add_argument("--frame", default="vcv", choices=["vcv", "cv", "vc"])
    args = ap.parse_args()

    vowels = [v.strip() for v in args.vowels.split(",") if v.strip()]
    total = len(TR_CONSONANTS) * len(vowels)
    done = 0
    t_start = time.time()

    print(f"Hece bankası üretimi başladı: engine={args.engine} persona={args.persona} frame={args.frame} toplam={total}")
    for v in vowels:
        for c in TR_CONSONANTS:
            done += 1
            t0 = time.time()
            res = server.synthesize_syllable({
                "symbol": c,
                "carrierVowel": v,
                "frameMode": args.frame,
                "engine": args.engine,
                "basePersonaId": args.persona,
                "emotion": "dogal",
                "params": {},
            })
            print(
                f"  [{done:>2}/{total}] {res['syllableText']:<6} "
                f"dur={res['durationSec']:.2f}s cached={res.get('baseCached', False)} ({time.time()-t0:.2f}s)"
            )
    print(f"Tamamlandı ({time.time() - t_start:.1f} sn).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
