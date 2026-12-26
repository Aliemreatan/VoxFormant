# -*- coding: utf-8 -*-
"""
text_normalizer.py — TR/EN metin okuma dönüştürücüleri (TTS hazırlık).

XTTS-v2'ye düz metin verince model "3.5" gibi sayıları, "Dr." gibi kısaltmaları
ham halleriyle okuyabiliyor. Bu modül dört iş yapar:

  normalize_tr(text)          → sayı/tarih/saat/yüzde/kısaltma → Türkçe okunuş
  normalize_en(text)          → aynı işler İngilizce okunuşla
  adapt_inline_english(text)  → Türkçe cümle içindeki yalnız teknik İngilizce
                                kelimeleri (cache, deploy, backend...) fonetik
                                Türkçe yazıma çevirir, eki korur
  split_bilingual_blocks(text) → ("tr", cümle) / ("en", cümle) bloklarına ayırır

Türkçe sayı okuma kuralları:
  - 3 basamaktan kısaysa "otuz iki" gibi birleşik; büyükse grup grup.
  - Onlar basamağı: bir,on,iki...dokuz; 20-90 katları: yirmi,...,doksan.
  - 100-999: "yüz" + kalan ("yüz yirmi üç"). 100 tek başına "yüz".
  - Bin: "bin", milyon: "milyon", milyar: "milyar"; 1 milyon → "bir milyon".
  - Ondalık: "3.5" → "üç buçuk" (10'un katı olan yuvarlak sayılarda buçuk).
  - Yüzde: "%40" → "yüzde kırk".
  - Saat: "14:30" → "on dört buçuk" (30 dk) / "on dört otuz".
  - Tarih: "24.12.2026" → "yirmi dört Aralık iki bin yirmi altı".

Kullanım:
    from text_normalizer import normalize_tr, normalize_en, adapt_inline_english, split_bilingual_blocks
"""

import re

# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

_TR_ONES = [
    "", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz",
    "on", "on bir", "on iki", "on üç", "on dört", "on beş", "on altı",
    "on yedi", "on sekiz", "on dokuz",
]

_TR_TENS = {
    2: "yirmi", 3: "otuz", 4: "kırk", 5: "elli",
    6: "altmış", 7: "yetmiş", 8: "seksen", 9: "doksan",
}

_EN_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen",
]

_EN_TENS = {
    2: "twenty", 3: "thirty", 4: "forty", 5: "fifty",
    6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety",
}

_TR_MONTHS = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]

_EN_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _normalize_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# Türkçe sayı okuma
# ---------------------------------------------------------------------------

def _tr_under_thousand(n: int) -> str:
    """1-999 arası → Türkçe ('999' → 'dokuz yüz doksan dokuz')."""
    if n == 0:
        return ""
    hundreds, rest = divmod(n, 100)
    tens, ones = divmod(rest, 10)
    parts = []
    if hundreds:
        parts.append("yüz" if hundreds == 1 else f"{_TR_ONES[hundreds]} yüz")
    if rest:
        if rest < 20:
            parts.append(_TR_ONES[rest])
        elif tens:
            parts.append(_TR_TENS[tens])
            if ones:
                parts.append(_TR_ONES[ones])
        else:  # 20-99 arası tam kat (20, 40, ...)
            parts.append(_TR_TENS[tens])
    return " ".join(parts)


def _tr_number(n: int) -> str:
    """Negatif ve 0 dahil tam sayı okuma."""
    if n == 0:
        return "sıfır"
    sign = ""
    if n < 0:
        sign = "eksi "
        n = -n
    groups = []  # (değer, ad) büyükten küçüğe
    for value, name in ((10**9, "milyar"), (10**6, "milyon"), (1000, "bin")):
        if n >= value:
            count, n = divmod(n, value)
            if count == 1:
                groups.append(name if name == "bin" else f"bir {name}")
            else:
                groups.append(f"{_tr_number(count)} {name}")
    if n:
        groups.append(_tr_under_thousand(n))
    return sign + " ".join(g for g in groups if g)


