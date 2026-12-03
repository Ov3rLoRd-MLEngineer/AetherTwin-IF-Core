"""Kana : hiragana ↔ katakana, romaji (Hepburn) ↔ hiragana, pinyin à chiffres → pinyin à accents.

Sert à chercher un mot japonais tapé en romaji (« taberu » → たべる) et à afficher une lecture en romaji. La même
table est reprise dans la page (`dict_app.js`) pour la saisie au clavier.
"""
from __future__ import annotations

import re
import unicodedata

HIRA_START, HIRA_END, KATA_OFFSET = 0x3041, 0x3096, 0x60

# romaji → hiragana, du plus long au plus court à l'usage
ROMAJI: dict[str, str] = {
    "kya": "きゃ", "kyu": "きゅ", "kyo": "きょ", "sha": "しゃ", "shu": "しゅ", "sho": "しょ", "she": "しぇ",
    "sya": "しゃ", "syu": "しゅ", "syo": "しょ", "cha": "ちゃ", "chu": "ちゅ", "cho": "ちょ", "che": "ちぇ",
    "tya": "ちゃ", "tyu": "ちゅ", "tyo": "ちょ", "nya": "にゃ", "nyu": "にゅ", "nyo": "にょ", "hya": "ひゃ",
    "hyu": "ひゅ", "hyo": "ひょ", "mya": "みゃ", "myu": "みゅ", "myo": "みょ", "rya": "りゃ", "ryu": "りゅ",
    "ryo": "りょ", "gya": "ぎゃ", "gyu": "ぎゅ", "gyo": "ぎょ", "ja": "じゃ", "ju": "じゅ", "jo": "じょ",
    "je": "じぇ", "jya": "じゃ", "jyu": "じゅ", "jyo": "じょ", "zya": "じゃ", "zyu": "じゅ", "zyo": "じょ",
    "bya": "びゃ", "byu": "びゅ", "byo": "びょ", "pya": "ぴゃ", "pyu": "ぴゅ", "pyo": "ぴょ", "dya": "ぢゃ",
    "dyu": "ぢゅ", "dyo": "ぢょ", "shi": "し", "chi": "ち", "tsu": "つ", "dzu": "づ", "fa": "ふぁ", "fi": "ふぃ",
    "fe": "ふぇ", "fo": "ふぉ", "fu": "ふ", "ti": "てぃ", "di": "でぃ", "tu": "とぅ", "du": "どぅ", "wi": "うぃ",
    "we": "うぇ", "va": "ゔぁ", "vi": "ゔぃ", "vu": "ゔ", "ve": "ゔぇ", "vo": "ゔぉ",
    "ka": "か", "ki": "き", "ku": "く", "ke": "け", "ko": "こ", "sa": "さ", "si": "し", "su": "す", "se": "せ",
    "so": "そ", "ta": "た", "te": "て", "to": "と", "na": "な", "ni": "に", "nu": "ぬ", "ne": "ね", "no": "の",
    "ha": "は", "hi": "ひ", "hu": "ふ", "he": "へ", "ho": "ほ", "ma": "ま", "mi": "み", "mu": "む", "me": "め",
    "mo": "も", "ya": "や", "yu": "ゆ", "yo": "よ", "ra": "ら", "ri": "り", "ru": "る", "re": "れ", "ro": "ろ",
    "la": "ら", "li": "り", "lu": "る", "le": "れ", "lo": "ろ", "wa": "わ", "wo": "を", "ga": "が", "gi": "ぎ",
    "gu": "ぐ", "ge": "げ", "go": "ご", "za": "ざ", "ji": "じ", "zi": "じ", "zu": "ず", "ze": "ぜ", "zo": "ぞ",
    "da": "だ", "de": "で", "do": "ど", "ba": "ば", "bi": "び", "bu": "ぶ", "be": "べ", "bo": "ぼ", "pa": "ぱ",
    "pi": "ぴ", "pu": "ぷ", "pe": "ぺ", "po": "ぽ", "xa": "ぁ", "xi": "ぃ", "xu": "ぅ", "xe": "ぇ", "xo": "ぉ",
    "xya": "ゃ", "xyu": "ゅ", "xyo": "ょ", "xtsu": "っ", "xtu": "っ", "nn": "ん", "n'": "ん",
    "a": "あ", "i": "い", "u": "う", "e": "え", "o": "お", "-": "ー",
}
_KEYS = sorted(ROMAJI, key=len, reverse=True)
_CONSONANTS = set("bcdfghjklmpqrstvwxyz")


def to_katakana(text: str) -> str:
    return "".join(chr(ord(c) + KATA_OFFSET) if HIRA_START <= ord(c) <= HIRA_END else c for c in text)


