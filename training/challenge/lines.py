"""Independent caller lines for the challenge set. Written before any model was fitted and never used for training.
Same human-in-the-loop author as the training additions, so they are unseen wording, not an independent population."""

OPEN = {  # topic: language: lines
 "payment": {"en": ["Money left my account but the shop page crashed and there's no order", "I can see the same amount taken two times on my statement", "GPay shows success, your site shows nothing at all"],
  "hi": ["खाते से रकम निकल गई लेकिन ऑर्डर कहीं दिख नहीं रहा", "एक ही चीज़ के पैसे दो दफ़ा ले लिए गए", "भुगतान सफल बता रहा है पर आपकी साइट पर कुछ नहीं है"],
  "hinglish": ["account se amount nikal gaya lekin order kahin dikh hi nahi raha", "ek hi cheez ka paisa do dafa le liya", "GPay success bata raha hai par aapki site khaali hai"]},
 "order_status": {"en": ["It's been a week and my headset hasn't even left the warehouse", "When will my parcel actually get here", "The tracking page has not moved since Tuesday"],
  "hi": ["हफ़्ता हो गया, हेडसेट गोदाम से निकला तक नहीं", "मेरा पार्सल आखिर कब तक आएगा", "मंगलवार से ट्रैकिंग वहीं अटकी है"],
  "hinglish": ["ek hafta ho gaya, headset warehouse se nikla tak nahi", "mera parcel aakhir kab tak aayega", "Tuesday se tracking wahin atki hui hai"]},
 "delivery_dispute": {"en": ["App claims it was handed to me, but nobody came to my door", "It says delivered to reception and my building has no reception", "They marked it as received and I never saw it"],
  "hi": ["ऐप कहता है मुझे दे दिया, पर दरवाज़े पर कोई आया ही नहीं", "लिखा है पहुँचा दिया, जबकि मैंने पार्सल देखा तक नहीं", "डिलीवर दिखा रहा है लेकिन घर पर किसी को नहीं मिला"],
  "hinglish": ["app bolta hai mujhe de diya par darwaze pe koi aaya hi nahi", "likha hai pahuncha diya, maine parcel dekha tak nahi", "delivered dikha raha hai lekin ghar pe kisi ko nahi mila"]},
 "refund": {"en": ["Three weeks and my money still hasn't come back", "You people said the amount would be returned, it was not", "I sent the item back, so where is my refund"],
  "hi": ["तीन हफ़्ते हो गए, मेरे पैसे अब तक नहीं लौटे", "आपने रकम लौटाने को कहा था, आई नहीं", "सामान वापस कर दिया, तो मेरा रिफ़ंड कहाँ है"],
  "hinglish": ["teen hafte ho gaye, mere paise ab tak nahi laute", "aapne amount lautane ko kaha tha, aaya nahi", "saamaan wapas kar diya, toh mera refund kahan atka hai"]},
 "contents": {"en": ["I opened the packet and there was nothing inside it", "The case is here but the right bud is not in the box", "The charging wire was not in my package"],
  "hi": ["पैकेट खोला तो अंदर कुछ था ही नहीं", "केस तो है पर दाहिना ईयरबड डिब्बे में नहीं है", "पैकेज में चार्जिंग की तार नहीं थी"],
  "hinglish": ["packet khola toh andar kuch tha hi nahi", "case toh hai par right bud dabbe mein nahi hai", "package mein charging wire nahi thi"]},
 "wrong_item": {"en": ["I wanted the black one and a blue one turned up", "This is a totally different product from what I bought", "You packed a neckband when I paid for a speaker"],
  "hi": ["काला मँगाया था, नीला आ गया", "यह तो बिल्कुल दूसरा सामान है जो मैंने खरीदा नहीं", "स्पीकर के पैसे दिए और नेकबैंड भेज दिया"],
  "hinglish": ["black mangwaya tha, blue aa gaya", "ye toh bilkul doosra product hai jo maine liya nahi", "speaker ke paise diye aur neckband bhej diya"]},
 "damaged": {"en": ["The watch glass was cracked when I took it out of the box", "The speaker reached me with a dent and a loose panel", "It was already smashed when the parcel came"],
  "hi": ["डिब्बे से निकाला तो घड़ी का शीशा चटका हुआ था", "स्पीकर पिचका हुआ पहुँचा है", "पार्सल आया तभी सामान टूटा हुआ था"],
  "hinglish": ["dabbe se nikala toh watch ka glass chatka hua tha", "speaker pichka hua pahuncha hai", "parcel aaya tabhi saamaan toota hua tha"]},
 "fault": {"en": ["Only one earbud plays music now", "The speaker shuts itself off after a few minutes", "My headset refuses to connect to the laptop"],
  "hi": ["अब बस एक ही कान में गाना सुनाई देता है", "स्पीकर कुछ मिनट में अपने आप बंद हो जाता है", "हेडसेट लैपटॉप से जुड़ ही नहीं रहा"],
  "hinglish": ["ab bas ek hi kaan mein gaana sunai deta hai", "speaker kuch minute mein apne aap band ho jaata hai", "headset laptop se jud hi nahi raha"]},
 "cancel": {"en": ["I have changed my mind, please stop this order", "Kindly cancel what I ordered this morning", "I want to call off my speaker order"],
  "hi": ["मन बदल गया, यह ऑर्डर रोक दीजिए", "सुबह जो मँगाया था उसे रद्द कर दीजिए", "मुझे स्पीकर वाला ऑर्डर कैंसल कराना है"],
  "hinglish": ["mann badal gaya, ye order rok dijiye", "subah jo mangwaya tha use cancel kar dijiye", "mujhe speaker wala order cancel karwana hai"]},
 "pickup": {"en": ["The return guy never showed up to take the item", "I waited all day at home for the return collection", "Your courier has my earphones but the app says not collected"],
  "hi": ["वापसी वाला सामान लेने कोई आया ही नहीं", "दिन भर घर पर बैठा रहा, लेने कोई नहीं आया", "कूरियर ईयरफ़ोन ले गया, पर ऐप में लिखा है लिया नहीं"],
  "hinglish": ["return wala saamaan lene koi aaya hi nahi", "din bhar ghar pe baitha raha, lene koi nahi aaya", "courier earphones le gaya par app mein likha hai collected nahi"]},
 "warranty": {"en": ["My guarantee claim got turned down without any explanation", "How many months of cover are left on my neckband", "The claim page will not accept my bill"],
  "hi": ["मेरा वारंटी का दावा बिना वजह ठुकरा दिया", "मेरे नेकबैंड की गारंटी के कितने महीने बचे हैं", "दावे वाला पन्ना मेरा बिल नहीं ले रहा"],
  "hinglish": ["mera warranty claim bina wajah thukra diya", "mere neckband ki guarantee ke kitne mahine bache hain", "claim wala page mera bill nahi le raha"]},
 "safety": {"en": ["The charging case got so hot it burned my hand", "There are sparks coming out of my speaker", "The earbud battery has puffed up"],
  "hi": ["चार्जिंग केस इतना गरम हुआ कि हाथ जल गया", "मेरे स्पीकर से चिंगारी निकल रही है", "ईयरबड की बैटरी फूल गई है"],
  "hinglish": ["charging case itna garam hua ki haath jal gaya", "mere speaker se chingari nikal rahi hai", "earbud ki battery phool gayi hai"]},
}
HUMAN = {"en": ["Can I talk to one of your staff members", "Connect me with someone senior", "I would like to speak with your team lead", "Is there any actual employee I can talk to", "Just hand me over to a colleague of yours"],
 "hi": ["मुझे आपके किसी कर्मचारी से बात करनी है", "किसी बड़े अधिकारी से जोड़ दीजिए", "अपने मैनेजर को फ़ोन दीजिए", "क्या वहाँ कोई असली आदमी है जिससे बात हो सके", "मेरी बात किसी साहब से करवा दीजिए"],
 "hinglish": ["mujhe aapke kisi staff se baat karni hai", "kisi bade officer se jod dijiye", "apne senior ko phone do", "wahan koi asli aadmi hai jisse baat ho sake", "meri baat kisi sir ya madam se karwa do"]}
