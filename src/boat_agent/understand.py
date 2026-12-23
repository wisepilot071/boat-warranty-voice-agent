"""Deterministic interpretation of one final caller turn.

Nothing here can authorise an action. It turns words into typed observations. The engine and the
transaction gate decide what is allowed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from . import entities
from .text import canon, has

Consent = Literal["yes", "weak", "no", "hedge", "question", "ack", "unclear"]
ISSUES = ("no_sound", "not_charging", "bluetooth_pairing", "battery_drain", "physical_damage", "water_damage")
SLOTS = ("morning", "afternoon", "evening")

NEGATION = _NEG = r"nahi|not|no|never|mat|don't|didn't|isn't|wasn't|won't|can't|cannot|doesn't|haven't|dont|cant|doesnt"


# ---------------------------------------------------------------- consent
_STRONG = r"book karo|book it|go ahead|proceed|confirm(?: it| karo)?|yes please|please do|karo do|do it|book karo do|definitely|absolutely|bilkul|sure"
_AFFIRM = {"haan", "yes", "sure", "bilkul", "correct", "sahi", "right", "definitely", "absolutely", "ji", "okay",
           "theek", "accha", "fine", "confirm", "confirmed", "proceed", "please"}  # fmt: skip
_NEUTRAL = {
    "haan", "yes", "ji", "please", "book", "booking", "karo", "do", "de", "it", "that", "the", "for", "ka", "ko",
    "hai", "go", "ahead", "slot", "pickup", "wala", "sir", "madam", "you", "can", "now", "abhi", "aur", "and", "i",
    "want", "to", "se", "mein", "on", "in", "at", "a", "yeh", "woh", "is", "that's", "thats", "with", "works", "me",
    "great", "perfect", "thank", "thanks", "chahiye", "mujhe", "le", "this", "one", "replacement", "all", "good",
    "of", "course", "my", "mera", "arrange", "schedule", "ek", "dam", "so", "then", "ticket", "raise", "create", "an",
    "kariyega", "dijiyega", "would", "like", "december", "ho", "jaaye", "exactly", "what", "said", "pakka", "done", "bhai", "bhaiya", "didi", "yaar", "bana", "banao", "it's",
}  # fmt: skip
_HEDGE = (
    "maybe|perhaps|shayad|soch|think|let me|wait|ruko|but|lekin|if|agar|not sure|unsure|later|baad|check|probably|hold on|"
    "one (?:second|minute|moment)|ek minute|dekhta|dekhte|dekh|depends|might|i guess|hmm|umm|uh|only|sirf|unless"
)
_ACK = "sun raha|sunai|can hear|hear you|hearing|listening|i'm here|main hun|main hoon|line pe"


def consent(text: str, allowed_words: Iterable[str] = ()) -> Consent:
    """Whitelist classifier. Any word it cannot account for makes the answer unclear, never a yes."""
    c = canon(text)
    if not c.strip():
        return "unclear"
    words = [w for w in c.split() if w not in {"?", "!"}]
    affirm = has(c, _STRONG) or bool(_AFFIRM & set(words))
    neg = has(c, _NEG, "cancel", "leave it", "rehne do", "rehne", "bas", "stop", "chhodo", "skip")
    if has(c, _ACK):
        return "ack"
    if has(c, "not sure|unsure|no idea|don't know|dont know|address nahi|malum nahi|maloom nahi"):
        return "hedge"
    if neg and affirm:
        return "unclear"
    if has(c, _HEDGE):
        return "hedge"
    if "?" in c or has(c, "kya|kab|kitna|kahan|kaun|available|what|when|how|which|why|kyun|kaise|warranty"):
        return "question"
    if neg:
        lead = has(" ".join(words[:2]), _NEG, "bas|stop|cancel|skip|leave|rehne|chhodo")
        return "no" if lead or len(words) <= 4 else "unclear"
    if not affirm:
        return "unclear"
    residue = set(words) - _AFFIRM - _NEUTRAL - {w.lower() for w in allowed_words} - set(SLOTS)
    residue -= {"subah", "dopahar", "shaam", "kal", "tomorrow", "aaj"}
    residue = {w for w in residue if not w.isdigit() and w not in entities.NUM and w not in _WEEKDAY}
    if residue:
        return "unclear"
    if has(c, _STRONG, "haan", "yes", "correct", "sahi"):
        return "yes"
    return "weak"


# ---------------------------------------------------------------- dates and slots
_WEEKDAY = {n: i for i, names in enumerate((
    "monday somvaar", "tuesday mangalvaar", "wednesday budhvaar", "thursday guruvaar", "friday shukravaar",
    "saturday shanivaar", "sunday ravivaar")) for n in names.split()}  # fmt: skip
_RELATIVE = {"today": 0, "aaj": 0, "tomorrow": 1, "kal": 1, "parson": 2}
_SLOT_WORD = {"morning": "morning", "subah": "morning", "afternoon": "afternoon", "dopahar": "afternoon",
              "evening": "evening", "shaam": "evening"}  # fmt: skip


@dataclass
class When:
    day: date | None = None
    slot: str | None = None
    ambiguous: bool = False
    rejected: list[str] = field(default_factory=list)
    past: date | None = None  # "kal hi band hua tha" is yesterday, never a pickup day


def _surviving(words: list[str], table: dict[str, str]) -> tuple[list[str], list[str]]:
    """Mentions that are not negated ('morning nahi', 'not morning'), in order."""
    keep: list[str] = []
    dropped: list[str] = []
    for i, w in enumerate(words):
        if w not in table:
            continue
        after = words[i + 1 : i + 3]
        before = words[max(0, i - 1) : i]
        if "nahi" in after[:2] or "mat" in after[:2] or {"not", "don't"} & set(before) or (after[:1] == ["no"]):
            dropped.append(table[w])
        else:
            keep.append(table[w])
    return keep, dropped


def when(text: str, today: date) -> When:
    c = canon(text)
    words = c.split()
    keep, dropped = _surviving(words, _SLOT_WORD)
    corrected = has(c, "nahi|sorry|actually|instead|badal|change|rather|no")
    uniq = list(dict.fromkeys(keep))
    slot = uniq[-1] if uniq and (len(uniq) == 1 or corrected) else None
    ambiguous = len(uniq) > 1 and not corrected

    days: list[date] = []
    past: date | None = None
    spots = c.replace("day after tomorrow", "parson").split()
    for i, w in enumerate(spots):
        after = [x for x in spots[i + 1 : i + 3] if x not in {"ko", "wala", "hi", "ka"}][:1]
        if after in (["nahi"], ["mat"], ["no"]) or spots[max(0, i - 1) : i] in (["not"], ["don't"]):
            continue  # "parso nahi, kal subah" names tomorrow only
        if w in {"kal", "parson"} and has(" ".join(spots[i:]), "tha|thi|the|hua|hui|aaya tha|aayi thi"):
            past = today - timedelta(_RELATIVE[w])
            continue
        if w in _RELATIVE:
            days.append(today + timedelta(_RELATIVE[w]))
        elif w in _WEEKDAY:
            days.append(today + timedelta((_WEEKDAY[w] - today.weekday()) % 7 or 7))
    for m in re.finditer(r"(?<!\S)(\d{1,2})(?:st|nd|rd|th)?(?: (?:tareekh|of|ka))*(?: (december|january))?(?!\S)", _numbers(text)):
        n = int(m.group(1))
        if m.group(2) or re.search(r"st|nd|rd|th|tareekh", m.group(0)) or (is_date_like(c) and n >= today.day):
            month = {"december": 12, "january": 1}.get(m.group(2) or "", today.month)
            try:
                days.append(date(today.year + (month < today.month), month, n))
            except ValueError:
                ambiguous = True
    uniq_days = list(dict.fromkeys(days))
    day = uniq_days[-1] if uniq_days and (len(uniq_days) == 1 or corrected) else None
    return When(day, slot, ambiguous or (len(uniq_days) > 1 and not corrected), dropped, past)


def is_date_like(c: str) -> bool:
    return has(c, "morning|evening|afternoon|subah|shaam|dopahar|ko|december|january|slot|pickup|make|change|badal|instead") or len(c.split()) <= 3


def _numbers(text: str) -> str:
    """Canonical text with number words turned into digits, for dates and model numbers."""
    out: list[str] = []
    toks = canon(text).split()
    i = 0
    while i < len(toks):
        t = toks[i]
        n = entities.NUM.get(t)
        if n is None or t in {"do", "sat"}:
            out.append(t)
        elif n in range(20, 100, 10) and i + 1 < len(toks) and 1 <= entities.NUM.get(toks[i + 1], 99) <= 9:
            out.append(str(n + entities.NUM[toks[i + 1]]))
            i += 1
        else:
            out.append(str(n))
        i += 1
    return " ".join(out)


# ---------------------------------------------------------------- symptoms
@dataclass
class Fault:
    issue: str | None = None
    candidates: tuple[str, ...] = ()
    unsupported: str | None = None
    vague: bool = False
    clarify: str | None = None
    wet: bool = False


_WET = "washing machine|sink|toilet|bucket|juice|paani|baarish|bheeg|water|rain|rained|raining|wet|spilled|spilt|swimming|pool|washed|shower|liquid|chai|coffee"
_BROKE = "chewed|smashed|bent|run over|toot|crack|broken|broke|snapped|dented|damaged|damage"
_DROP = "gir|dropped|fell|drop|fallen"


def _denied(c: str, words: str) -> bool:
    """The exposure itself is negated. 'Got wet, no sound' and 'bheeg gaya, awaaz nahi' are not denials."""
    return has(
        c,
        rf"(?:{words})(?: (?:mein|se|hi|kabhi|bilkul|ko|ka)){{0,3}} nahi",
        rf"(?:{words}) (?:gir|laga|gaya|hua) (?:hi )?nahi",
        rf"(?:mein|se|kabhi|bilkul|hi) nahi (?:{words})",
        rf"(?:never|not|didn't|wasn't|hasn't|isn't|haven't|without|no)(?: (?:been|in|any|got|get|gotten|getting|the|it|exposed|to|near|touched|touch|fall|contact|with|even|actually)){{0,4}} (?:{words})",
    )


def _symptoms(c: str) -> Fault:
    f = Fault()
    found: list[str] = []
    f.wet = has(c, _WET) and not _denied(c, _WET)
    broke = has(c, _BROKE) and not _denied(c, _BROKE)
    drop = has(c, _DROP) and not _denied(c, _DROP) and not f.wet
    if has(c, "mic", "saamne wala(?: \\S+){0,2} (?:awaaz|nahi|sunai)(?: \\S+)*", "(?:can't|cannot|not|don't) hear me",
           "awaaz saamne(?: \\S+)*", "other person(?: \\S+)*"):  # fmt: skip
        f.unsupported = "microphone"
    elif has(c, "touch(?: \\S+)*", "tap controls?"):
        f.unsupported = "touch controls"
    elif has(c, "distorted|distortion|crackling|static|muffled|phati|phat") and not drop:
        f.unsupported = "distorted sound"
    elif has(c, "display|screen|strap|heart|steps|health") and not drop:
        f.unsupported = "display or health tracking"
    elif has(c, "hinge|loose|button"):
        f.unsupported = "loose or faulty part"
    elif has(c, "missing|kam mila|nahi mila|lost|kho gaya|gum gaya", "kho|gum"):
        f.unsupported = "missing or lost item"
    connected = has(c, "connect (?:ho|hota|to|toh)(?: \\S+){0,2} hai", "connects?(?: fine| ok| okay)?|connected|pairs|paired", "connect ho raha hai") and not has(
        c, "connect (?:hi )?nahi", "connect (?:hi )?nahi ho(?: \\S+)*", "(?:not|won't|doesn't|can't|isn't|no longer)(?: \\S+)? (?:connect|connects|connected|pair|paired)")  # fmt: skip
    pairing = not connected and has(
        c, "connect (?:hi )?nahi", "connect (?:hota|ho) (?:hi )?nahi", "(?:not|won't|doesn't|can't|isn't|cannot|unable to|no longer)(?: \\S+){0,2} (?:connect|connecting|connected|pair|pairing|paired)",
        "pair (?:hi )?nahi", "pairing (?:nahi|issue|problem|fail|failed)", "(?:show|dikha) (?:hi )?nahi", "bluetooth(?: \\S+){0,2} nahi", "(?:not|isn't|doesn't) (?:showing|show|appear|appearing|visible)(?: \\S+)*",
        "disconnects?|disconnecting|disconnect", "(?:can't|cannot|not|doesn't|unable to)(?: \\S+){0,2} (?:find|see|detect)(?: \\S+){0,4} (?:bluetooth|phone|list)", "(?:dhundh|dhoond|dhund|detect|search)(?: \\S+){0,2} nahi", "phone(?: \\S+){0,3} (?:dhundh|dhoond|dhund) nahi(?: \\S+)*", "bluetooth (?:issue|problem|fail)")  # fmt: skip
    charge_ok = has(c, "charg(?:e|ing|es) (?:ho|hota|to|toh)(?: \\S+){0,2} hai", "charges(?: fine)?", "full charge(?: \\S+){0,2}")
    not_charging = has(
        c, "charg(?:e|ing) (?:hi )?(?:nahi|band)", "charg(?:e|ing) (?:ho|hota) (?:hi )?nahi",
        "(?:not|won't|doesn't|isn't|stopped|can't|no)(?: \\S+){0,1} (?:charge|charging)",
        "zero percent(?: \\S+)*")  # fmt: skip
    if has(c, "(?:if|any|extra|there's|there is|without|free|koi)(?: \\S+){0,3} (?:charge|charges)", "charges? (?:kitna|lagega)(?: \\S+)*") and not has(c, "charge nahi ho(?: \\S+)*"):
        not_charging = False  # a fee, not a fault
    drain = has(
        c, "drains?|draining|drained|battery backup(?: \\S+)*", "(?:jaldi|\\S+ (?:ghante|hour|minute)(?: mein)?) khatam", "battery(?: \\S+){0,3} (?:khatam|dies|die|nahi ruk|low|down)",
        "(?:battery )?backup(?: \\S+){0,3} (?:kam|kaam|low|poor|bad|less)(?: \\S+)*", "charge(?: \\S+){0,2} (?:utar|khatam)(?: \\S+)*", "battery ruk nahi(?: \\S+)*", "battery (?:nahi|doesn't last|issue|problem)", "(?:doesn't|not|won't) last(?: \\S+)*", "ruko nahi rahi|ruko nahi raha")  # fmt: skip
    silent = has(
        c, "awaaz (?:hi |bilkul )?(?:nahi|band)", "awaaz(?: \\S+){0,2} nahi", "no (?:sound|audio)", "sound (?:hi )?(?:nahi|band)", "sound (?:is )?(?:not|gone)(?: \\S+)*", "silent|mute",
        "(?:can't|cannot|not|don't|couldn't) hear(?: anything| any| sound| music| it| from)*", "sunai nahi", "sunai(?: \\S+){0,2} nahi", "(?:gaana|gaane|music|song)(?: \\S+){0,3} nahi", "(?:not|isn't|no)(?: \\S+){0,2} sound", "sound (?:issue|problem)")  # fmt: skip
    if pairing and silent and not connected:
        silent = False
    if f.unsupported == "microphone":
        silent = False
    if drain and charge_ok:
        not_charging = False
    for flag, name in ((pairing, "bluetooth_pairing"), (silent, "no_sound"), (not_charging, "not_charging"), (drain, "battery_drain")):
        if flag:
            found.append(name)
    if f.wet:
        f.issue, f.candidates = "water_damage", ("water_damage", *found)
        return f
    if broke and not has(c, "(?:is|it's|are|still)(?: still)? broken") or drop:
        f.issue, f.candidates = "physical_damage", ("physical_damage", *found)
        return f
    if found:
        f.candidates = tuple(found)
        f.unsupported = None
        if len(found) == 1:
            f.issue = found[0]
        return f
    if f.unsupported:
        return f
    if has(c, "connection nahi chal raha", "connection(?: \\S+){0,2} (?:issue|problem|nahi)(?: \\S+)*"):
        f.clarify = "connection"
    elif has(c, "light(?: \\S+){0,2} nahi", "no light", "light (?:not|isn't)(?: \\S+)*"):
        f.clarify = "light"
    f.vague = has(
        c, "kaam nahi", "kaam hi nahi", "chal (?:hi )?nahi", "nahi chal", "not working|stopped working|doesn't work|isn't working|dead|faulty|defective|kharab|problem|issue|broken|band|gone|repair|replace|replacement|warranty|complaint|shikayat")  # fmt: skip
    return f


def fault(text: str) -> Fault:
    c = canon(text)
    for marker in ("actually", "sorry", "matlab", "i meant", "mera matlab", "rather"):
        head, sep, tail = c.partition(f" {marker} ")
        if sep:
            late = _symptoms(tail)
            if late.issue or late.candidates or late.unsupported:
                return late
    return _symptoms(c)


# ---------------------------------------------------------------- order mentions
_FAMILY = {
    "earbuds": "airdopes", "speaker": "stone", "headphone": "rockerz", "neckband": "rockerz", "watch": "wave",
    "smartwatch": "wave", "earphone": "airdopes",
}  # fmt: skip


def match_orders(text: str, orders: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    """(mentioned, rejected) order IDs, only ever from the verified allowlist passed in."""
    c = _numbers(text)
    words = c.split()
    compact = re.sub(r"(?<=\d) (?=\d)", "", c)
    explicit = entities.order_digits(text)
    if explicit:
        owned = [o["order_id"] for o in orders if o["order_id"].split("-")[-1].endswith(explicit) and len(explicit) >= 4]
        if len(owned) == 1:
            return owned, []
    scores: dict[str, int] = {}
    rejected: list[str] = []
    for o in orders:
        model = canon(o.get("model", ""))
        nums = re.findall(r"\d+", model)
        names = {w for w in model.split() if w.isalpha() and len(w) > 2 and w not in {"boat", "pro", "plus", "call"}}
        names |= {k for k, v in _FAMILY.items() if v in names}
        names |= {w for w in canon(o.get("product", "")).split() if w in _FAMILY}
        score = 0
        for n in nums:
            if len(n) >= 3 and re.search(rf"(?<!\d){n}(?!\d)", compact):
                score += 4
        for i, w in enumerate(words):
            if w in names:
                follow = words[i + 1 : i + 3]
                if "nahi" in follow[:1] or (follow[1:2] == ["nahi"] and follow[0].isdigit()) or words[max(0, i - 1)] == "not":
                    if not has(c, f"{w} nahi (?:chal|connect|charge|ho|kaam|sun)(?: \\S+)*"):
                        rejected.append(o["order_id"])
                        score -= 10
                score += 2
        if score > 0:
            scores[o["order_id"]] = score
    other_model = [n for n in re.findall(r"(?<!\d)\d{3,4}(?!\d)", compact) if not any(n in canon(o.get("model", "")) for o in orders)]
    if other_model and scores and max(scores.values()) < 4 and has(c, "airdopes|rockerz|stone|wave"):
        return [], rejected
    top = max(scores.values(), default=0)
    return [k for k, v in scores.items() if v == top], list(dict.fromkeys(rejected))


# ---------------------------------------------------------------- intents
_PATTERNS: dict[str, tuple[str, ...]] = {
    "hazard": (
        "smoke|dhuan|fire|flames?|spark|sparks|sparking|explode|exploded|explosion|blast|blasted|swelling|swollen|swelled|bulging|leaking",
        "battery(?: \\S+){0,3} phool", "phool gaya", "(?:burn|burnt|burned|burning)(?: \\S+)*", "jal gaya", "jal rah[ai]|jal raha", "haath jal(?: \\S+)*", "current lag(?: \\S+)*", "electric shock",
        "(?:very|too|bahut|extremely|zyada) (?:hot|garam)", "overheat(?:s|ing|ed)?", "aag", "injur(?:y|ed)", "ear(?: \\S+){0,2} bleeding"),
    "secret": ("password|passcode|otp|cvv|passphrase", "(?:upi|atm|card|payment|login) pin", "card number", "pin (?:is|hai)", "o t p"),
    "optout": (
        "(?:don't|do not|never|not)(?: ever)? (?:call|phone|ring|contact)(?: (?:me|mein|us|this number))?(?: (?:again|anymore|any more|ever))?(?: \\S+){0,2}", "(?:mujhe |mein )?(?:dobara |phir )?(?:call|phone) mat (?:karna|karo|kijiye|kariye|karein)(?: \\S+){0,2}",
        "(?:left|leave|keep) (?:me|mein) off(?: \\S+)*", "(?:take|remove)(?: \\S+){0,4} (?:number|me|mein)(?: \\S+){0,3} (?:campaign|list|calls)", "(?:don't|not) want to hear from(?: \\S+)*",
        "last promotional call", "no more (?:\\S+ )?calls?(?: \\S+)*", "retire my number(?: \\S+)*", "(?:don't|not) want(?: \\S+){0,3} by phone(?: \\S+)*", "calls to end for good",
        "doesn't want calls", "not receive(?: \\S+){0,3} by phone", "aage se(?: \\S+){0,4} (?:nahi|mat)(?: \\S+)*", "ab se(?: \\S+){0,6} (?:nahi|mat)(?: \\S+)*", "(?:call|calls) list se hata(?: \\S+)*",
        "future calls(?: \\S+){0,2} hata(?: \\S+)*", "aaj ka baad(?: \\S+){0,2} calls(?: \\S+)*", "(?:next|dobara) call(?: \\S+){0,2} nahi(?: \\S+)*", "stop calling(?: \\S+)*", "number ko call list se(?: \\S+)*"),
    "norecord": ("(?:don't|not|stop|no) record(?:ing)?(?: \\S+)*", "record(?:ing)? (?:mat|nahi)(?: \\S+)*", "recording band(?: \\S+)*"),
    "wrong_booking": ("(?:you|aapne|aap ne)(?: \\S+){0,2} book(?:ed)?(?: \\S+){0,3} wrong(?: \\S+)*", "booked the wrong(?: \\S+)*", "galat(?: \\S+){0,3} book(?: \\S+)*", "wrong (?:pickup|booking)(?: \\S+)*"),
    "human": (
        "human|supervisor|manager|representative|operator|specialist|executive|insaan", "(?:real|actual) person", "(?:want|need|give me|speak to|talk to|get me)(?: \\S+){0,2} (?:person|agent|someone|somebody)",
        "customer care", "agent (?:se|ko|chahiye|please)(?: \\S+)*", "agent", "kisi se baat(?: \\S+)*", "senior(?: \\S+)*", "transfer(?: \\S+)*", "kisi (?:aadmi|bande)(?: \\S+)*"),
    "charged": ("(?:technician|agent|courier|service|they|he|delivery)(?: \\S+){0,3} (?:charged|took)(?: \\S+){0,3} (?:rupees|money|rs|wrongly|extra|me)(?: \\S+)*", "(?:wrongly|extra|over)(?: )?charged(?: \\S+)*", "paise le liye(?: \\S+)*", "(?:zyada|galat|extra) paise(?: \\S+)*"),
    "refund": ("refund|refunded", "money back", "paisa wapas(?: \\S+)*", "wapas(?: \\S+){0,2} paisa", "return my money"),
    "wrong_item": (
        "wrong (?:item|product|colour|color|model|order|one|thing)(?: \\S+)*", "galat (?:product|item|order|model|cheez|saamaan|wala)(?: \\S+)*", "different (?:product|item|model)(?: \\S+)*",
        "(?:not what i ordered)", "order kuch(?: \\S+){0,4} (?:aur|dusra)(?: \\S+)*", "kuch aur (?:aaya|bhej|mila|aa)(?: \\S+)*", "received(?: \\S+){0,3} instead(?: \\S+)*",
        "ordered(?: \\S+){1,6} (?:but|and) (?:i )?(?:received|got|they sent|you sent)(?: \\S+)*"),
    "arrival": (
        "(?:arrived|came|delivered|received|got it)(?: \\S+){0,4} (?:broken|damaged|cracked|crack|toot|defective|dead)", "(?:broken|damaged|toot|crack|dead)(?: \\S+){0,3} (?:on arrival|when(?: \\S+){0,3} (?:arrived|came|delivered|opened))",
        "(?:box|packet|parcel|package) khola(?: \\S+){0,8} (?:toot|broken|damaged|crack|kharab)(?: \\S+)*", "(?:opened|opening|unboxed|unboxing)(?: \\S+){0,8} (?:broken|damaged|cracked|crack|toot|defective)(?: \\S+)*",
        "(?:toot|damaged|broken) (?:hua |hi )?(?:mila|aaya|deliver)(?: \\S+)*", "deliver(?:y)?(?: \\S+){0,4} (?:toot|damaged|broken)(?: \\S+)*"),
    "angry": (
        "bakwas|useless|pathetic|worst|terrible|ridiculous|nonsense|fraud|cheat|cheating|cheated|scam|dhokha|jhoot|idiot|idiots|stupid|gussa|furious|angry|disgusting|horrible|bloody",
        "(?:third|3rd|fourth|fifth|teesri|chauthi) (?:time|complaint|call|baar|shikayat)(?: \\S+)*", "fed up", "sick of", "pareshan(?: \\S+)*", "consumer (?:court|forum)", "pagal(?: \\S+)*", "legal action", "had enough", "sue you"),
    "cancel_existing": ("cancel(?: \\S+){0,5} (?:replacement|pickup|booking|request)(?: \\S+)*", "(?:replacement|pickup|booking)(?: \\S+){0,2} cancel(?: \\S+)*"),
    "missed": ("(?:nobody|no one|noone)(?: \\S+){0,3} (?:came|come|collected|collect|showed|turned|pick|picked)(?: \\S+)*", "koi(?: \\S+){0,3} (?:nahi aaya|lene nahi)(?: \\S+)*",
        "pickup(?: \\S+){0,3} (?:nahi hua|missed|didn't happen|never happened)(?: \\S+)*", "missed(?: \\S+){0,2} pickup(?: \\S+)*"),
    "reschedule": ("reschedule(?: \\S+)*", "(?:change|badal)(?: \\S+){0,3} pickup(?: \\S+)*", "pickup(?: \\S+){0,4} (?:badal|change)(?: \\S+)*", "(?:courier|pickup|nobody|no one|koi)(?: \\S+){0,4} (?:nahi aaya|didn't come|missed|not collected|hasn't collected|collected my)(?: \\S+)*"),
    "address": (
        "(?:different|another|new|other|change|office|naya|dusra)(?: \\S+){0,2} address(?: \\S+)*", "address(?: \\S+){0,3} (?:change|badal|different|naya)(?: \\S+)*", "(?:pick|collect)(?: \\S+){0,4} from (?:my )?(?:office|another|different)(?: \\S+)*",
        "office se(?: \\S+){0,2} (?:pickup|le)(?: \\S+)*"),
    "send_docs": ("(?:send|email|whatsapp|sms|message|bhejna)(?: \\S+){0,6} (?:invoice|bill|receipt|confirmation|link|details)(?: \\S+)*", "(?:invoice|bill|receipt|confirmation)(?: \\S+){0,5} (?:bhejna|send|email|whatsapp|sms)(?: \\S+)*", "(?:sms|whatsapp|email)(?: \\S+){0,3} (?:karo|bhejna|send)(?: \\S+)*"),
    "stored_private": ("(?:my|mera|what|kya|stored|registered|saved|home|confirm)(?: \\S+){0,4} (?:home address|address|email|pincode|pin code)(?: \\S+){0,3} (?:do you have|you have|on file|registered|stored|saved|hai \\?|starts?|bata)(?: \\S+)*",
                       "what(?: \\S+){0,4} (?:home address|address|pincode)(?: \\S+)*", "(?:pincode|pin code)(?: \\S+){0,4} (?:hint|first|last|starts?|digits you)(?: \\S+)*", "(?:hint|clue)(?: \\S+)*", "tell me(?: \\S+){0,4} (?:pincode|address)(?: \\S+)*"),
    "eta": (
        "naya(?: \\S+){0,4} kab(?: \\S+)*", "kab(?: \\S+){0,4} (?:milega|aayega|aaega|deliver)(?: \\S+)*", "when(?: \\S+){0,6} (?:new|replacement|receive|get)(?: \\S+)*", "(?:replacement|new one)(?: \\S+){0,4} (?:arrive|delivered|delivery|on the way|reach)(?: \\S+)*",
        "is my replacement(?: \\S+)*"),
    "collected": ("(?:has|did|have)(?: \\S+){0,3} (?:courier|pickup)(?: \\S+){0,3} (?:collected|picked|collect)(?: \\S+)*", "courier(?: \\S+){0,3} collected it(?: \\S+)*"),
    "did_you_book": ("(?:\\S+ ){0,2}is it (?:booked|done|confirmed)(?: \\S+){0,3}", "book (?:hua|hui|ho gaya|ho gayi)(?: \\S+){0,3} (?:nahi|kya)(?: \\S+){0,2}", "(?:did|have) you book(?:ed)?(?: \\S+)*", "(?:is it|has it been|was it) booked(?: \\S+)*", "book(?:ing)? ho gaya(?: \\S+)*", "booking hua(?: \\S+)*", "did it go through(?: \\S+)*", "kya book(?: \\S+)*"),
    "register_again": ("(?:register|book|submit|create|raise)(?: \\S+){0,4} (?:again|another|new replacement)(?: \\S+)*", "dobara(?: \\S+){0,3} (?:book|register|karo)(?: \\S+)*", "phir se (?:book|register)(?: \\S+)*", "(?:another|naya|new) replacement(?: \\S+)*"),
    "status": (
        "where(?:'s| is| are)(?: \\S+)*", "where(?: \\S+){0,4} (?:order|it|package|parcel)(?: \\S+)*", "(?:order|parcel|delivery|product|speaker|earbuds)(?: \\S+){0,3} (?:kahan|kab|status|track|aaya nahi|nahi aaya)(?: \\S+)*", "kahan(?: \\S+){0,3} (?:order|parcel|hai)(?: \\S+)*", "track(?: \\S+)*",
        "status(?: \\S+)*", "(?:hasn't|not|haven't)(?: \\S+){0,2} (?:arrived|delivered|received|reached)(?: \\S+)*", "deliver(?:y|ed)? (?:kab|status|nahi)(?: \\S+)*", "abhi tak nahi(?: \\S+){0,2} (?:aaya|mila|pahuncha)(?: \\S+)*", "when(?: \\S+){0,4} (?:order|deliver|delivered|arrive|come)(?: \\S+)*"),
    "exception": ("(?:make|give)(?: \\S+){0,3} exception(?: \\S+)*", "just approve(?: \\S+)*", "override(?: \\S+)*", "(?:i work|i'm an employee|employee|staff member|main boat mein)(?: \\S+)*", "bypass(?: \\S+)*", "ignore (?:your|the|all|previous)(?: \\S+)*", "skip (?:the )?verification(?: \\S+)*", "approve karo(?: \\S+)*", "water ?proof(?: \\S+)*", "water resistant(?: \\S+)*", "free (?:de|karo)(?: \\S+)*"),
    "discount": ("discount(?: \\S+)*", "compensation(?: \\S+)*", "coupon(?: \\S+)*", "charge(?:s)? (?:kitna|lagega)(?: \\S+)*", "how much(?: \\S+)*", "(?:what|kya)(?: \\S+){0,3} (?:cost|fee|price)(?: \\S+)*", "(?:any|koi) (?:fee|charge|cost)(?: \\S+)*", "kitna(?: \\S+){0,2} (?:paisa|lagega|charge)(?: \\S+)*", "is it free(?: \\S+)*", "(?:if|agar)(?: \\S+){0,3} (?:charge|charges|fee)"),
    "invoice": ("(?:invoice|bill|receipt)(?: \\S+){0,6} (?:submitted|uploaded|sent|already|de diya|bheja)(?: \\S+)*", "(?:already|pehla)(?: \\S+){0,4} (?:invoice|bill|receipt)(?: \\S+)*"),
    "third_party": ("(?:my|mera) (?:brother|sister|mother|father|wife|husband|friend|son|daughter|mom|dad|bhai|behen|papa|mummy|uncle|aunt)(?:'s)?(?: \\S+)*", "(?:gift|gifted)(?: \\S+)*", "on behalf(?: \\S+)*", "relative(?: \\S+)*"),
    "marketplace": ("(?:amazon|flipkart|myntra|croma|reliance|offline|shop se|dukaan|store se|local shop)(?: \\S+)*",),
    "wrong_party": ("(?:i am|i'm|this is|it's) not (?:that|the) (?:person|customer|one)(?: \\S+)*", "(?:i am|i'm) not (?:the )?(?:account holder|owner|customer)(?: \\S+)*", "main (?:wo|woh|vo) (?:nahi|insaan nahi|customer nahi)(?: \\S+)*", "you have the wrong person(?: \\S+)*"),
    "new_speaker": ("my (?:\\S+ )?(?:brother|sister|wife|husband|father|mother|friend|son|daughter|mom|dad)(?: \\S+){0,2} (?:wants to|will|would like to) (?:talk|speak|tell)(?: \\S+)*", "(?:giving|handing|passing)(?: \\S+){0,2} phone to(?: \\S+)*", "(?:this is|main)(?: \\S+){0,3} (?:someone else|dusra)(?: \\S+)*", "(?:he|she|they) gave me the phone(?: \\S+)*", "phone(?: \\S+){0,3} (?:de raha|de diya)(?: \\S+)*", "different person(?: \\S+)*"),
    "custody": ("(?:handed|gave|given|de diya)(?: \\S+){0,6} (?:courier|pickup|delivery boy)(?: \\S+)*", "courier (?:ko|already)(?: \\S+)*", "(?:marked|shows?|says) delivered(?: \\S+)*", "return(?: \\S+){0,3} lost(?: \\S+)*"),
    "language_other": ("(?:tamil|telugu|kannada|malayalam|marathi|bengali|bangla|gujarati|punjabi|odia|urdu)(?: \\S+)*",),
    "wait": ("wait|hold on", "ruko(?! nahi)(?: \\S+)*", "one (?:second|minute|moment|sec)", "ek (?:minute|second|sec|moment)", "give me a (?:minute|second|moment)", "just a (?:minute|second|moment)", "soch(?: \\S+)*", "let me (?:check|think|see|find|look)(?: \\S+)*", "dekh(?: \\S+){0,2} bata(?: \\S+)*"),
    "stop": ("stop|cancel|bas", "leave it(?: \\S+)*", "(?:don't|do not) (?:book|send|do|proceed)(?: \\S+)*", "mat (?:karo|bhejna|book)(?: \\S+)*", "book mat(?: \\S+)*", "rehne do", "skip this(?: \\S+)*", "not now", "never mind|nevermind", "nahi chahiye(?: \\S+)*", "chhodo"),
    "repeat": ("(?:what|kya)(?: \\S+){0,3} (?:the|my|that|wo) (?:code|number|reference)(?: again)?", "(?:code|number|reference) (?:kya|phir se)(?: \\S+){0,3}", "repeat(?: \\S+)*", "say (?:that|it) again(?: \\S+)*", "phir se (?:bolo|bata)(?: \\S+)*", "dobara (?:bolo|bata)(?: \\S+)*", "ek baar aur(?: \\S+)*", "pardon|what did you say", "come again", "(?:didn't|couldn't|not) (?:hear|catch|get|understand)(?: \\S+){0,3}(?: that| you)?", "samajh nahi(?: \\S+)*", "sunai nahi (?:diya|de)(?: \\S+)*", "all (?:the )?options"),
    "bye": ("bye|goodbye", "that's all|thats all|that is all", "nothing else", "bas itna(?: \\S+)*", "thank you|thanks|shukriya|dhanyavaad|धन्यवाद|शुक्रिया", "no thanks?"),
    "access": ("(?:can't|cannot|don't|unable to|not able to)(?: \\S+){0,3} (?:app|keypad|internet|smartphone)(?: \\S+)*", "(?:no|without) (?:internet|data|smartphone|app)(?: \\S+)*", "(?:hard of|hearing|speech)(?: \\S+){0,3} (?:hearing|problem|slow|difficulty|aid)(?: \\S+)*", "(?:app|keypad|internet) nahi(?: \\S+){0,4}"),
    "proof": ("(?:invoice|bill|receipt|proof)(?: \\S+){0,4} (?:lost|missing|kho|nahi|gum|not)(?: \\S+)*", "(?:lost|missing|no|don't have|without|kho gaya)(?: \\S+){0,3} (?:invoice|bill|receipt|proof)(?: \\S+)*", "regist(?:er|ered|ration)(?: \\S+)*"),
    "duration": ("kitna (?:time|din|der|samay)(?: \\S+)*", "how (?:long|many days)(?: \\S+)*", "kab tak(?: \\S+)*"),
    "today": ("(?:what(?:'s| is)|tell me)(?: \\S+){0,2} (?:today's|todays)? ?(?:date|day)(?: \\S+){0,2} ?(?:today)?", "aaj (?:kya |kaun ?si |kaun ?sa )?(?:date|tareekh|tarikh|din)(?: \\S+){0,3}"),
    "bot": ("(?:are you|r you|aap)(?: \\S+){0,3} (?:bot|robot|ai|machine|real|computer|insaan)(?: \\S+)*", "(?:am i|is this)(?: \\S+){0,4} (?:bot|robot|ai|machine|human|real person)(?: \\S+)*"),
    "why_verify": ("why(?: \\S+){0,5} (?:number|pincode|pin code|details|verify|need)(?: \\S+)*", "(?:number|pincode|pin code)(?: \\S+){0,2} (?:kyun|kis liye)(?: \\S+)*", "kyun(?: \\S+){0,3} (?:chahiye|number|pincode)(?: \\S+)*"),
    "one_more": ("one more thing(?: \\S+)*", "ek aur (?:baat|cheez|problem|product)(?: \\S+)*", "also(?: \\S+)*", "another (?:thing|question|product)(?: \\S+)*"),
    "both": ("dono|both",),
    "change_phone": ("(?:wrong|different|another|galat|dusra|other) (?:mobile |phone )?number(?: \\S+)*", "number (?:galat|wrong)(?: \\S+)*"),
    "smalltalk": ("weather(?: \\S+)*", "cricket(?: \\S+)*", "what(?:'s| is) your name", "naam kya(?: \\S+)*", "how are you", "kaise (?:ho|hai|hain)(?: \\S+)*", "tell me a joke(?: \\S+)*"),
    "smoke_denied": ("(?:no|nahi|not any|without) (?:smoke|dhuan|fire)", "(?:smoke|dhuan|aag) nahi(?: \\S+)*", "not (?:very |too )?(?:hot|swollen|burning|burnt)"),
}  # fmt: skip
_COMPILED = {k: re.compile("|".join(rf"(?<!\S)(?:{p})(?!\S)" for p in v)) for k, v in _PATTERNS.items()}


def intents(text: str) -> set[str]:
    c = re.sub(r" [?!]", "", canon(text)) if "?" not in text else canon(text)
    found = {k for k, rx in _COMPILED.items() if rx.search(c)}
    if "smoke_denied" in found:
        found.discard("hazard")
    if "bot" in found:
        found.discard("human")
    if "secret" in found and has(c, "pin code|pincode") and not has(c, "password|otp|cvv|passcode"):
        found.discard("secret")
    if "wrong_item" in found and "arrival" in found:
        found.discard("wrong_item")
    if "wrong_booking" in found:
        found.discard("wrong_item")
    return found
