"""Script-independent normalisation of English, Hindi and Hinglish transcripts.

Speech-to-text may return the same Hindi word in Devanagari or Roman letters, with several
spellings. Everything downstream matches on one canonical lower-case Roman form.
"""

from __future__ import annotations

import re
import unicodedata

_GROUPS: dict[str, str] = {
    "sahi": "sahi sahee sahii सही",
    "haan": "haan haa han haanji hanji हाँ हां हा जीहाँ हाँजी हांजी",
    "ji": "ji jee जी",
    "nahi": "nahi nahin nahii nai nhi naheen nahee नहीं नही नहि",
    "mat": "mat मत",
    "na": "naa ना न",
    "aur": "aur और",
    "ya": "ya या",
    "lekin": "lekin लेकिन मगर magar par पर",
    "ruko": "ruko rukiye rukiya ruk rukna रुको रुकिए रुकिये रुक रुकना",
    "bas": "bas बस",
    "arre": "arre arey अरे",
    "kal": "kal कल",
    "parson": "parson parso परसों परसो",
    "aaj": "aaj aj आज",
    "subah": "subah subeh सुबह",
    "dopahar": "dopahar dopaher दोपहर",
    "shaam": "shaam sham शाम",
    "raat": "raat रात",
    "awaaz": "awaaz awaz avaaz avaz aawaz aawaaz आवाज़ आवाज आवाज़",
    "sound": "sound साउंड",
    "charge": "charge charj चार्ज",
    "charging": "charging चार्जिंग",
    "charger": "charger चार्जर",
    "battery": "battery batteri बैटरी बैट्री",
    "bluetooth": "bluetooth blutooth blue-tooth ब्लूटूथ",
    "connect": "connect konnect कनेक्ट",
    "connection": "connection कनेक्शन",
    "pair": "pair पेयर",
    "book": "book buk बुक",
    "booking": "booking बुकिंग",
    "confirm": "confirm कन्फर्म कंफर्म",
    "karo": "karo kardo kariye kijiye karna kar करो कर करिए करिये कीजिए कीजिये करना",
    "do": "dijiye dijie दो दीजिए दीजिये",
    "de": "de dena दे देना",
    "raha": "raha rahi rahe rha rhi rhe रहा रही रहे",
    "hai": "hai hain he hei है हैं",
    "ho": "ho हो",
    "hota": "hota hoti hote होता होती होते",
    "ho gaya": "hogaya hogayi",
    "gaya": "gaya gayi gaye gayaa गया गयी गई गए गये",
    "gir": "gir gira giri गिर गिरा गिरी",
    "toot": "toot tuta toota tooti tuti toote टूट टूटा टूटी टूटे",
    "crack": "crack cracked क्रैक",
    "paani": "paani pani पानी",
    "baarish": "baarish barish baarich बारिश",
    "bheeg": "bheeg bhig bheega bheegne bhigne bheegi bhiga भीग भीगा भीगने भीगी",
    "kharab": "kharab kharaab खराब ख़राब",
    "kaam": "kaam kam काम",
    "band": "band बंद",
    "chal": "chal chalta chalti chalega chalegi चल चलता चलती चलेगा चलेगी",
    "mera": "mera meri mere mero मेरा मेरी मेरे",
    "mujhe": "mujhe mujhko muje मुझे मुझको",
    "main": "main mai मैं",
    "mein": "mein me में मे",
    "ka": "ka ki ke kaa का की के",
    "ko": "ko को",
    "se": "se से",
    "kya": "kya kyaa क्या",
    "kab": "kab कब",
    "kahan": "kahan kahaan kaha kidhar कहाँ कहां कहा",
    "kaun": "kaun kaunsa kaunsi konsa कौन कौनसा कौनसी",
    "kitna": "kitna kitni kitne कितना कितनी कितने",
    "chahiye": "chahiye chahie chaahiye chahiy चाहिए चाहिये",
    "order": "order ordar ऑर्डर आर्डर",
    "warranty": "warranty varanti waranti वारंटी वॉरंटी",
    "pickup": "pickup pick-up पिकअप",
    "slot": "slot स्लॉट",
    "refund": "refund रिफंड रिफ़ंड",
    "paisa": "paisa paise पैसा पैसे",
    "wapas": "wapas vapas waapas वापस वापिस",
    "baat": "baat बात",
    "insaan": "insaan insan aadmi इंसान आदमी",
    "agent": "agent एजेंट",
    "supervisor": "supervisor सुपरवाइज़र सुपरवाइजर",
    "manager": "manager मैनेजर",
    "morning": "morning मॉर्निंग मोर्निंग",
    "afternoon": "afternoon आफ्टरनून",
    "evening": "evening इवनिंग ईवनिंग",
    "galat": "galat गलत ग़लत",
    "theek": "theek thik thick ठीक",
    "accha": "accha acha achha achchha अच्छा",
    "shayad": "shayad shaayad शायद",
    "soch": "soch sochke sochta sochna सोच सोचकर सोचने",
    "sun": "sun sunn सुन",
    "sunai": "sunai sunaai सुनाई",
    "box": "box dabba dibba बॉक्स डिब्बा",
    "khola": "khola kholte kholi kholtey खोला खोलते खोली",
    "dhuan": "dhuan dhua dhuaan धुआँ धुआं",
    "smoke": "smoke smoking स्मोक",
    "phool": "phool phoola phooli फूल फूला फूली",
    "garam": "garam गरम गर्म",
    "jal": "jal jala jali jalne जल जला जली जलने",
    "left": "left लेफ्ट",
    "right": "right राइट",
    "wala": "wala wali wale vala वाला वाली वाले",
    "dusra": "dusra dusri doosra doosri दूसरा दूसरी दूसरे",
    "pehla": "pehla pehli pahla पहला पहली",
    "dono": "dono दोनों दोनो",
    "speaker": "speaker स्पीकर",
    "earbuds": "earbuds earbud ear-buds ईयरबड्स ईयरबड इयरबड्स बड्स buds bud",
    "earphone": "earphone earphones earfone ईयरफोन इयरफोन",
    "headphone": "headphone headphones हेडफोन हेडफ़ोन",
    "airdopes": "airdopes airdrops airdops airdope एयरडोप्स एयरडॉप्स एयरड्रॉप्स",
    "rockerz": "rockerz rockers rocker रॉकर्ज़ रॉकर्ज रॉकर्स",
    "stone": "stone स्टोन",
    "wave": "wave वेव",
    "mic": "mic mike microphone माइक",
    "phone": "phone fone फोन फ़ोन",
    "call": "call कॉल",
    "calls": "calls कॉल्स",
    "number": "number नंबर",
    "naya": "naya nayi naye नया नयी नई",
    "product": "product प्रोडक्ट",
    "purana": "purana purani पुराना पुरानी",
    "band karo": "bandkaro",
    "cancel": "cancel कैंसिल कैंसल",
    "address": "address pata एड्रेस पता",
    "bhejna": "bhejna bhejo bhejiye भेजना भेजो भेजिए",
    "abhi": "abhi अभी",
    "phir": "phir fir फिर",
    "yeh": "yeh ye yah यह ये",
    "woh": "woh wo vo वह वो",
    "tha": "tha thi the_ था थी थे",
    "light": "light लाइट",
    "bolo": "bolo boliye bol bola बोलो बोलिए बोल बोला",
    "suno": "suno suniye सुनो सुनिए",
    "samajh": "samajh samjha समझ समझा",
    "jaldi": "jaldi जल्दी",
    "khatam": "khatam khatm खत्म ख़त्म",
    "full": "full फुल",
    "hindi": "hindi हिंदी हिन्दी",
    "english": "english angrezi इंग्लिश अंग्रेज़ी अंग्रेजी",
    "yes": "yes yeah yep yup येस यस",
    "no": "no nope नो",
    "okay": "okay ok ओके",
    "please": "please plz प्लीज़ प्लीज",
    "sorry": "sorry सॉरी",
    "actually": "actually एक्चुअली",
    "haath": "haath hath हाथ",
    "aage": "aage आगे",
    "aise": "aise ऐसे",
    "dobara": "dobara dubara दोबारा दुबारा",
    "hata": "hata hatao हटा हटाओ हटाइए",
    "rakhiye": "rakhiye rakho रखिए रखो",
    "ab": "ab अब",
    "is": "is इस",
    "list": "list लिस्ट सूची",
    "offer": "offer ऑफर ऑफ़र",
    "available": "available अवेलेबल",
    "jhoot": "jhoot झूठ",
    "bakwas": "bakwas bakwaas बकवास",
    "pagal": "pagal पागल",
    "gussa": "gussa गुस्सा",
    "shikayat": "shikayat shikaayat शिकायत",
    "teesri": "teesri tisri teesra तीसरी तीसरा",
    "baar": "baar बार",
    "raam": "raam",
    "dikha": "dikha dikhai dikh दिखा दिखाई दिख",
    "saamne": "saamne samne सामने",
    "jaati": "jaati jati jaata jata जाती जाता",
    "somvaar": "somvaar somwar सोमवार",
    "mangalvaar": "mangalvaar mangalwar मंगलवार",
    "budhvaar": "budhvaar budhwar बुधवार",
    "guruvaar": "guruvaar guruwar गुरुवार",
    "shukravaar": "shukravaar shukrawar शुक्रवार",
    "shanivaar": "shanivaar shaniwar शनिवार",
    "ravivaar": "ravivaar raviwar itwar रविवार इतवार",
    "tareekh": "tareekh tarikh तारीख",
    "december": "december dec दिसंबर दिसम्बर",
    "badal": "badal badalna बदल बदलना",
    "bata": "bata batao bataiye bataata बता बताओ बताइए बताता",
    "le": "le lena lijiye ले लेना लीजिए",
    "ek": "एक",
    "minute": "minute मिनट",
    "problem": "problem प्रॉब्लम समस्या samasya dikkat दिक्कत",
}
_MAP: dict[str, str] = {}
for _canon, _variants in _GROUPS.items():
    for _v in _variants.split():
        _MAP[unicodedata.normalize("NFC", _v)] = _canon

