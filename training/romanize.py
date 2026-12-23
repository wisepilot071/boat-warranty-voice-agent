"""Turn Devanagari training sentences into the Roman spelling people type and speech engines return. Small, rule based, deterministic."""

from __future__ import annotations

import random
import re

CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह", "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(), strict=True)) | {"क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f"}
VOW = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri", "ऑ": "o", "ऍ": "e"}
SIGN = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ृ": "ri", "ॉ": "o", "ॅ": "e"}
WORD = {  # everyday spellings, including English loan words written in Devanagari
    "है": "hai", "हैं": "hain", "नहीं": "nahi", "मैं": "main", "में": "mein", "हूँ": "hoon", "हूं": "hoon", "मुझे": "mujhe", "मेरा": "mera", "मेरी": "meri", "मेरे": "mere", "और": "aur", "यह": "ye", "ये": "ye", "वह": "wo", "वो": "wo", "क्या": "kya", "क्यों": "kyun", "कब": "kab", "कहाँ": "kahan", "पर": "par", "को": "ko", "से": "se", "का": "ka", "की": "ki", "के": "ke",
    "ऑर्डर": "order", "रिफ़ंड": "refund", "रिफंड": "refund", "ट्रांसफर": "transfer", "ट्रांसफ़र": "transfer", "मैनेजर": "manager", "एजेंट": "agent", "सुपरवाइज़र": "supervisor", "कॉल": "call", "फ़ोन": "phone", "फोन": "phone", "पिकअप": "pickup", "डिलीवरी": "delivery", "डिलीवर": "delivered", "कूरियर": "courier", "ट्रैकिंग": "tracking", "वारंटी": "warranty", "गारंटी": "guarantee", "कैंसल": "cancel", "रद्द": "cancel", "स्पीकर": "speaker",
    "हेडफ़ोन": "headphone", "ईयरबड": "earbud", "ईयरबड्स": "earbuds", "नेकबैंड": "neckband", "घड़ी": "watch", "बैटरी": "battery", "चार्जिंग": "charging", "चार्जर": "charger", "चार्ज": "charge", "ब्लूटूथ": "bluetooth", "ऐप": "app", "वेबसाइट": "website", "मॉडल": "model", "पार्सल": "parcel", "बॉक्स": "box", "भुगतान": "payment", "टीम": "team", "बॉट": "bot", "मशीन": "machine", "रोबोट": "robot", "कंप्यूटर": "computer", "ईमेल": "email", "मैसेज": "message", "नंबर": "number", "बिल": "bill", "रुपये": "rupaye", "पैसे": "paise", "आवाज़": "awaaz", "समस्या": "problem", "शिकायत": "complaint", "तस्वीरें": "photos", "डिब्बा": "box", "डिब्बे": "box",
}


def word(w: str, r: random.Random) -> str:
    if w in WORD:
        return WORD[w]
    chars = [c for c in re.findall(r"[क-ह]\u093c|[\u0958-\u095f]|.", w)]
    chars = [{"\u0958": "क़", "\u0959": "ख़", "\u095a": "ग़", "\u095b": "ज़", "\u095c": "ड़", "\u095d": "ढ़", "\u095e": "फ़"}.get(c, c) for c in chars]
    out: list[str] = []
    n = len(chars)
    syll = 0
    for i, c in enumerate(chars):
        nxt = chars[i + 1] if i + 1 < n else ""
        if c in CONS:
            out.append(CONS[c])
            if nxt in SIGN or nxt == "्":
                continue
            last = i == n - 1
            after = chars[i + 1] in CONS and i + 2 < n and chars[i + 2] in SIGN if i + 1 < n else False
            if not last and not (syll >= 1 and after):  # inherent vowel, dropped at the end and before a long syllable
                out.append("a")
            syll += 1
        elif c in SIGN:
            out.append(SIGN[c])
            syll += 1
        elif c in VOW:
            out.append(VOW[c])
            syll += 1
        elif c in "ंँ":
            out.append("n")
    s = "".join(out)
    if r.random() < 0.35:
        s = re.sub(r"a$", "aa", s) if len(s) <= 4 else s.replace("v", "w")
    if r.random() < 0.25:
        s = re.sub(r"i$", "ee", s) if len(s) <= 5 else re.sub(r"(?<=[a-z])u(?=[a-z])", "oo", s, count=1)
    return s


def romanize(text: str, seed: int = 0) -> str:
    r = random.Random(f"{seed}:{text}")
    return re.sub(r"[\u0900-\u097f]+", lambda m: word(m[0], r), text).replace("।", ".")


if __name__ == "__main__":
    for t in ("मेरा रिफ़ंड अभी तक नहीं आया", "मुझे किसी अधिकारी से बात करनी है", "इससे कोई फ़ायदा नहीं हुआ", "स्पीकर अपने आप बंद हो जाता है", "कूरियर वाला आया ही नहीं", "यह गलत सामान भेज दिया"):
        print(romanize(t), "|", romanize(t, 1))
