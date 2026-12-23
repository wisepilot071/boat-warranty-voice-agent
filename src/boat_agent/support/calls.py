"""One support call: interpret the caller, decide, pick a reviewed sentence. The model only proposes labels."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from .. import entities, understand
from . import lines
from .handoff import FINAL_PLAYING, HELPING, SUBMITTING, Desk
from .router import Proposal, Router, clean

SAFETY = re.compile(r"smoke|fire|spark|burn(?:t|ed|ing)?\b|swollen|swell|bulg|puffed|explod|electric shock|overheat|धुआँ|धुआं|आग\b|चिंगारी|फूल|जल (?:गया|रहा|गई)|जलने|करंट|dhua|\baag\b|chingari|phool|jal (?:gaya|raha|gayi)|jalne|current laga", re.I)
NOT_SAFETY = re.compile(r"fire (?:boltt|tv)|(?:no|without) (?:smoke|fire)|धुआँ नहीं|dhuaan nahi", re.I)
PERSON = r"(?:agent|manager|human|person|people|supervisor|executive|representative|staff|senior|officer|boss|anyone|insaan|insan|aadmi|banda|colleague|team lead|transfer|एजेंट|मैनेजर|इंसान|आदमी|अधिकारी|कर्मचारी|सुपरवाइज़र|साहब|ट्रांसफर|व्यक्ति|किसी और|kisi aur|आगे|aage)"
NEG = r"(?:do not|don t|not|no|never|forget|leave|skip|without|nahi|nahin|mat|chhodo|chodo|rehne do|नहीं|मत|छोड़िए|छोड़ो|रहने दीजिए|रहने दो)"
NO_PERSON = re.compile(rf"\b(?:do not|no|never|forget|leave|skip|without)\b(?: \S+){{0,5}} {PERSON}\b|{PERSON}(?: \S+){{0,4}} {NEG}(?!\S)|^{NEG}(?: \S+){{0,3}} {PERSON}", re.I)
SAID = re.compile(rf"\b(?:the|your|a|store) {PERSON}(?: \S+){{0,2}} (?:said|told|promised|called|sold)|{PERSON} (?:ne|ने|wale ne|वाले ने) ", re.I)
SOLVED = re.compile(r"\b(?:i )?found (?:it|them)\b|\bit(?: is| s)? (?:works?|working|fixed|solved|sorted)(?: now)?\b|(?:problem|issue) (?:is )?(?:solved|sorted)|मिल गया(?: है)?$|ठीक हो गया|हल हो गया|(?:mil|theek ho|solve ho) gay[ai](?: hai)?$", re.I)
NOT_SOLVED = re.compile(r"\b(?:not|never|no|nahi|nahin|isn t|says?|bola|kaha)\b|नहीं|कहा|बोला", re.I)
NOCANCEL = re.compile(r"(?:do not|never|not|no)(?: \S+){0,4} cancel|cancel(?: \S+){0,2} (?:mat|nahi)|(?:रद्द|कैंसल)(?: \S+){0,2} (?:मत|नहीं|न)(?!\S)|(?:leave|keep) (?:my|the)(?: \S+){0,3} (?:order|as it is)|(?:order|ऑर्डर)(?: \S+){0,3} (?:rehne|रहने)", re.I)


def language_of(text: str) -> str | None:
    return "hi" if len(re.findall(r"[\u0900-\u097f]", text)) >= 3 else None


@dataclass(frozen=True)
class Reading:
    acts: frozenset[str]
    topic: str
    case: str | None
    lang: str | None
    wanted: str | None
    leaning: frozenset[str] = frozenset()
    topic_sure: bool = True


def named_language(text: str) -> str | None:
    """The language a caller asks for, including 'English nahi, Hindi mein'. Only used once a language request is clear."""
    c = clean(text)
    hits = [(m.start(), "en" if re.match(r"eng|angre|अंग्रे|इंग्लि", m[0]) else "hinglish" if re.match(r"hingl|हिंग्लि", m[0]) else "hi") for m in re.finditer(r"english|angrezi|angreji|अंग्रेज़ी|अंग्रेजी|इंग्लिश|hinglish|हिंग्लिश|hindi|हिंदी|हिन्दी", c)]
    left = [x for p, x in hits if not re.match(r"\S+(?: mein| में)? (?:nahi|nahin|nai|mat|नहीं|मत)(?!\S)", c[p:]) and not re.search(r"(?:not|no|do not \S+)(?: in)? $", c[:p])]
    if "hinglish" in left or {"en", "hi"} <= set(left) or left and re.search(r"\bmix|mila|मिला|\bhalf\b|dono|दोनों|\bboth\b", c):
        return "hinglish"
    return left[-1] if left else None


def read_rules(text: str) -> Reading:
    """The rules this project had before training. Kept as the baseline and as the rollback."""
    i = understand.intents(text)
    acts = {a for a, b in (("human_request", "human"), ("bot_question", "bot"), ("abuse", "angry")) if b in i}
    f = understand.fault(text)
    topic = "refund" if "refund" in i else "wrong_item" if "wrong_item" in i else "damaged" if "arrival" in i else "safety" if "hazard" in i else "order_status" if "status" in i else "fault" if f.candidates or f.vague else "none"
    c = clean(text)
    if "cancel" in c or "रद्द" in c or "कैंसल" in c:
        acts.add("hold" if NOCANCEL.search(c) else "cancel_order")
    hx = bool(re.search(r"\b(?:hai|nahi|kya|mera|mujhe|kar|ko|se|ho|raha|gaya)\b", c))
    return Reading(frozenset(acts), topic, None, language_of(text) or ("hinglish" if hx else "en"), None)


def read_router(router: Router, text: str) -> Reading:
    p = router.propose(text)
    return Reading(p.acts, p.topic, p.case, language_of(text) or p.lang, (named_language(text) or p.lang_wanted) if "lang_request" in p.acts else None, p.leaning, p.scores["topic"] >= 0.93)


def read_guarded(router: Router, text: str) -> Reading:
    """Router proposal with application rules on top for the few meanings where a mistake is costly."""
    p: Proposal = router.propose(text)
    c, acts, topic = clean(text), set(p.acts), p.topic
    if SAFETY.search(text) and not NOT_SAFETY.search(text):
        topic = "safety"
    elif topic == "safety" and p.scores["topic"] < 0.6:
        topic = "none"
    if NO_PERSON.search(c) and "withdraw" in p.acts | p.leaning:  # the wording and the model must agree
        acts.discard("human_request")
        acts.add("withdraw")
    elif "withdraw" in acts and ("refuse_help" in acts or p.scores["withdraw"] < 0.6):
        acts.discard("withdraw")  # "this is not helping" turns down the help, not the transfer
        if SAID.search(c):
            acts.discard("human_request")
    elif SAID.search(c):
        acts -= {"human_request", "withdraw"}
    elif "human_request" in acts:
        acts.discard("withdraw")
    pickup = re.search(r"pickup|पिकअप|collection", c)
    if NOCANCEL.search(c):
        acts -= {"cancel_order"} if not pickup else {"cancel_order", "cancel_pickup"}
        acts.add("hold")
    elif re.search(r"cancel|रद्द|कैंसल", c) and acts & {"cancel_order", "cancel_pickup", "hold"}:
        acts -= {"cancel_order", "cancel_pickup", "hold"}
        acts.add("cancel_pickup" if pickup else "cancel_order")
    elif re.search(r"(?:order|ऑर्डर)(?: \S+){0,2} (?:rok|रोक)(?!\S)|(?:stop|call off)(?: \S+){0,2} order", c):
        acts -= {"hold"}
        acts.add("cancel_order")
        topic = "cancel" if topic == "none" else topic
    elif "hold" in acts:
        acts -= {"cancel_order", "cancel_pickup"}
    if topic == "none" and "cancel_pickup" in acts:
        topic = "pickup"
    return Reading(frozenset(acts), topic, p.case, language_of(text) or p.lang, (named_language(text) or p.lang_wanted) if "lang_request" in p.acts else None, p.leaning, p.scores["topic"] >= 0.93)


@dataclass
class Memory:
    lang: str = "en"
    pinned: str | None = None
    topic: str = "none"
    case: str | None = None
    steps: dict[str, int] = field(default_factory=dict)
    notes: int = 0
    boundaries: int = 0
    facts: list[str] = field(default_factory=list)
    phone: str = ""
    wants_person: bool = False


@dataclass(frozen=True)
class Turn:
    action: str
    say: str
    key: str = ""
    lang: str = "en"


class SupportCall:
    """Feed it finished caller sentences. It returns at most one reviewed line, or nothing when the desk is speaking."""

    def __init__(self, call_id: str, desk: Desk, read: Callable[[str], Reading], lang: str = "en") -> None:
        old = desk.store.recall(call_id)  # a reconnect or restart keeps everything already said
        self.id, self.desk, self.read, self.m = call_id, desk, read, Memory(**old) if old else Memory(lang)

    def _say(self, action: str, key: str) -> Turn:
        text = lines.line(key, self.m.lang)
        if not lines.speakable(text):
            text = lines.ERRORS["fallback"][self.m.lang]
        return Turn(action, text, key, self.m.lang)

    def _step(self) -> str:
        t = self.m.topic
        n = self.m.steps.get(t, 0)
        self.m.steps[t] = n + 1
        if t in lines.STEP and n < len(lines.STEP[t]):
            return f"step:{t}:{n}"
        self.m.notes += 1
        return ("noted", "noted2", "noted3")[min(self.m.notes, 3) - 1]

    def error(self, event: str, *, unresolved: str | None = None, repeated: bool = False) -> Turn:
        action, text = lines.error_line(event, self.m.lang, unresolved=unresolved, repeated=repeated)
        return Turn(action, text, event, self.m.lang)

    def _language(self, r: Reading) -> bool:
        if r.wanted in lines.LANGS:
            self.m.lang = self.m.pinned = str(r.wanted)
            return True
        if self.m.pinned is None and r.lang in lines.LANGS:
            self.m.lang = str(r.lang)
        return False

    def hear(self, text: str) -> Turn:
        t = self._hear(text)
        self.desk.store.remember(self.id, asdict(self.m))
        return t

    def _hear(self, text: str) -> Turn:
        r = self.read(text)
        number = entities.phone(text)
        if len(number.value) == 10 and not number.ambiguous:
            self.m.phone = number.value
        m = self.m
        h = self.desk.get(self.id)
        if h.state not in (HELPING, SUBMITTING, FINAL_PLAYING):
            return Turn("silent", "", "", m.lang)
        if r.topic == "safety":
            self._language(r)
            m.topic = "safety"
            if h.state == FINAL_PLAYING:
                self.desk.interrupted(self.id, withdraw=True, reason=None, lang=m.lang)
            return self._say("safety", "safety")
        asked_lang = self._language(r)
        # The first real problem stays the reason. Only a correction, or a clear new problem on its own, replaces it.
        aside = bool(r.acts & {"human_request", "refuse_help", "abuse", "withdraw", "lang_request", "bot_question"})
        replace = m.topic == "none" or "correction" in r.acts or h.state == FINAL_PLAYING or r.topic_sure and not aside
        if r.topic not in ("none", m.topic) and replace:
            m.topic, m.case = r.topic, r.case
        elif r.case and m.case is None:
            m.case = r.case
        reason = m.case or (f"T-{m.topic}" if m.topic not in ("none", "safety") else None)
        if h.state == FINAL_PLAYING:
            out = self.desk.interrupted(self.id, withdraw="withdraw" in r.acts, reason=reason if r.topic != "none" else None, lang=m.lang)
            return self._say("keep", "keep_here") if out == "withdrawn" else self.error("case_not_confirmed") if out == "not_confirmed" else Turn("final", "", "", m.lang)
        if "withdraw" in r.acts:
            self.desk.withdraw(self.id)
            m.wants_person = False
            return self._say("keep", "keep_here")
        # Once a person was asked for, turning down more help is the same request again.
        need_phone = getattr(self.desk.cases, "needs_phone", False) and not m.phone
        again = m.wants_person and bool(m.phone) or (h.attempts > 0 or h.asked_reason or h.state == SUBMITTING) and "refuse_help" in (r.acts | r.leaning)
        if "human_request" in r.acts or again:
            insists = again or "refuse_help" in (r.acts | r.leaning) or h.attempts > 0 and "human_request" in r.acts
            if insists and need_phone and not m.wants_person and (reason or h.asked_reason):
                m.wants_person = True
                return self._say("ask_phone", "ask_phone")
            m.wants_person = False
            facts = {"topic": m.topic, "phone": m.phone, "remedy": "support team contact", "turns_heard": len(m.facts) + 1}
            out = self.desk.request(self.id, reason=reason, lang=m.lang, insists=insists, facts=facts)
            if out == "try_help":
                fresh = m.topic in lines.STEP and m.steps.get(m.topic, 0) < len(lines.STEP[m.topic])
                return self._say("help", self._step() if fresh else "one_try" if m.topic in lines.STEP else "help_first")
            if out == "ask_reason":
                return self._say("ask_reason", "ask_reason")
            if out == "not_confirmed":
                return self.error("case_not_confirmed")
            return Turn("submit", "", "", m.lang)
        m.facts.append(m.topic)
        if h.asked_reason and h.attempts >= 0 and m.topic != "none" and r.topic != "none":  # the reason was the missing piece
            self.desk.request(self.id, reason=reason, lang=m.lang, insists=True, facts={"topic": m.topic})
            return Turn("submit", "", "", m.lang)
        if SOLVED.search(clean(text)) and not NOT_SOLVED.search(clean(text)):
            m.topic, m.case = "none", None
            return self._say("help", "solved")
        if "bot_question" in r.acts:
            return self._say("help", "bot")
        if "hold" in r.acts and "cancel_pickup" not in r.acts:
            return self._say("hold", "hold")
        if "correction" in r.acts:
            return self._say("help", "corrected")
        if "cancel_pickup" in r.acts:
            m.topic = "pickup"
            return self._say("help", "cancel_pickup")
        if "cancel_order" in r.acts:
            m.topic = "cancel" if m.topic == "none" else m.topic
            return self._say("help", "cancel_which")
        if "abuse" in r.acts:
            m.boundaries += 1
            if m.boundaries <= 2:
                return self._say("help", "boundary" if m.boundaries == 1 else "boundary2")
        if asked_lang and r.topic == "none":
            return self._say("help", "lang_ok")
        return self._say("help", self._step() if m.topic in lines.STEP else "greet_open" if not m.notes else self._step())