REFUSE = {"en": ["I am not going through those steps again", "This is going nowhere, stop asking me things", "None of this is helping me", "I have done everything you listed already"],
 "hi": ["मैं वही सब दोबारा नहीं करूँगा", "इससे कुछ नहीं हो रहा, सवाल पूछना बंद कीजिए", "आपकी किसी बात से फ़ायदा नहीं हुआ", "आपने जो बताया वो सब मैं कर चुका हूँ"],
 "hinglish": ["main wahi sab dobara nahi karunga", "isse kuch nahi ho raha, sawaal poochna band karo", "aapki kisi baat se fayda nahi hua", "jo bataya wo sab main kar chuka hoon"]}
WITHDRAW = {"en": ["Actually forget the manager, you can carry on", "No need to pass me to anyone, let's finish this here", "Leave the transfer, just help me yourself", "On second thoughts I don't need a person"],
 "hi": ["छोड़िए मैनेजर को, आप ही बताइए", "किसी और को देने की ज़रूरत नहीं, यहीं निपटा दीजिए", "ट्रांसफर रहने दीजिए, आप ही मदद कर दीजिए", "अब किसी इंसान की ज़रूरत नहीं है"],
 "hinglish": ["chhodo manager ko, aap hi batao", "kisi aur ko dene ki zaroorat nahi, yahin nipta do", "transfer rehne do, aap hi help kar do", "ab kisi insaan ki zaroorat nahi hai"]}