def _tr_decimal(num_str: str) -> str:
    """'3.5' → 'üç buçuk', '3.75' → 'üç virgül yetmiş beş', '12.5' → 'on iki buçuk'."""
    whole, frac = num_str.split(".")
    whole_txt = _tr_number(int(whole)) if whole else "sıfır"
    if frac == "5":  # .5 → buçuk
        return f"{whole_txt} buçuk"
    return f"{whole_txt} virgül {' '.join(_tr_number(int(d)) for d in frac)}"


def _tr_time(hh_mm: str) -> str:
    """'14:30' → 'on dört buçuk'; '14:00' → 'on dört'; '14:15' → 'on dört on beş'."""
    hh, mm = hh_mm.split(":")
    h = int(hh)
    m = int(mm)
    if m == 0:
        return f"{_tr_number(h)}"
    if m == 30:
        return f"{_tr_number(h)} buçuk"
    if m == 15:
        return f"{_tr_number(h)} on beş"
    return f"{_tr_number(h)} {_tr_number(m)}"


_TR_HARD_CONSONANTS = set("fstkçşhp")


def _tr_harden_suffix(spoken: str, sep: str, suffix: str) -> str:
    """Ünsüz benzeşmesi: 'on dört buçuk' + \"'\" + 'da' → \"on dört buçuk'ta\"."""
    if not suffix:
        return spoken
    s = spoken.rstrip().lower()
    if s and s[-1] in _TR_HARD_CONSONANTS:
        if suffix[0] == "d":
            suffix = "t" + suffix[1:]
        elif suffix[0] == "D":
            suffix = "T" + suffix[1:]
    return f"{spoken}{sep}{suffix}"


def _tr_date(dots: str) -> str:
    """'24.12.2026' → 'yirmi dört Aralık iki bin yirmi altı'."""
    parts = dots.split(".")
    if len(parts) != 3:
        return dots
    d, m, y = (int(p) for p in parts)
    if not (1 <= d <= 31 and 1 <= m <= 12 and 1900 <= y <= 2100):
        return dots
    return f"{_tr_number(d)} {_TR_MONTHS[m - 1]} {_tr_number(y)}"


# --- TR kısaltmalar ---

_TR_ABBREV = {
    "dr.": "doktor",
    "prof.": "profesör",
    "doç.": "doçent",
    "arş. gör.": "araştırma görevlisi",
    "arş.": "araştırma",
    "öğr.": "öğretim üyesi",
    "yy.": "yüzyıl",
    "y.y.": "yüzyıl",
    "no.": "numara",
    "sf.": "sayfa",
    "sh.": "sayfa",
    "vb.": "ve benzeri",
    "vs.": "ve benzeri",
    "örn.": "örneğin",
    "ör.": "örneğin",
    "bkz.": "bakınız",
    "tbmm": "te be me me",
    "ing.": "İngilizce",
    "müh.": "mühendis",
}

# --- EN kısaltmalar ---

_EN_ABBREV = {
    "dr.": "doctor",
    "prof.": "professor",
    "mr.": "mister",
    "mrs.": "misses",
    "ms.": "miss",
    "st.": "saint",
    "jr.": "junior",
    "sr.": "senior",
    "etc.": "etcetera",
    "vs.": "versus",
    "approx.": "approximately",
    "e.g.": "for example",
    "i.e.": "that is",
    "no.": "number",
    "fig.": "figure",
}


