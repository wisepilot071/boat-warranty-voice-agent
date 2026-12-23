"""Conservative spoken-entity parsing. Ambiguity is reported, never guessed."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .text import tokens

_EN = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_HI_DEV = (
    "शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस "
    "चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ "
    "साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी "
    "अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
_HI_ROM = {
    "shunya": 0, "sunya": 0, "shoonya": 0, "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4,
    "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "cheh": 6, "che": 6, "chah": 6, "saat": 7, "sat": 7,
    "aath": 8, "ath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "baarah": 12, "terah": 13, "chaudah": 14,
    "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "ikkis": 21, "bais": 22,
    "teis": 23, "chaubis": 24, "chaubees": 24, "pachees": 25, "pachis": 25, "chabbis": 26, "chhabbis": 26,
    "sattais": 27, "atthais": 28, "tees": 30, "chalis": 40, "pachas": 50, "pachaas": 50, "saath_": 60,
    "sattar": 70, "assi": 80, "nabbe": 90, "bayanve": 92, "banve": 92,
}  # fmt: skip
_ALIASES = {"पाँच": 5, "छः": 6, "छे": 6, "oh": 0, "फाइव": 5, "जीरो": 0, "ज़ीरो": 0, "nil": 0}
NUM: dict[str, int] = {w: i for i, w in enumerate(_EN)} | _TENS | {w: i for i, w in enumerate(_HI_DEV)} | _HI_ROM | _ALIASES
_REPEAT = {"double": 2, "triple": 3, "डबल": 2, "ट्रिपल": 3, "dabal": 2, "tripal": 3}
_CORRECT = {"sorry", "actually", "correction", "nahi", "no", "wait", "माफ़"}
_ALWAYS_FILLER = {
    "uh", "um", "umm", "hmm", "and", "aur", "is", "hai", "my", "mera", "number", "the", "it's", "its", "phone",
    "mobile", "pincode", "pin", "code", "ka", "ji", "haan", "yes", "it", "a", "digits", "order", "id", "boat",
    "delivery", "registered", "ok", "okay", "then", "phir", "please", "so", "see", "wala", "ko", "se", "mein",
    "to", "toh", "hello", "hi", "sir", "madam", "this", "area", "name", "was", "tha", "i", "am", "main", "saying",
}  # fmt: skip


@dataclass(frozen=True)
class Digits:
    value: str
    ambiguous: bool = False
    trailing_filler: bool = False


def _run(toks: list[str]) -> tuple[str, bool]:
    out, i, bad = "", 0, False
    while i < len(toks):
        t = toks[i]
        if t in _REPEAT:
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            d = nxt if nxt.isdigit() and len(nxt) == 1 else str(NUM[nxt]) if NUM.get(nxt, 99) < 10 else ""
            if d:
                out, i = out + d * _REPEAT[t], i + 2
                continue
            bad = True
        elif t.isdigit():
            out += t
        elif t in _TENS:
            unit = NUM.get(toks[i + 1], 99) if i + 1 < len(toks) else 99
            if 1 <= unit <= 9 and toks[i + 1] in _EN:
                out, i = out + str(_TENS[t] + unit), i + 2
                continue
            out += str(_TENS[t])
        elif t in NUM:
            out += str(NUM[t])
        i += 1
    return out, bad


def _raw_tokens(text: str) -> list[str]:
    """Tokenise digits before word canonicalisation ('do' is both 'two' and 'give')."""
    text = re.sub(r"(?<=\d)[\s\-–,.]+(?=\d)", " ", text)
    raw = [w.lower().replace("’", "'") for w in re.findall(r"[\w\u0900-\u097F]+(?:['’]\w+)?", text)]
    out: list[str] = []
    for w in raw:
        if re.fullmatch(r"\d+", w) or w in NUM or w in _REPEAT:
            out.append(str(int(w)) if len(w) == 1 and w.isdigit() else w)
        else:
            out.extend(tokens(w) or [w])
    return out


def spoken_digits(text: str) -> Digits:
    """Concatenate spoken digits. After 'sorry' or 'nahi' the new group replaces the same-length tail."""
    groups: list[list[str]] = [[]]
    raw = _raw_tokens(text)
    for t in raw:
        if t in _CORRECT and any(x.isdigit() or x in NUM for x in groups[-1]):
            groups.append([])
        else:
            groups[-1].append(t)
    value, bad = "", False
    for g in groups:
        part, b = _run(g)
        bad |= b
        if part and value:
            bad |= len(part) > len(value)
            value = part if len(part) >= len(value) else value[: -len(part)] + part
        else:
            value += part
    return Digits(value, bad, bool(raw) and raw[-1] in {"uh", "um", "umm", "hmm", "and", "aur"})


_PRODUCT = {"airdopes", "rockerz", "stone", "wave", "speaker", "earbuds", "headphone", "neckband", "earphone"}


def is_digit_turn(text: str) -> bool:
    """True when the utterance is mostly a number rather than a sentence that mentions one."""
    raw = _raw_tokens(text)
    if order_digits(text) or (_PRODUCT & set(raw) and len(spoken_digits(text).value) < 10):
        return False
    nums = sum(t.isdigit() or t in NUM or t in _REPEAT for t in raw)
    words = sum(not (t.isdigit() or t in NUM or t in _REPEAT) and t not in _ALWAYS_FILLER for t in raw)
    return nums >= 2 and nums >= words or (nums == 1 and any(t.isdigit() and len(t) >= (2 if words == 0 else 6) for t in raw) and words <= 3)


def phone(text: str) -> Digits:
    d = spoken_digits(text)
    v = d.value
    if len(v) == 12 and v.startswith("91"):
        v = v[2:]
    elif len(v) == 11 and v.startswith("0"):
        v = v[1:]
    return Digits(v, d.ambiguous, d.trailing_filler)


_PHONETIC = re.compile(r"\b([A-Za-z])\s+(?:for|as in)\s+\w+", re.I)
_SYMBOL = {"dash": "-", "hyphen": "-", "dot": ".", "underscore": "_", "plus": "+", "apostrophe": "'", "at": "@", "slash": "/"}


def spelled(text: str) -> str:
    """Alphanumeric reference read out character by character."""
    text = _PHONETIC.sub(lambda m: m.group(1), text)
    toks = text.split()
    out, i = "", 0
    while i < len(toks):
        t = toks[i].strip(",.")
        low = t.lower()
        if low in _REPEAT and i + 1 < len(toks):
            nxt = toks[i + 1].lower().strip(",.")
            out += (str(NUM[nxt]) if NUM.get(nxt, 99) < 10 else nxt.upper()) * _REPEAT[low]
            i += 1
        elif low in _SYMBOL:
            out += _SYMBOL[low]
        elif low in NUM:
            out += str(NUM[low])
        elif len(t) == 1 or t.isdigit():
            out += t.upper()
        i += 1
    return out


def spelled_name(text: str) -> str:
    words = [spelled(w) for w in re.split(r"\s+space\s+", text, flags=re.I)]
    return " ".join("'".join(p.capitalize() for p in w.split("'")) for w in words)


def email(text: str) -> str | None:
    out = ""
    for t in text.split():
        low = t.lower().strip(",")
        out += _SYMBOL.get(low) or (str(NUM[low]) if NUM.get(low, 99) < 10 else low)
    return out if re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", out) else None


_SCALE = {"hundred": 100, "sau": 100, "सौ": 100, "thousand": 1000, "hazaar": 1000, "hazar": 1000, "हज़ार": 1000, "हजार": 1000,
          "lakh": 100000, "लाख": 100000}  # fmt: skip


def rupees(text: str) -> int | None:
    total = current = 0
    seen = False
    for raw in text.lower().replace(",", "").split():
        if raw.isdigit() or raw in NUM:
            current += int(raw) if raw.isdigit() else NUM[raw]
            seen = True
        elif raw in _SCALE:
            scale = _SCALE[raw]
            if scale == 100:
                current = max(current, 1) * 100
            else:
                total, current = total + max(current, 1) * scale, 0
    return total + current if seen else None


def order_digits(text: str) -> str | None:
    """An explicit order reference: 'BOAT-' and six digits, 'B O A T four eight ...' or six digits after 'order'."""
    m = re.search(r"\bB\s*O\s*A\s*T[\s\-]*(.*)", text, re.I | re.S)
    if m:
        d = spoken_digits(m.group(1)).value
        return d or None
    if re.search(r"\border\b|ऑर्डर", text, re.I):
        d = spoken_digits(text).value
        return d if 4 <= len(d) <= 6 else None
    return None