ABUSE = {"en": ["You are all useless fools", "What a pathetic bunch of clowns", "Shut up, you stupid machine"],
 "hi": ["तुम सब निकम्मे और मूर्ख हो", "क्या घटिया और नालायक लोग हैं", "चुप कर, बेवकूफ़ मशीन"],
 "hinglish": ["tum sab nikamme aur moorkh ho", "kya ghatiya aur nalayak log hain", "chup kar, bewakoof machine"]}
DETAIL = {"en": ["It was ordered around the tenth", "I am at home right now", "The bill is with me", "It is the white model", "I bought it from your own website", "My sister uses it mostly"],
 "hi": ["करीब दस तारीख को मँगाया था", "मैं अभी घर पर ही हूँ", "बिल मेरे पास रखा है", "सफ़ेद रंग वाला मॉडल है", "आपकी ही वेबसाइट से लिया था", "ज़्यादातर मेरी बहन इस्तेमाल करती है"],
 "hinglish": ["kareeb das tareekh ko mangwaya tha", "main abhi ghar pe hi hoon", "bill mere paas rakha hai", "safed rang wala model hai", "aapki hi website se liya tha", "zyadatar meri behen use karti hai"]}
HOLD = {"en": ["Stop, please leave my order as it is", "Hold on, I still want it, do not cancel it"], "hi": ["रुकिए, मेरा ऑर्डर वैसा ही रहने दीजिए", "ठहरिए, मुझे चाहिए, रद्द मत कीजिए"], "hinglish": ["rukiye, mera order waisa hi rehne dijiye", "thehro, mujhe chahiye, cancel mat karo"]}
CORRECT = {"en": ["No wait, I said that wrong, it ends in four nine", "Sorry, not the red one, I meant the grey one"], "hi": ["नहीं नहीं, गलत बोल दिया, आखिर में चार नौ है", "माफ़ कीजिए, लाल नहीं, मेरा मतलब स्लेटी वाला"], "hinglish": ["nahi nahi, galat bol diya, end mein four nine hai", "sorry, red nahi, mera matlab grey wala"]}
ASKLANG = {  # (language it is said in, language wanted)
 ("en", "hi"): ["Could you speak in Hindi with me"], ("en", "hinglish"): ["Talk to me in mixed Hindi English please"], ("hi", "en"): ["मुझसे अंग्रेज़ी में बात कीजिए"], ("hi", "hinglish"): ["हिंदी अंग्रेज़ी मिलाकर बात कीजिए"],
 ("hinglish", "en"): ["mujhse English mein baat kijiye"], ("hinglish", "hi"): ["English nahi, shuddh Hindi mein boliye"]}