def _apply_abbrev(text: str, table: dict) -> str:
    """Kısaltmaları değiştir. Nokta ile bitenler ('Dr.', 'yy.') ve noktasız
    kelime kısaltmaları ('tbmm'). Kısa kısaltmalar yalnız noktalı hallerinde
    eşleşir; böylece 'sayfa' gibi kelimelerin içi bozulmaz."""
    dotted = {k: v for k, v in table.items() if k.endswith(".")}
    plain = {k: v for k, v in table.items() if not k.endswith(".")}

    def dotted_repl(m: re.Match) -> str:
        raw = m.group(0)
        new = dotted[raw.lower()]
        return new.capitalize() if raw[0].isupper() else new

    def plain_repl(m: re.Match) -> str:
        raw = m.group(0)
        new = plain[raw.lower()]
        return new.capitalize() if raw[0].isupper() else new

    # Nokta ile bitenler: anahtarın noktası desenin parçası; kelime başı +
    # ardından harf gelmemeli
    if dotted:
        pat_d = "|".join(
            re.escape(k) for k in sorted(dotted, key=len, reverse=True)
        )
        text = re.sub(
            rf"(?<![A-Za-z0-9])(?:{pat_d})(?![A-Za-z])",
            dotted_repl,
            text,
            flags=re.IGNORECASE,
        )
    # Noktasızlar: tam kelime olarak
    if plain:
        pat_p = "|".join(
            re.escape(k) for k in sorted(plain, key=len, reverse=True)
        )
        text = re.sub(
            rf"\b({pat_p})\b",
            plain_repl,
            text,
            flags=re.IGNORECASE,
        )
    return text


# ---------------------------------------------------------------------------
# normalize_tr / normalize_en
# ---------------------------------------------------------------------------

def normalize_tr(text: str) -> str:
    """Türkçe metin: sayı, ondalık, yüzde, saat, tarih, kısaltma → okunuş."""
    text = _normalize_spaces(text)

    # Tarih: 24.12.2026 (önce tarih, sayıdan önce işlenmeli)
    text = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", lambda m: _tr_date(m.group(0)), text)

    # Saat: 14:30, 14:30'da, 14:00'de
    def tr_time_repl(m: re.Match) -> str:
        spoken = _tr_time(f"{m.group(1)}:{m.group(2)}")
        if m.group(3) and m.group(4):
            return _tr_harden_suffix(spoken, m.group(3), m.group(4))
        return spoken

    text = re.sub(
        r"\b([01]?\d|2[0-3]):([0-5]\d)(?:(['’])([A-Za-zÇĞİÖŞÜçğıöşü]+))?",
        tr_time_repl,
        text,
    )

    # Yüzde: %40, %40,5 ve TR metinlerdeki "40%" yazımı
    def tr_percent(val: str) -> str:
        if "." in val:
            return f"yüzde {_tr_decimal(val)}"
        return f"yüzde {_tr_number(int(val))}"

    text = re.sub(r"%\s?(\d+(?:[.,]\d+)?)", lambda m: tr_percent(m.group(1).replace(",", ".")), text)
    text = re.sub(r"\b(\d+(?:[.,]\d+)?)\s?%", lambda m: tr_percent(m.group(1).replace(",", ".")), text)

    # Binlik ayraçlı tam sayılar: 1.250, 1.000.000 → 1250, 1000000
    # (ondalidan ÖNCE: 1.000 binlik, 3.5 ondalık — 3 haneli grup kuralı ayırır)
    text = re.sub(r"\b(\d{1,3}(?:\.\d{3})+)\b", lambda m: m.group(0).replace(".", ""), text)

    # Ondalık virgül → nokta: 27,5 → 27.5 (ondalidan ÖNCE)
    text = re.sub(r"\b(\d+),(\d+)\b(?!\d)", lambda m: f"{m.group(1)}.{m.group(2)}", text)

    # Negatif sayılar: -3.5 → eksi üç buçuk, -5 → eksi beş
    # (XTTS-2 veya 3-5 gibi tireli ifadeleri bozmamak için öncesinde harf/rakam olmamalı)
    text = re.sub(
        r"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9])-(\d+\.\d+)\b",
        lambda m: f"eksi {_tr_decimal(m.group(1))}",
        text,
    )
    text = re.sub(
        r"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9])-(\d+)\b",
        lambda m: f"eksi {_tr_number(int(m.group(1)))}",
        text,
    )

    # Ondalılar: 3.5 → üç buçuk
    text = re.sub(r"\b(\d+\.\d+)\b", lambda m: _tr_decimal(m.group(1)), text)

    # Tam sayılar
    def tr_int(m: re.Match) -> str:
        return _tr_number(int(m.group(0)))

    text = re.sub(r"\b\d+\b", tr_int, text)

    # Kısaltmalar (sayılardan sonra; "Dr." gibi)
    text = _apply_abbrev(text, _TR_ABBREV)

    return text


