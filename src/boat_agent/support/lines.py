"""Every sentence this flow can speak. Nothing a model writes is ever spoken. Lines marked with evidence need a verified event."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

LANGS = ("en", "hi", "hinglish")
DATA = Path(__file__).parent / "data"


def tri(en: str, hi: str, hx: str) -> dict[str, str]:
    return {"en": en, "hi": hi, "hinglish": hx}


BANK: dict[str, dict[str, str]] = json.loads((DATA / "speech.json").read_text(encoding="utf-8"))
ERRORS: dict[str, dict[str, str]] = json.loads((DATA / "errors.json").read_text(encoding="utf-8"))
REASONS = {r[0]: tri(*r[1:]) for r in (x.split("|") for x in (DATA / "reasons.txt").read_text(encoding="utf-8").splitlines())}
# Honest topic-level reasons for complaints with no exact reviewed case. Pending review by a bilingual speaker.
REASONS |= {
    "T-payment": tri("your payment problem", "भुगतान की दिक्कत", "payment ki problem"), "T-order_status": tri("the delay in your order", "ऑर्डर में देरी", "order mein delay"),
    "T-delivery_dispute": tri("the parcel you did not receive", "पार्सल न मिलने", "parcel na milne"), "T-refund": tri("your pending refund", "पैसे वापस मिलने में देरी", "pending refund"),
    "T-contents": tri("the missing items in your parcel", "पार्सल में सामान कम होने", "parcel mein saamaan missing hone"), "T-wrong_item": tri("the wrong item you received", "गलत सामान मिलने", "wrong item milne"),
    "T-damaged": tri("the item that arrived damaged", "टूटा हुआ सामान मिलने", "damaged item milne"), "T-fault": tri("the fault in your product", "सामान में खराबी", "product mein fault"),
    "T-cancel": tri("your cancellation request", "ऑर्डर रद्द करने की अर्जी", "cancellation request"), "T-exchange": tri("your exchange request", "सामान बदलने की अर्जी", "exchange request"),
    "T-pickup": tri("the problem with your return pickup", "वापसी का सामान न लिए जाने", "return pickup ki problem"), "T-warranty": tri("your warranty claim", "वारंटी के दावे", "warranty claim"),
    "T-product_help": tri("the help you need with your product", "सामान इस्तेमाल करने में मदद", "product help"), "T-privacy": tri("your account security concern", "खाते की सुरक्षा की चिंता", "account security ki chinta"),
}  # fmt: skip

OWN: dict[str, dict[str, str]] = {
    "greet_open": tri("What went wrong with your order or product?", "आपके ऑर्डर या सामान में क्या दिक्कत आई है?", "Aapke order ya product mein kya problem aayi hai?"),
    "noted": tri("Thanks, I've noted that. What is still unresolved for you?", "जी, यह दर्ज कर लिया। अब क्या हल होना बाकी है?", "Ji, ye note kar liya. Ab kya solve hona baaki hai?"),
    "noted2": tri("I have that too. What would you like as the outcome?", "यह भी दर्ज है। आप क्या समाधान चाहते हैं?", "Ye bhi note hai. Aap kya solution chahte hain?"),
    "noted3": tri("Understood. I'm keeping these details together.", "जी, समझ गई। ये सब बातें साथ रख रही हूँ।", "Ji, samajh gayi. Ye saari details saath rakh rahi hoon."),
    "help_first": tri("I'll try to help first. What went wrong?", "पहले मैं मदद की कोशिश करती हूँ। क्या दिक्कत आई है?", "Pehle main help karti hoon. Kya problem aayi hai?"),
    "ask_reason": tri("What issue should I pass on to the team?", "टीम को कौन सी समस्या बताऊँ?", "Team ko kaunsi problem bataun?"),
    "ask_phone": tri("Which mobile number should the team use for your case?", "टीम आपकी शिकायत के लिए कौन सा मोबाइल नंबर इस्तेमाल करे?", "Team aapke case ke liye kaunsa mobile number use kare?"),
    "one_try": tri("Let me try once more before passing it on. What one thing would put this right for you?", "आगे भेजने से पहले एक बार और कोशिश करती हूँ। कौन सी एक बात होने से आपका काम बन जाएगा?", "Aage bhejne se pehle ek baar aur try karti hoon. Kaunsi ek cheez hone se aapka kaam ban jayega?"),
    "solved": tri("I'm glad that's sorted. Is there anything else you need?", "अच्छा हुआ कि बात बन गई। और कुछ मदद चाहिए?", "Achha hua ki solve ho gaya. Aur kuch help chahiye?"),
    "keep_here": tri("Of course. I won't send it on. Let's sort it out here.", "जी, आगे नहीं भेजूँगी। यहीं देखते हैं।", "Ji, aage nahi bhejungi. Yahin dekhte hain."),
    "hold": tri("Okay, I won't cancel anything.", "जी, मैं कुछ भी रद्द नहीं करूँगी।", "Ji, main kuch bhi cancel nahi karungi."),
    "corrected": tri("Thanks for correcting me. I'll use the new detail.", "बताने के लिए धन्यवाद। अब सही जानकारी ही रखूँगी।", "Correct karne ke liye thanks. Ab nayi detail hi use karungi."),
    "boundary": tri("I hear you're upset, and I want to help. Please let's keep it respectful. What is still unresolved?", "आप परेशान हैं, मैं मदद करना चाहती हूँ। कृपया सम्मान से बात करें। अब क्या बाकी है?", "Aap pareshan hain, main help karna chahti hoon. Please respectfully baat karein. Abhi kya baaki hai?"),
    "boundary2": tri("I'm still here to help. What should we settle first?", "मैं मदद के लिए यहीं हूँ। पहले किस बात का हल चाहिए?", "Main help ke liye yahin hoon. Pehle kya solve karein?"),
    "bot": tri("I'm boAt's automated assistant, not a person. I'll help where I can.", "मैं बोट की स्वचालित सहायक हूँ, इंसान नहीं। जितना हो सके मदद करूँगी।", "Main boAt ki automated assistant hoon, insaan nahi. Jitna ho sake help karungi."),
    "lang_ok": tri("Sure, in English. Please go on.", "जी, हिंदी में बात करते हैं। आप बताइए।", "Ji, Hinglish mein baat karte hain. Aap batayein."),
    "safety": tri("Stop using and charging it, and move away from it. If there is smoke or fire, get out and call one one two.", "इसका इस्तेमाल और चार्जिंग तुरंत बंद करें और इससे दूर रहें। धुआँ या आग हो तो बाहर निकलकर एक एक दो पर फ़ोन करें।", "Ise use aur charge karna turant band karein aur isse door rahein. Dhuaan ya aag ho toh bahar niklein aur one one two par call karein."),
    "cancel_which": tri("Before any change, which order is it, and has it shipped?", "कुछ बदलने से पहले बताइए, कौन सा ऑर्डर है और क्या वह भेजा जा चुका है?", "Kuch change karne se pehle bataiye, kaunsa order hai aur kya wo ship ho chuka hai?"),
    "cancel_pickup": tri("Only the pickup, and your order stays. Has the courier already taken the item?", "सिर्फ़ पिकअप, आपका ऑर्डर बना रहेगा। क्या कूरियर सामान ले जा चुका है?", "Sirf pickup, aapka order rahega. Kya courier item le ja chuka hai?"),
}  # fmt: skip
# One focused first question for each topic, then one different useful step. Neither states an outcome.
STEP: dict[str, list[dict[str, str]]] = {
    "payment": [tri("Please don't pay again yet. When was the payment made, and by which method?", "अभी दोबारा भुगतान मत कीजिए। पैसे कब और किस तरीके से दिए थे?", "Abhi dobara pay mat kijiye. Payment kab aur kis method se kiya tha?"), tri("Keep the payment reference ready. Do you see one order, two orders or none?", "भुगतान का संदर्भ नंबर पास रखें। ऐप में एक ऑर्डर दिखता है, दो या कोई नहीं?", "Payment reference paas rakhiye. App mein ek order dikhta hai, do ya koi nahi?")],
    "order_status": [tri("I'm sorry for the delay. What was the last tracking update you saw?", "देरी के लिए माफ़ कीजिए। ट्रैकिंग में आखिरी बार क्या दिखा था?", "Delay ke liye sorry. Tracking mein last update kya tha?"), tri("Without a courier update I can't promise a date. Which item is it?", "कूरियर की जानकारी के बिना तारीख का वादा नहीं कर सकती। कौन सा सामान है?", "Courier update ke bina date promise nahi kar sakti. Kaunsa item hai?")],
    "delivery_dispute": [tri("I'm sorry. Could anyone at your address have taken it, and when did the status change?", "माफ़ कीजिए। क्या पते पर किसी और ने लिया हो सकता है, और स्थिति कब बदली?", "Sorry. Kya address pe kisi aur ne liya ho sakta hai, aur status kab badla?"), tri("The delivered status alone doesn't settle it. When did you first report this?", "सिर्फ़ पहुँचा दिखने से बात तय नहीं होती। आपने पहली बार कब बताया था?", "Sirf delivered status se baat final nahi hoti. Aapne pehli baar kab report kiya tha?")],
    "refund": [tri("I'm sorry you're still waiting. Did you get a refund reference, or only a cancellation message?", "इतना इंतज़ार करना पड़ा, माफ़ कीजिए। रिफ़ंड का नंबर मिला था या सिर्फ़ रद्द होने का संदेश?", "Itna wait karna pada, sorry. Refund ka reference mila tha ya sirf cancellation ka message?"), tri("A started refund and money in the bank are two different things. What does your last message say?", "पैसे भेजना शुरू होना और बैंक में आना अलग बातें हैं। आखिरी संदेश में क्या लिखा है?", "Refund start hona aur bank mein aana alag baat hai. Last message mein kya likha hai?")],
    "contents": [tri("I'm sorry. What exactly was missing, and do you have photos of the box?", "माफ़ कीजिए। ठीक-ठीक क्या नहीं मिला, और क्या डिब्बे की तस्वीरें हैं?", "Sorry. Exactly kya missing tha, aur kya box ki photos hain?"), tri("Please keep all the packaging. When did you first report it?", "पूरा डिब्बा और पैकिंग संभालकर रखें। पहली बार कब बताया था?", "Poori packing sambhal kar rakhiye. Pehli baar kab report kiya tha?")],
    "wrong_item": [tri("I'm sorry. What did you order, and what is printed on the box you got?", "माफ़ कीजिए। आपने क्या मँगाया था, और मिले हुए डिब्बे पर क्या लिखा है?", "Sorry. Aapne kya order kiya tha, aur jo box mila us pe kya likha hai?"), tri("Please keep the shipping label. Would you like the right item or your money back?", "पार्सल का लेबल संभालकर रखें। आपको सही सामान चाहिए या पैसे वापस?", "Shipping label sambhal kar rakhiye. Aapko sahi item chahiye ya refund?")],
    "damaged": [tri("I'm sorry it reached you like that. When did it arrive, and when did you first tell us?", "ऐसी हालत में मिला, माफ़ कीजिए। कब पहुँचा और आपने पहली बार कब बताया?", "Aise haal mein mila, sorry. Kab pahuncha aur aapne pehli baar kab bataya?"), tri("Please keep the box and photos. What part is damaged?", "डिब्बा और तस्वीरें रखें। कौन सा हिस्सा टूटा है?", "Box aur photos rakhiye. Kaunsa part damaged hai?")],
    "fault": [tri("I'm sorry about that. What is the full model name, and does it happen with every phone?", "इसके लिए माफ़ कीजिए। पूरा मॉडल नाम क्या है, और क्या हर फ़ोन पर ऐसा होता है?", "Iske liye sorry. Full model name kya hai, aur kya har phone pe aisa hota hai?"), tri("What have you already tried, so we don't repeat it?", "आप पहले क्या-क्या कर चुके हैं, ताकि वही दोबारा न हो?", "Aap pehle kya try kar chuke hain, taaki wahi repeat na ho?")],
    "cancel": [OWN["cancel_which"], tri("I can't confirm a cancellation until the record shows it. What does the app show now?", "रिकॉर्ड में दिखे बिना रद्द होने की पुष्टि नहीं कर सकती। ऐप में अभी क्या लिखा है?", "Record mein dikhe bina cancellation confirm nahi kar sakti. App mein abhi kya likha hai?")],
    "exchange": [tri("What would you like to change it to, and has the item been picked up?", "किससे बदलना है, और क्या सामान लिया जा चुका है?", "Kis se exchange karna hai, aur kya item pick ho chuka hai?"), tri("Your current order stays as it is until you confirm. Which model or colour do you want?", "आपकी मंज़ूरी तक मौजूदा ऑर्डर वैसा ही रहेगा। कौन सा मॉडल या रंग चाहिए?", "Aapke confirm karne tak current order waisa hi rahega. Kaunsa model ya colour chahiye?")],
    "pickup": [tri("I'm sorry. Is the item still with you, or has a courier taken it?", "माफ़ कीजिए। सामान आपके पास है या कूरियर ले गया?", "Sorry. Item aapke paas hai ya courier le gaya?"), tri("Let's trace that before booking again. What day was it?", "दोबारा बुलाने से पहले उसी का पता लगाते हैं। किस दिन की बात है?", "Dobara book karne se pehle usi ka pata karte hain. Kis din ki baat hai?")],
    "warranty": [tri("What does the message about your claim say, and when did you first submit it?", "दावे के बारे में संदेश में क्या लिखा है, और पहली बार कब भेजा था?", "Claim ke message mein kya likha hai, aur pehli baar kab submit kiya tha?"), tri("Your first submission date matters. Do you have the bill and that receipt?", "पहली बार भेजने की तारीख ज़रूरी है। क्या बिल और वह रसीद है?", "Pehli submission ki date important hai. Kya bill aur wo receipt hai?")],
    "product_help": [tri("What is the full model name on the box? Similar names have different steps.", "डिब्बे पर पूरा मॉडल नाम क्या है? मिलते-जुलते नामों के कदम अलग होते हैं।", "Box pe full model name kya hai? Milte julte naamon ke steps alag hote hain."), tri("Please don't reset it until we're sure of the model. What happens when you try?", "मॉडल पक्का होने तक रीसेट न करें। कोशिश करने पर क्या होता है?", "Model confirm hone tak reset mat kijiye. Try karne pe kya hota hai?")],
    "privacy": [tri("Please don't share any code, PIN or password, and don't pay anyone. What were you trying to do?", "कोई कोड, पिन या पासवर्ड न बताएँ और किसी को पैसे न दें। आप क्या करना चाह रहे थे?", "Koi code, PIN ya password mat batayein aur kisi ko pay mat kijiye. Aap kya karna chah rahe the?"), tri("Please use only the official boAt site or app for this.", "इसके लिए सिर्फ़ बोट की आधिकारिक साइट या ऐप इस्तेमाल करें।", "Iske liye sirf boAt ki official site ya app use kijiye.")],
}  # fmt: skip
EVIDENCE = {"cancel_confirmed", "refund_initiated", "refund_credited", "refund_failed", "pickup_booked", "pickup_collected", "ticket_created", "callback_booked", "replacement_approved", "label_only", "proof_received"}
_RAW = re.compile(r"[<>{}\[\]`_|\\]|https?:|Traceback|Exception|Error:|\d{5,}|\bnull\b|\bundefined\b|\bplayback\b")


def announcement(code: str, lang: str, female: bool = False) -> str:
    r = REASONS[code][lang]
    s = {"en": f"I am transferring the call summary to our support team about {r}.", "hi": f"{r} के बारे में आपकी बात सहायता टीम को भेज रहा हूँ।", "hinglish": f"{r} ke baare mein main aapki request support team ko transfer kar raha hoon."}[lang]
    return s.replace("रहा हूँ", "रही हूँ").replace("raha hoon", "rahi hoon") if female else s


def speakable(text: Any) -> bool:
    """Last check on a reviewed line before synthesis. It never makes raw text acceptable."""
    return type(text) is str and bool(text.strip()) and not _RAW.search(text)


def line(key: str, lang: str, verified: frozenset[str] = frozenset()) -> str:
    """Look up a reviewed line. A success line without its verified event falls back to 'not confirmed'."""
    lang = lang if lang in LANGS else "en"
    if key in EVIDENCE and key not in verified or key.startswith("handoff_"):
        return ERRORS["llm_unverified_claim"][lang]
    if key in OWN:
        return OWN[key][lang]
    if key.startswith("step:"):
        _, topic, n = key.split(":")
        return STEP[topic][int(n)][lang] if topic in STEP else OWN["greet_open"][lang]
    return BANK[key][lang] if key in BANK else ERRORS["fallback"][lang]


def error_line(event: str, lang: str, *, unresolved: str | None = None, repeated: bool = False) -> tuple[str, str]:
    """(action, sentence) for a failure. An unfinished write always comes first. Raw detail is never an input."""
    lang = lang if lang in LANGS else "en"
    if unresolved:
        event = f"{unresolved}_unknown" if f"{unresolved}_unknown" in ERRORS else "write_unknown"
    row = ERRORS.get(event) or ERRORS["fallback"]
    if row["action"] == "listen":
        return "listen", ""
    if row["action"] == "recording":
        return "recording", ""
    if repeated and not unresolved and row["action"] in ("read_once", "backoff", "discard", "clarify", "repair_audio", "reprompt"):
        return "offer_alternative", BANK["repeat_failure"][lang]
    return row["action"], row[lang]