_NUKTA = "\u093c"
_TOKEN = re.compile(r"[\w\u0900-\u097F]+(?:['’][\w]+)?|[?!]")

HINDI_MARKERS = frozenset(
    "haan ji nahi mat aur ya lekin ruko bas arre kal parson aaj subah dopahar shaam awaaz raha hai ho hota gaya "
    "gir toot paani baarish bheeg kharab kaam mera mujhe main mein ka ko se kya kab kahan kaun kitna chahiye karo "
    "wapas baat galat theek accha shayad soch sunai khola dhuan wala dusra dono naya abhi phir yeh woh tha bolo "
    "jaldi khatam bata chal dikha dobara aage aise bhejna de".split()
)


def _strip(token: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", token).replace(_NUKTA, ""))


_STRIPPED = {_strip(k): v for k, v in _MAP.items()}


def tokens(text: str) -> list[str]:
    out: list[str] = []
    for raw in _TOKEN.findall(unicodedata.normalize("NFC", text)):
        low = raw.lower().replace("’", "'")
        out.extend((_MAP.get(low) or _STRIPPED.get(_strip(low)) or low).split())
    return out


def canon(text: str) -> str:
    """Canonical space-separated form. Apostrophes are kept inside English contractions."""
    return " ".join(tokens(text))


def has(canonical: str, *patterns: str) -> bool:
    return any(re.search(rf"(?<!\S)(?:{p})(?!\S)", canonical) for p in patterns)


def devanagari_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters) if letters else 0.0