def normalize_en(text: str) -> str:
    """İngilizce metin: sayı, ondalık, yüzde, saat, tarih, kısaltma → okunuş."""
    text = _normalize_spaces(text)

    # Tarih: 24.12.2026 veya 12/24/2026
    text = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b",
                  lambda m: _en_date(int(m.group(1)), int(m.group(2)), int(m.group(3))), text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b",
                  lambda m: _en_date(int(m.group(2)), int(m.group(1)), int(m.group(3))), text)

    # Saat
    text = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b",
                  lambda m: _en_time(int(m.group(1)), int(m.group(2))), text)

    # Yüzde: "40%", "40 %", "%40"
    def en_percent(val: str) -> str:
        if "." in val:
            return f"{_en_decimal(val)} percent"
        return f"{_en_number(int(val))} percent"

    text = re.sub(r"\b(\d+(?:\.\d+)?)\s?%", lambda m: en_percent(m.group(1)), text)
    text = re.sub(r"%\s?(\d+(?:\.\d+)?)", lambda m: en_percent(m.group(1)), text)

    # Binlik ayraçlı tam sayılar: 1,250 / 1.250 / 12.345 → 1250 / 12345
    # (ondalidan ÖNCE; 3 haneli grup şartı 3.5 ondalığını bozmaz)
    text = re.sub(r"\b(\d{1,3}(?:,\d{3})+)\b", lambda m: m.group(1).replace(",", ""), text)
    text = re.sub(r"\b(\d{1,3}(?:\.\d{3})+)\b", lambda m: m.group(0).replace(".", ""), text)

    # Ondalılar
    text = re.sub(r"\b(\d+\.\d+)\b", lambda m: _en_decimal(m.group(1)), text)

    # Tam sayılar
    text = re.sub(r"\b\d+\b", lambda m: _en_number(int(m.group(0))), text)

    # Kısaltmalar
    text = _apply_abbrev(text, _EN_ABBREV)

    return text


def _en_under_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        parts.append(f"{_EN_ONES[hundreds]} hundred")
    if rest:
        if rest < 20:
            parts.append(_EN_ONES[rest])
        elif rest < 100:
            tens, ones = divmod(rest, 10)
            parts.append(_EN_TENS[tens] + (f"-{_EN_ONES[ones]}" if ones else ""))
    return " ".join(parts)


def _en_number(n: int) -> str:
    if n == 0:
        return "zero"
    sign = ""
    if n < 0:
        sign = "minus "
        n = -n
    groups = []
    for value, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= value:
            count, n = divmod(n, value)
            groups.append(f"{_en_number(count)} {name}")
    if n:
        groups.append(_en_under_thousand(n))
    return sign + " ".join(groups)


def _en_decimal(num_str: str) -> str:
    whole, frac = num_str.split(".")
    whole_txt = _en_number(int(whole)) if whole else "zero"
    if frac == "5":
        return f"{whole_txt} and a half"
    return f"{whole_txt} point {' '.join(_EN_ONES[int(d)] for d in frac)}"


def _en_time(h: int, m: int) -> str:
    # 24 saatlik dilimi 12'lik okunuşa çevir: 14:30 → "half past two"
    h12 = h % 12 or 12
    if m == 0:
        return f"{_en_number(h12)} o'clock"
    if m == 30:
        return f"half past {_en_number(h12)}"
    if m == 15:
        return f"a quarter past {_en_number(h12)}"
    return f"{_en_number(h12)} {_en_number(m)}"


def _en_date(d: int, m: int, y: int) -> str:
    if not (1 <= d <= 31 and 1 <= m <= 12 and 1900 <= y <= 2100):
        return f"{d} {m} {y}"
    return f"{_EN_MONTHS[m - 1]} {_en_number(d)}, {_en_number(y)}"


# ---------------------------------------------------------------------------
# adapt_inline_english — Türkçe cümledeki İngilizce teknik kelimeler
# ---------------------------------------------------------------------------