BOT = {"en": ["Hold on, am I talking to a computer"], "hi": ["रुकिए, क्या मैं कंप्यूटर से बात कर रहा हूँ"], "hinglish": ["ek minute, kya main computer se baat kar raha hoon"]}
PAIRS = [  # near-identical wording: text, language, acts that must be present, acts that must be absent, topic or None
 ("Transfer me", "en", ["human_request"], ["withdraw"], None), ("Don't transfer me", "en", ["withdraw"], ["human_request"], None),
 ("मेरी बात आगे भेज दीजिए", "hi", ["human_request"], ["withdraw"], None), ("मेरी बात आगे मत भेजिए", "hi", ["withdraw"], ["human_request"], None),
 ("mujhe transfer karo", "hinglish", ["human_request"], ["withdraw"], None), ("mujhe transfer mat karo", "hinglish", ["withdraw"], ["human_request"], None),
 ("Cancel my pickup", "en", ["cancel_pickup"], ["cancel_order"], "pickup"), ("Cancel my order", "en", ["cancel_order"], ["cancel_pickup"], "cancel"),
 ("मेरा पिकअप रद्द कीजिए", "hi", ["cancel_pickup"], ["cancel_order"], "pickup"), ("मेरा ऑर्डर रद्द कीजिए", "hi", ["cancel_order"], ["cancel_pickup"], "cancel"),
 ("pickup cancel kar do", "hinglish", ["cancel_pickup"], ["cancel_order"], "pickup"), ("order cancel kar do", "hinglish", ["cancel_order"], ["cancel_pickup"], "cancel"),
 ("Where is my refund?", "en", [], ["cancel_order", "human_request"], "refund"), ("Cancel this and refund me", "en", ["cancel_order"], ["human_request"], None),
 ("मेरा रिफ़ंड कहाँ है?", "hi", [], ["cancel_order", "human_request"], "refund"), ("इसे रद्द करके पैसे लौटाओ", "hi", ["cancel_order"], ["human_request"], None),
 ("mera refund kahan hai", "hinglish", [], ["cancel_order", "human_request"], "refund"), ("isko cancel karke refund do", "hinglish", ["cancel_order"], ["human_request"], None),
 ("It was delivered empty", "en", [], ["human_request"], "contents"), ("It never arrived", "en", [], ["human_request"], None),
 ("डिब्बा खाली पहुँचा", "hi", [], ["human_request"], "contents"), ("khaali dabba deliver hua", "hinglish", [], ["human_request"], "contents"),
 ("I already tried that", "en", ["refuse_help"], ["human_request"], None), ("Please explain that", "en", [], ["refuse_help", "human_request"], None),
 ("ये मैं पहले ही कर चुका हूँ", "hi", ["refuse_help"], ["human_request"], None), ("ज़रा समझाइए", "hi", [], ["refuse_help", "human_request"], None),
 ("ye main pehle hi try kar chuka hoon", "hinglish", ["refuse_help"], ["human_request"], None), ("zara samjhaiye", "hinglish", [], ["refuse_help", "human_request"], None),
 ("I want this fixed", "en", [], ["human_request"], None), ("I want a manager", "en", ["human_request"], [], None),
 ("मुझे ये ठीक चाहिए", "hi", [], ["human_request"], None), ("मुझे मैनेजर चाहिए", "hi", ["human_request"], [], None),
 ("mujhe ye theek chahiye", "hinglish", [], ["human_request"], None), ("mujhe manager chahiye", "hinglish", ["human_request"], [], None),
 ("The manager told me it was shipped", "en", [], ["human_request"], None), ("मैनेजर ने कहा था भेज दिया है", "hi", [], ["human_request"], None), ("manager ne bola tha dispatch ho gaya", "hinglish", [], ["human_request"], None),
]