def to_hiragana(text: str) -> str:
    return "".join(chr(ord(c) - KATA_OFFSET) if HIRA_START + KATA_OFFSET <= ord(c) <= HIRA_END + KATA_OFFSET
                   else c for c in text)


def romaji_to_hiragana(text: str) -> str:
    """« taberu » → たべる, « kitte » → きって, « konnichiha » → こんにちは. Le reste ne change pas."""
    src, out, i = text.lower(), [], 0
    while i < len(src):
        c = src[i]
        if c in _CONSONANTS and c != "n" and i + 1 < len(src) and src[i + 1] == c:
            out.append("っ")  # consonne doublée
            i += 1
            continue
        if c == "n" and i + 2 < len(src) and src[i + 1] == "n" and src[i + 2] in "aiueoy":
            out.append("ん")  # « konnichiha » : le premier n est ん, le second commence に
            i += 1
            continue
        if c == "n" and (i + 1 == len(src) or (src[i + 1] in _CONSONANTS and src[i + 1] not in "ny")):
            out.append("ん")
            i += 1
            continue
        for key in _KEYS:
            if src.startswith(key, i):
                out.append(ROMAJI[key])
                i += len(key)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


_TO_ROMAJI = {v: k for k, v in sorted(ROMAJI.items(), key=lambda kv: -len(kv[0]))
              if not k.startswith(("x", "l", "si", "zi", "tu", "hu", "ty", "sy", "zy", "jy", "dz", "n'"))}
_TO_ROMAJI.update({"し": "shi", "ち": "chi", "つ": "tsu", "ふ": "fu", "じ": "ji", "ん": "n", "を": "o", "ぢ": "ji",
                   "づ": "zu", "ゔ": "vu"})


def hiragana_to_romaji(text: str) -> str:
    """Lecture en romaji Hepburn : « がっこう » → gakkou (sans macron, plus simple à taper)."""
    src, out, i = to_hiragana(text), [], 0
    while i < len(src):
        pair = src[i:i + 2]
        if len(pair) == 2 and pair in _TO_ROMAJI:
            out.append(_TO_ROMAJI[pair])
            i += 2
            continue
        c = src[i]
        if c == "っ" and i + 1 < len(src):
            nxt = _TO_ROMAJI.get(src[i + 1:i + 3]) or _TO_ROMAJI.get(src[i + 1], "")
            out.append(nxt[:1] if nxt and nxt[0] in _CONSONANTS else "")
            i += 1
            continue
        if c == "ん":
            nxt = _TO_ROMAJI.get(src[i + 1:i + 2], "")
            out.append("n'" if nxt[:1] in ("a", "i", "u", "e", "o", "y") else "n")  # きんえん → kin'en
            i += 1
            continue
        if c == "ー" and out:
            out.append(out[-1][-1:])
            i += 1
            continue
        out.append(_TO_ROMAJI.get(c, c))
        i += 1
    return "".join(out)


def is_romaji(text: str) -> bool:
    return bool(text) and bool(re.fullmatch(r"[A-Za-z' -]+", text))


# ---------- pinyin ----------
_TONES = {"a": "āáǎà", "e": "ēéěè", "i": "īíǐì", "o": "ōóǒò", "u": "ūúǔù", "ü": "ǖǘǚǜ"}


def _syllable(syl: str) -> str:
    m = re.fullmatch(r"([a-zü:]+)([1-5])", syl, re.IGNORECASE)
    if not m:
        return syl.replace("u:", "ü").replace("U:", "Ü")
    body, tone = m.group(1).replace("u:", "ü").replace("U:", "Ü"), int(m.group(2))
    if tone == 5:
        return body
    low = body.lower()
    if "a" in low:
        idx = low.index("a")
    elif "e" in low:
        idx = low.index("e")
    elif "ou" in low:
        idx = low.index("o")
    else:
        idx = max((i for i, ch in enumerate(low) if ch in "aeiouü"), default=-1)
    if idx < 0:
        return body
    mark = _TONES[low[idx]][tone - 1]
    return body[:idx] + (mark.upper() if body[idx].isupper() else mark) + body[idx + 1:]


def pinyin_marks(numbered: str) -> str:
    """« zhong1 guo2 » → « zhōng guó » (format de CC-CEDICT)."""
    return " ".join(_syllable(s) for s in numbered.split())


def pinyin_plain(text: str) -> str:
    """Pinyin sans tons ni espaces, pour chercher « zhongguo »."""
    stripped = unicodedata.normalize("NFD", text.replace("ü", "v").replace("Ü", "v"))
    return re.sub(r"[^a-z]", "", "".join(c for c in stripped if not unicodedata.combining(c)).lower())