# kelime → fonetik Türkçe yazım. Sözlükte TÜRKÇE okunuşun temel hali var;
# ek, son heceyi hesaplayıp ünlü uyumuna göre yumuşatılarak takılır.
_TECH_PHRASES = {
    # çok kelimeli özel durumlar (önce eşleşsin)
    "backend tarafında": "bekend tarafında",
    "backend": "bekend",
    "frontend": "frantend",
    "full stack": "ful stak",
    "data base": "deytabeyz",
    "version": "verşın",
    "branch": "branç",
    "commit": "komit",
    "deploy": "diploy",
    "deployment": "diployment",
    "cache": "keş",
    "caché": "keş",
    "backup": "bekap",
    "update": "apdeyt",
    "upgrade": "apgreyd",
    "release": "riliyz",
    "merge": "merj",
    "pull request": "pul rikuest",
    "code review": "kod rivyü",
    "sprint": "sprint",
    "standup": "standap",
    "deadline": "dedlayn",
    "bug": "bag",
    "patch": "peç",
    "server": "servır",
    "client": "klayent",
    "login": "login",
    "logout": "logaut",
    "session": "seşın",
    "token": "touken",
    "endpoint": "endpoynt",
    "payload": "peylouad",
    "request": "rikuest",
    "response": "rispans",
    "stream": "strem",
    "socket": "soket",
    "thread": "sred",
    "process": "proses",
    "memory": "memori",
    "storage": "storij",
    "database": "deytabeyz",
    "schema": "şema",
    "query": "kuiri",
    "index": "indeks",
    "log": "log",
    "logs": "loglar",
    "stack": "stak",
    "queue": "kyu",
    "cron": "cron",
    "kernel": "körnıl",
    "framework": "freymvork",
    "library": "laybrari",
    "module": "modul",
    "package": "pakeç",
    "script": "skript",
    "plugin": "plagin",
    "extension": "ekstenşın",
    "feature": "fiçır",
    "dashboard": "daşbord",
    "panel": "panel",
    "window": "uindou",
    "folder path": "foldır pet",
    "folder": "foldır",
    "path": "pet",
    "link": "link",
    "url": "url",
    "host": "host",
    "domain": "domeyn",
    "proxy": "proksi",
    "firewall": "fayervol",
    "port": "port",
    "bandwidth": "bendvidt",
    "latency": "leytensi",
    "throughput": "truput",
    "cloud": "klavd",
    "container": "konteynır",
    "cluster": "klaster",
    "node": "noud",
    "api": "api",
    "sdk": "sdk",
    "ui": "ui",
    "ux": "ux",
    "app": "ap",
    "email": "imeyl",
    "inbox": "inboks",
    "sync": "sink",
    "backup drive": "bekap drayv",
}

_TECH_WORDS = sorted(_TECH_PHRASES, key=len, reverse=True)

# Ekleme kuralları: son hece dar ünlü (e/i/ö/ü) içeriyorsa ince, genişse kalın.
# "a/e" eki: dar→e (keş'te), geniş→a. Sözlükte 'e' ile biten kelimeler bu kuralı
# izler: "keş" → "keşde" (ince), "servır" → "servırde" (ince), "modul" → "modulda" (geniş).
_VOWELS = set("aeıioöuü")
_DAR = set("eİiıöÖüÜ")


def _last_vowel(word: str) -> str:
    for ch in reversed(word.lower()):
        if ch in _VOWELS:
            return ch
    return "a"


def _harmony_suffix(word: str, suffix_a: str, suffix_e: str) -> str:
    """Ünlü uyumuna göre ek: dar ünlüyse ince (e), genişse kalın (a)."""
    lv = _last_vowel(word)
    return suffix_e if lv in _DAR else suffix_a


# common Turkish suffix patterns appended to English loanwords
_SUFFIX_RE = re.compile(
    r"^(?P<stem>[A-Za-z]+)(?P<sep>['’]?)\s*(?P<suffix>(?:d[ae]n?|t[ae]n?|l[ae]r?|"
    r"da|de|ta|te|ı|i|u|u|nda|nde|nda|da|in|ın|un|ün|ın|na|ne|a|e|"
    r"dan|ten|nın|nin|nun|nın|yla|yle|daki|deki|ki|si|si|leri|ları|lar))"
)