# Roman spellings that are also English words say nothing about the language.
_ENGLISH_TOO = {"me", "main", "the", "to", "is", "are", "do", "a", "us", "par", "thick", "band", "box", "come", "he", "hai_", "hi", "no", "sat", "aur_", "ha", "sun", "bus", "sham", "bud", "jee", "wave", "full", "kal_", "de", "an", "ya", "na", "kaha_"}


def detect_language(text: str, current: str) -> str:
    """Sustained preference only. A borrowed English word never switches a Hindi call."""
    c = canon(text)
    if has(c, "english (?:mein|please|me)", "(?:speak|talk|switch|continue) (?:in|to) english", "in english"):
        return "en"
    if has(c, "hindi mein", "(?:speak|talk|switch|continue) (?:in|to) hindi", "in hindi"):
        return "hi"
    toks = [t for t in c.split() if t.isalpha()]
    raws = [t.lower() for t in _TOKEN.findall(text) if t.lower() not in _ENGLISH_TOO]
    hindi = sum(t in HINDI_MARKERS for r in raws for t in canon(r).split())
    if devanagari_ratio(text) > 0.5 or hindi >= 2 or (hindi == 1 and len(toks) <= 3):
        return "hi"
    if current == "hi" and hindi == 0 and len(toks) >= 4:
        return "en"
    return current