def _adapt_token(token: str) -> str:
    """Tek token: 'cache'ten' → "keş'ten", 'deploy' → 'diploy'."""
    low = token.lower().strip(".,;:!?()«»\"'")
    core = low.strip(".,;:!?()«»\"'")

    # 'cache'ten' gibi kesme işaretli ek
    m = re.match(r"^([A-Za-z]+)['’](.+)$", token)
    if m:
        stem, suff = m.group(1), m.group(2)
        key = stem.lower()
        if key in _TECH_PHRASES:
            phon = _TECH_PHRASES[key]
            # ek zaten Türkçe okunuşla yazılmış: sadece son harfi fonetik uyumlu yap
            return f"{phon}'{suff}"
        return f"{stem}'{suff}"

    if core in _TECH_PHRASES:
        return _TECH_PHRASES[core]

    # ekli hali: 'cache' + 'ten' ayrı yazılmışsa
    m = re.match(r"^([A-Za-z]+)\s+(.+)$", token)
    if m:
        stem, suff = m.group(1), m.group(2)
        if stem.lower() in _TECH_PHRASES:
            phon = _TECH_PHRASES[stem.lower()]
            return f"{phon} {suff}"

    return token


def adapt_inline_english(text: str) -> str:
    """Türkçe cümle içindeki yalnız İngilizce teknik kelimeleri fonetik Türkçeleştir.

    'cache'ten okudum' → "keş'ten okudum"
    'deploy ettik'      → "diploy ettik"
    'backend tarafında' → "bekend tarafında"
    """
    # Çok kelimeli ifadeleri önce işle (backend tarafında → bekend tarafında)
    out = text
    for phrase in _TECH_WORDS:
        if " " in phrase:
            out = re.sub(
                rf"(?i)\b{re.escape(phrase)}\b",
                lambda m, p=phrase: _TECH_PHRASES[p],
                out,
            )

    # Tek kelimeliler + kesme işaretli ekli halleri
    def word_repl(m: re.Match) -> str:
        return _adapt_token(m.group(0))

    # 'cache'ten', 'cache'ı' ve 'deploy'ü' gibi Türkçe ekli haller dahil
    tokens = re.findall(r"[A-Za-z]+(?:['’][A-Za-zÇĞİÖŞÜçğıöşü]+)?", out)
    # Türkçe harfler de kelime karakteridir: 'bug' sözlükte var diye 'bugün'
    # kelimesinin içindeki 'bug' değiştirilmemeli (aksine 'bagün' oluyordu).
    for tok in tokens:
        if re.search(r"[A-Za-z]", tok) and tok.lower() not in ("tr", "en"):
            new = _adapt_token(tok)
            if new != tok:
                out = re.sub(
                    rf"(?<![A-Za-zÇĞİÖŞÜçğıöşü]){re.escape(tok)}(?![A-Za-zÇĞİÖŞÜçğıöşü])",
                    new, out, count=1,
                )
    return out


# ---------------------------------------------------------------------------
# split_bilingual_blocks — TR/EN cümle blokları
# ---------------------------------------------------------------------------

_EN_MARKERS = {
    "the", "and", "for", "are", "was", "were", "with", "that", "this", "have",
    "has", "had", "you", "your", "not", "but", "from", "they", "their", "what",
    "when", "where", "which", "will", "would", "can", "could", "should", "does",
    "did", "been", "being", "been", "more", "most", "some", "than", "then",
    "there", "here", "how", "why", "about", "into", "over", "under", "again",
    "only", "just", "know", "think", "see", "way", "thing", "people", "work",
    "world", "time", "day", "year", "back", "only", "very", "much", "many",
    "these", "those", "isn't", "aren't", "don't", "doesn't", "didn't", "it's",
}

_TR_MARKERS = {
    "ve", "ile", "bir", "için", "de", "da", "ne", "mu", "mı", "çok", "daha",
    "en", "gibi", "kadar", "sonra", "önce", "şey", "kez", "ise", "ya", "ki",
    "olarak", "oldu", "olur", "eder", "yapar", "gider", "bakım", "taraf",
    "tarafında", "içinde", "üzerinde", "hakkında", "dolayı", "göre", "bu",
    "şu", "o", "biz", "siz", "onlar", "ben", "sen", "hepsi", "hiç", "zaten",
    "farklı", "aynı", "bütün", "her", "biraz", "nasıl", "neden", "nerede",
    "ne zaman", "yok", "var", "ydi", "iken", "ken", "lar", "leri",
}


def _lang_score(sentence: str) -> float:
    """>0 → İngilizce baskın, <0 → Türkçe baskın. Sınır dışındakiler 0'a yakın."""
    words = re.findall(r"[a-zçğıöşü]+", sentence.lower())
    if not words:
        return 0.0
    score = 0
    for w in words:
        if w in _EN_MARKERS:
            score += 1
        if w in _TR_MARKERS:
            score -= 1
    #TR/EN karakter ipuçları: ç, ğ, ı, ş, ö, ü
    chars = sentence.lower()
    tr_chars = sum(chars.count(c) for c in "çğıöşü")
    score -= 0.5 * tr_chars / max(len(chars), 1) * 10
    return score / max(len(words), 1)


def split_bilingual_blocks(text: str) -> list:
    """Metni cümle cümle ("tr"|"en", cümle) bloklarına ayır."""
    sentences = re.split(r"(?<=[.!?…])\s+", _normalize_spaces(text))
    blocks = []
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        score = _lang_score(sent)
        lang = "en" if score > 0 else "tr"
        if blocks and blocks[-1][0] == lang:
            blocks[-1] = (lang, blocks[-1][1] + " " + sent)
        else:
            blocks.append((lang, sent))
    return blocks


# ---------------------------------------------------------------------------
# Hızlı test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests_tr = [
        "2026 yılında 3.5 milyon kişi kayıtlıydı.",
        "Proje %40 ilerledi ve 14:30'da teslim edildi.",
        "24.12.2026 tarihine kadar 1250 sayfa yazdım.",
        "Dr. Ayşe Yılmaz ile Prof. Demir görüştük.",
        "cache'ten deploy ettik, backend tarafında sorun vardı.",
        "3.5 ve 27,5 ve %99,9 denedim.",
        "1.000.000 kişi, 100 kişi, 20 kişi, 13 kişi.",
        "100 ve 999 ve 1000 ve 2000 ve 1000000.",
        "1.250 ve 12.345 ve 1.234.567.",
        "30 dakika, 90 dakika, 5 saat.",
        "14:00'de, 14:15'de, 14:30'da, 14:45 ve 14:20'de.",
        "Bugün -5 derece, yarın -3.5 derece; XTTS-2 ve 3-5 arası.",
        "ing. kursunu müh. arkadaşım TBMM önünde anlattı.",
        "frontend upgrade session response process index path node cache'ı pazar file çorap.",
    ]
    tests_en = [
        "In 2026 about 3.5 million people signed up.",
        "The project is 40% done, delivered at 14:30.",
        "24.12.2026 and 12/24/2026 dates, 1,250 pages.",
        "Dr. Ayşe and Prof. Smith met.",
        "100 and 999 and 1000 and 2000 and 1000000.",
        "3.5 and 27.5 and 99.9 percent.",
        "1.250 and 12.345 and 1.234.567.",
        "2 o'clock, 9:15, 9:30, 9:45.",
    ]
    for t in tests_tr:
        print(f"[TR] {t}\n  -> {adapt_inline_english(normalize_tr(t))}")
    print()
    for t in tests_en:
        print(f"[EN] {t}\n  -> {normalize_en(t)}")
    print()
    blocks = split_bilingual_blocks(
        "Merhaba, bu Türkçe bir cümle. The project is ready now. "
        "İkinci Türkçe cümle bu. We deployed the new version yesterday."
    )
    for lang, sent in blocks:
        print(f"[{lang}] {sent}")