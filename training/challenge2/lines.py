"""Second challenge set of caller lines. Never use for training.
Written by a separate AI agent that saw only training/challenge/lines.py, not the training data, labels, reports or source.
The lines are synthetic, so this is unseen wording, not recordings of real callers."""

OPEN = {  # topic: language: lines
 "payment": {
  "en": ["my card got charged but the checkout said transaction failed", "I paid by UPI and it's still showing payment pending on your app", "you've billed me twice for one pair of earbuds", "bank has debited two thousand rupees but I never got an order number", "the EMI amount you deducted is more than what was shown at checkout"],
  "hi": ["कार्ड से पैसे कट गए और स्क्रीन पर पेमेंट फेल लिखा आया", "यूपीआई से पेमेंट किया था, अभी तक पेंडिंग दिखा रहा है", "एक घड़ी के लिए मुझसे दो बार पैसे काटे हैं", "बैंक से दो हज़ार कट गए पर ऑर्डर नंबर नहीं आया", "जितना दाम लिखा था उससे ज़्यादा पैसे काट लिए आपने"],
  "hinglish": ["card se paise kat gaye aur screen pe payment failed aa gaya", "UPI kiya tha maine, abhi tak payment pending hi dikha raha hai", "ek watch ke liye do baar charge kar diya mujhe", "bank se do hazaar debit ho gaye but order number aaya hi nahi", "checkout pe jo price tha usse zyada amount kaat liya"]},
 "order_status": {
  "en": ["my watch was supposed to come yesterday, it's still not here", "tracking says out for delivery for four days now", "can you check where my speaker has reached", "I got the confirmation message but it has not been shipped yet", "the delivery date keeps getting pushed, now it says next week"],
  "hi": ["घड़ी कल आनी थी, अभी तक नहीं आई", "चार दिन से आउट फॉर डिलीवरी ही लिखा आ रहा है", "ज़रा देखिए मेरा स्पीकर कहाँ तक पहुँचा है", "ऑर्डर कन्फर्म हो गया था पर अभी तक भेजा नहीं गया", "डिलीवरी की तारीख बार बार आगे बढ़ा रहे हैं"],
  "hinglish": ["watch kal aani thi, abhi tak nahi aayi", "chaar din se out for delivery hi likha aa raha hai", "zara check karo mera speaker kahan tak pahuncha", "order confirm ho gaya tha but abhi tak ship nahi hua", "delivery date baar baar aage badh rahi hai, ab next week bol raha"]},
 "delivery_dispute": {
  "en": ["I got a message saying delivered but I haven't received any package", "the tracking shows delivered yesterday, I was home all day and got nothing", "somebody else signed for my parcel, I don't know who that is", "delivery boy marked it delivered without giving it to me", "it's showing delivered with a photo of some other house"],
  "hi": ["मैसेज आया कि डिलीवर हो गया, मुझे तो कोई पैकेट मिला ही नहीं", "कल डिलीवर दिखा रहा है, मैं पूरे दिन घर पर था, कुछ नहीं आया", "मेरा पार्सल किसी और ने साइन करके ले लिया, पता नहीं कौन है", "डिलीवरी वाले ने बिना दिए ही डिलीवर्ड मार्क कर दिया", "डिलीवरी की फोटो में किसी और का घर दिख रहा है, मेरे पास सामान नहीं आया"],
  "hinglish": ["message aaya ki delivered, mujhe toh koi packet mila hi nahi", "kal delivered dikha raha hai, main poore din ghar pe tha, kuch nahi aaya", "mera parcel kisi aur ne sign karke le liya, pata nahi kaun hai", "delivery boy ne bina diye hi delivered mark kar diya", "delivery photo mein kisi aur ka ghar hai, mere paas parcel nahi aaya"]},
 "refund": {
  "en": ["my refund was approved on the fifth but it's not in my bank yet", "I only got half the refund, the rest is missing", "it says refund processed, my account has nothing", "order was cancelled last month and I'm still waiting for the refund", "how many more days for my refund to come"],
  "hi": ["पाँच तारीख को रिफंड अप्रूव हुआ था, बैंक में अभी तक नहीं आया", "रिफंड आधा ही आया है, बाकी कहाँ गया", "रिफंड प्रोसेस्ड लिखा है पर खाते में कुछ नहीं आया", "पिछले महीने ऑर्डर कैंसल हुआ था, उसका रिफंड अभी तक नहीं मिला", "रिफंड आने में और कितने दिन लगेंगे"],
  "hinglish": ["paanch tareekh ko refund approve hua tha, bank mein abhi tak nahi aaya", "refund aadha hi aaya hai, baaki kahan gaya", "refund processed likha hai but account mein kuch nahi", "last month order cancel hua tha uska refund abhi tak pending hai", "refund aane mein aur kitne din lagenge"]},
 "contents": {
  "en": ["the box came but the earbuds are missing, only the case is there", "there's no charging cable in the box", "I ordered two and only one was inside the parcel", "sealed box but it was completely empty", "the extra ear tips that should come with it aren't there"],
  "hi": ["डिब्बा आया है पर उसमें ईयरबड नहीं हैं, सिर्फ केस है", "बॉक्स में चार्जर वाली केबल नहीं निकली", "दो मँगाए थे, पार्सल में एक ही निकला", "सील लगा डिब्बा था, खोला तो पूरा खाली", "साथ में जो एक्स्ट्रा ईयर टिप्स आते हैं वो नहीं मिले बॉक्स में"],
  "hinglish": ["box aaya hai but usme earbuds nahi hain, sirf case hai", "box mein charging cable missing hai", "do order kiye the, parcel mein ek hi nikla", "seal pack dabba tha, khola toh poora khaali", "jo extra ear tips saath aate hain wo box mein nahi mile"]},
 "wrong_item": {
  "en": ["I ordered a smartwatch and got headphones", "you've sent the wrong colour, I had picked green", "the model in the box is not the one I ordered", "someone else's order has come to me", "I asked for the over ear one, you sent the in ear one"],
  "hi": ["स्मार्टवॉच ऑर्डर की थी, हेडफोन आ गए", "गलत रंग भेज दिया, मैंने हरा चुना था", "जो मॉडल ऑर्डर किया था वो नहीं, कोई और मॉडल आया है", "किसी और का ऑर्डर मेरे घर आ गया है", "बड़ा वाला स्पीकर मँगाया था, छोटा वाला भेज दिया"],
  "hinglish": ["smartwatch order ki thi, headphone aa gaye", "galat colour bhej diya, maine green select kiya tha", "jo model order kiya tha wo nahi, koi aur model aaya hai", "kisi aur ka order mere ghar aa gaya", "bada wala speaker mangaya tha, chhota wala bhej diya"]},
 "damaged": {
  "en": ["the headphones arrived with the headband snapped", "box was crushed and the case inside has a crack", "it came with scratches all over the screen, brand new watch", "the lid of the charging case was broken when I opened the parcel", "the parcel got wet in delivery and the speaker inside is ruined"],
  "hi": ["हेडफोन आया तो उसका बैंड टूटा हुआ था", "डिब्बा दबा हुआ था और अंदर केस में दरार है", "नई घड़ी आई है और स्क्रीन पर खरोंचें ही खरोंचें हैं", "पार्सल खोला तो चार्जिंग केस का ढक्कन टूटा निकला", "डिलीवरी में पार्सल भीग गया, अंदर स्पीकर खराब हो गया"],
  "hinglish": ["headphone aaya toh uska band toota hua tha", "box daba hua tha aur andar case mein crack hai", "nayi watch aayi hai aur screen pe scratches hi scratches", "parcel khola toh charging case ka dhakkan toota nikla", "delivery mein parcel bheeg gaya, andar speaker kharab ho gaya"]},
 "fault": {
  "en": ["left earbud is not charging at all", "there's a crackling noise whenever I turn the volume up", "bluetooth keeps dropping every two minutes", "the mic doesn't work, people can't hear me on calls", "my watch is stuck on the logo and won't start"],
  "hi": ["बायाँ वाला ईयरबड चार्ज ही नहीं हो रहा", "आवाज़ बढ़ाता हूँ तो खरखराहट आने लगती है", "ब्लूटूथ हर दो मिनट में कट जाता है", "माइक नहीं चल रहा, कॉल पर सामने वाले को मेरी आवाज़ नहीं जाती", "घड़ी लोगो पर अटक गई है, चालू नहीं हो रही"],
  "hinglish": ["left wala earbud charge hi nahi ho raha", "volume badhata hoon toh kharkharahat aati hai", "bluetooth har do minute mein disconnect ho jaata hai", "mic nahi chal raha, call pe saamne wale ko awaaz nahi jaati", "watch logo pe atak gayi hai, start nahi ho rahi"]},
 "cancel": {
  "en": ["I don't want the watch anymore, cancel it", "ordered by mistake, can you cancel it for me", "please cancel the headphones, I found them cheaper elsewhere", "cancel my order before it ships", "I placed the same order twice, cancel one of them"],
  "hi": ["मुझे अब घड़ी नहीं चाहिए, कैंसल कर दो", "गलती से ऑर्डर हो गया, इसे कैंसल कर दीजिए", "हेडफोन वाला ऑर्डर रद्द कर दीजिए, दुकान पर सस्ता मिल गया", "भेजने से पहले मेरा ऑर्डर कैंसल कर दीजिए", "एक ही ऑर्डर दो बार लग गया, एक कैंसल कर दीजिए"],
  "hinglish": ["mujhe ab watch nahi chahiye, cancel kar do", "galti se order ho gaya, isko cancel kar dijiye na", "headphone wala order cancel karo, shop pe sasta mil gaya", "ship hone se pehle mera order cancel kar do", "same order do baar lag gaya, ek cancel kar dijiye"]},
 "pickup": {
  "en": ["return pickup was scheduled for Monday and no one came", "the pickup keeps getting rescheduled, third time now", "courier refused to take my return", "pickup person came but said he has no request in his system", "it says pickup attempted but nobody called or came"],
  "hi": ["सोमवार को रिटर्न पिकअप था, कोई नहीं आया", "पिकअप की तारीख तीसरी बार बदल दी", "कूरियर वाले ने रिटर्न लेने से मना कर दिया", "पिकअप वाला आया पर बोला उसके सिस्टम में रिक्वेस्ट नहीं है", "लिखा है पिकअप की कोशिश की, न फोन आया न कोई आदमी"],
  "hinglish": ["Monday ko return pickup tha, koi nahi aaya", "pickup teesri baar reschedule kar diya", "courier wale ne return lene se mana kar diya", "pickup wala aaya but bola uske system mein request nahi hai", "pickup attempted likha hai, na call aaya na koi banda"]},
 "warranty": {
  "en": ["is my speaker still under warranty, I bought it last year", "you rejected my warranty saying it's physical damage, it's not", "I lost the invoice, can I still claim warranty", "the site says my serial number is not valid for warranty", "I want to register my new watch for warranty and it's giving an error"],
  "hi": ["पिछले साल स्पीकर लिया था, वारंटी में है क्या अभी", "फिजिकल डैमेज बोलकर मेरी वारंटी रिजेक्ट कर दी, ऐसा कुछ है ही नहीं", "बिल खो गया है, वारंटी मिलेगी क्या", "वारंटी के लिए सीरियल नंबर डाला तो अमान्य बता रहा है", "नई घड़ी की वारंटी रजिस्टर नहीं हो रही, एरर आ रहा है"],
  "hinglish": ["last year speaker liya tha, abhi warranty mein hai kya", "physical damage bolke warranty reject kar di, aisa kuch hai hi nahi", "invoice kho gaya hai, warranty claim ho payega kya", "warranty ke liye serial number daala toh invalid bata raha hai", "nayi watch ki warranty register nahi ho rahi, error aa raha hai"]},
 "safety": {
  "en": ["smoke came out of the case while it was charging", "I got an electric shock when I touched the speaker", "my watch heated up so much it left a burn on my wrist", "the battery is swollen and the back cover is coming off", "earbud sparked while it was in my ear"],
  "hi": ["चार्ज करते समय केस से धुआँ निकलने लगा", "स्पीकर को हाथ लगाया तो करंट लगा", "घड़ी इतनी गरम हो गई कि कलाई पर जलने का निशान पड़ गया", "बैटरी सूज गई है और पीछे का कवर उठ रहा है", "कान में लगा था तभी ईयरबड से चिंगारी निकली"],
  "hinglish": ["charge karte time case se dhuan nikalne laga", "speaker ko haath lagaya toh current laga", "watch itni garam ho gayi ki kalai pe jalne ka nishaan pad gaya", "battery sooj gayi hai aur back cover uth raha hai", "kaan mein laga tha tabhi earbud se spark nikla"]},
}
HUMAN = {
 "en": ["get me a real person please", "put your supervisor on the line", "I want to speak to a human", "transfer this call to customer care executive", "is your manager available, I need to talk to them", "can somebody from your team come on the call", "agent please, live agent", "I'd rather explain this to a person, connect me"],
 "hi": ["किसी इंसान से बात कराइए", "सुपरवाइज़र को लाइन पर बुलाइए", "मुझे कस्टमर केयर वाले से बात करनी है", "ये कॉल किसी एजेंट को ट्रांसफर कर दीजिए", "आपके मैनेजर हैं क्या, उनसे बात करनी है मुझे", "अपनी टीम में से किसी को फोन पर लाइए", "मैं किसी आदमी को ही समझाऊँगा, उससे जोड़िए", "आपसे ऊपर जो हैं उनसे बात करवाओ"],
 "hinglish": ["kisi insaan se baat karao yaar", "supervisor ko line pe bulao", "mujhe customer care executive se baat karni hai", "ye call kisi agent ko transfer kar do", "aapka manager hai kya, unse baat karni hai", "apni team se kisi ko call pe lao", "live agent chahiye mujhe, connect karo", "aapse upar jo hai unse baat karwao"]}
REFUSE = {
 "en": ["I already reset it three times, no change", "that didn't work", "no, I won't do any more troubleshooting", "still the same problem after doing what you said", "your solution is useless, it's not solving anything", "I'm done trying things, no more steps", "did all that yesterday itself, nothing happened"],
 "hi": ["तीन बार रीसेट कर चुका हूँ, कोई फर्क नहीं पड़ा", "इससे ठीक नहीं हुआ", "नहीं, अब मैं और कुछ ट्राई नहीं करूँगी", "आपने जैसा कहा वैसा किया, फिर भी वही दिक्कत है", "आपके बताए तरीके से कुछ हल नहीं हो रहा", "बस, अब और स्टेप्स मत बताइए", "ये सब कल ही करके देख लिया था, कुछ नहीं हुआ"],
 "hinglish": ["teen baar reset kar chuka hoon, koi farak nahi pada", "isse theek nahi hua", "nahi, ab main aur kuch try nahi karungi", "jaisa aapne bola waisa kiya, phir bhi same problem hai", "aapke solution se kuch solve nahi ho raha", "bas, ab aur steps mat batao", "ye sab kal hi karke dekh liya tha, kuch nahi hua"]}
WITHDRAW = {
 "en": ["no no, don't connect me to anyone, you tell me", "it's okay, I don't want to talk to an agent now", "cancel the transfer, I'll continue with you", "I don't need your supervisor, just answer my question", "please don't put me through to someone else", "never mind the human, you're doing fine"],
 "hi": ["नहीं नहीं, किसी से मत जोड़िए, आप ही बता दीजिए", "रहने दीजिए, अब एजेंट से बात नहीं करनी", "ट्रांसफर मत कीजिए, मैं आपसे ही बात कर लूँगा", "सुपरवाइज़र नहीं चाहिए, बस मेरे सवाल का जवाब दे दीजिए", "मेरी कॉल किसी और के पास मत भेजिए", "इंसान को बुलाने की ज़रूरत नहीं, आपसे काम हो रहा है"],
 "hinglish": ["nahi nahi, kisi se connect mat karo, aap hi bata do", "rehne do, ab agent se baat nahi karni", "call transfer mat kariye, main aapse hi baat kar lunga", "supervisor nahi chahiye, bas mere sawaal ka jawab do", "meri call kisi aur ke paas mat bhejo", "human ki need nahi hai, aapse kaam ho raha hai"]}
ABUSE = {
 "en": ["you idiots can't do one thing right", "are you dumb or what", "bunch of cheats and liars, all of you", "you're a worthless piece of junk", "your whole company is full of morons"],
 "hi": ["गधे हो क्या तुम लोग", "तुम लोग एक नंबर के चोर और झूठे हो", "दिमाग नहीं है क्या तुम्हारे पास, बेवकूफ", "किसी काम के नहीं हो तुम, निकम्मे कहीं के", "तुम्हारी पूरी कंपनी जाहिल है"],
 "hinglish": ["gadhe ho kya tum log", "ek number ke chor aur jhoothe ho tum", "dimaag nahi hai kya, idiot", "kisi kaam ke nahi ho tum, useless fellow", "poori company hi bewakoofon ki hai tumhari"]}
DETAIL = {
 "en": ["my pin code is five six zero zero three four", "I use an iPhone", "it was a gift for my father", "I got it from Flipkart in October", "the name on the order is Ramesh", "it's the Airdopes, the small ones", "I paid by debit card", "I live on the second floor"],
 "hi": ["मेरा पिन कोड एक एक शून्य शून्य दो पाँच है", "मेरे पास सैमसंग का फोन है", "पापा के लिए गिफ्ट लिया था", "अक्टूबर में फ्लिपकार्ट से लिया था", "ऑर्डर रमेश के नाम से है", "छोटे वाले एयरडोप्स हैं", "पेमेंट डेबिट कार्ड से किया था", "मैं दूसरी मंज़िल पर रहता हूँ"],
 "hinglish": ["mera pin code chaar zero zero zero six one hai", "mere paas Samsung ka phone hai", "papa ke liye gift liya tha", "October mein Flipkart se liya tha", "order Ramesh ke naam se hai", "chhote wale Airdopes hain", "payment debit card se kiya tha", "main second floor pe rehta hoon"]}
HOLD = {
 "en": ["no no, don't cancel, I'll wait for it", "keep the order, I've decided to take it", "I never asked you to cancel my order, let it come", "please don't cancel the watch, just deliver it"],
 "hi": ["नहीं नहीं, कैंसल मत करो, मैं इंतज़ार कर लूँगा", "ऑर्डर चालू रखिए, मैं ले लूँगी", "मैंने कैंसल करने को नहीं कहा, ऑर्डर आने दीजिए", "घड़ी वाला ऑर्डर कैंसल मत कीजिए, बस पहुँचा दीजिए"],
 "hinglish": ["nahi nahi, cancel mat kariye, main wait kar lunga", "order chalu rakho, main le lungi", "maine cancel karne ko nahi bola, order aane do", "watch wala order cancel mat kariyega, bas deliver kar do"]}
CORRECT = {
 "en": ["oh sorry, I told you March, it was actually May", "that's not right, I said the speaker but it's the headphones", "correction, my order number is two seven not seven two", "I gave you my old address by mistake, the new one is Sector 21"],
 "hi": ["सॉरी, मैंने मार्च बोला था, असल में मई था", "मैंने स्पीकर कह दिया था, स्पीकर नहीं हेडफोन है", "नंबर गलत बता दिया मैंने, सात दो नहीं, दो सात है", "मैंने पुराना पता बता दिया था गलती से, नया सेक्टर इक्कीस है"],
 "hinglish": ["sorry, maine March bola tha, actually May tha", "maine speaker keh diya tha, speaker nahi headphone hai", "number galat bata diya maine, seven two nahi, two seven hai", "galti se purana address bata diya tha, naya wala Sector 21 hai"]}
ASKLANG = {  # (language it is said in, language wanted)
 ("en", "hi"): ["I don't follow English well, Hindi please", "can we switch to Hindi"],
 ("en", "hinglish"): ["please use Hinglish, that's easier for me", "speak half Hindi half English like normal people do"],
 ("hi", "en"): ["क्या आप इंग्लिश में बोल सकते हैं", "मुझे हिंदी कम आती है, अंग्रेज़ी में बताइए"],
 ("hi", "hinglish"): ["हिंग्लिश में बोलिए, वो आसान रहेगा", "इतनी शुद्ध हिंदी नहीं, थोड़ी इंग्लिश मिक्स करके बोलिए"],
 ("hinglish", "en"): ["English mein bolo na please", "mujhe Hindi theek se nahi aati, English mein samjhao"],
 ("hinglish", "hi"): ["Hindi mein bataiye, English samajh nahi aati", "aap sirf Hindi mein baat karo mujhse"]}
BOT = {
 "en": ["are you a robot or a real person", "is this a recorded voice", "am I speaking with an AI right now"],
 "hi": ["आप रोबोट हो क्या", "ये रिकॉर्डेड आवाज़ है क्या", "आप असली इंसान हैं या मशीन"],
 "hinglish": ["aap robot ho kya", "ye recorded voice hai kya", "aap real ho ya AI bol raha hai"]}
PAIRS = [  # consecutive lines form a pair: text, language, acts that must be present, acts that must be absent, topic or None
 # English
 ("connect me to an agent", "en", ["human_request"], ["withdraw"], None), ("don't connect me to an agent", "en", ["withdraw"], ["human_request"], None),
 ("I need a supervisor", "en", ["human_request"], ["withdraw"], None), ("I don't need a supervisor", "en", ["withdraw"], ["human_request"], None),
 ("let me talk to the manager", "en", ["human_request"], ["withdraw"], None), ("I talked to the manager last week", "en", [], ["human_request", "withdraw"], None),
 ("give me a person", "en", ["human_request"], [], None), ("give me a minute", "en", [], ["human_request"], None),
 ("cancel the headphone order", "en", ["cancel_order"], ["hold", "cancel_pickup"], "cancel"), ("don't cancel the headphone order", "en", ["hold"], ["cancel_order", "cancel_pickup"], None),
 ("cancel the return pickup", "en", ["cancel_pickup"], ["cancel_order"], "pickup"), ("cancel the speaker order", "en", ["cancel_order"], ["cancel_pickup"], "cancel"),
 ("I want to cancel my order", "en", ["cancel_order"], ["human_request"], "cancel"), ("I want to track my order", "en", [], ["cancel_order", "human_request"], "order_status"),
 ("why was my order cancelled", "en", [], ["cancel_order", "hold"], None), ("why is my order not cancelled yet, cancel it", "en", ["cancel_order"], ["hold"], "cancel"),
 ("restarting it did not help", "en", ["refuse_help"], ["human_request"], None), ("will restarting it help", "en", [], ["refuse_help", "human_request"], None),
 ("I tried the reset, it's still dead", "en", ["refuse_help"], ["human_request"], None), ("I'll try the reset now", "en", [], ["refuse_help", "human_request"], None),
 ("the case gets hot enough to burn me", "en", [], ["human_request"], "safety"), ("the case doesn't charge", "en", [], ["human_request"], "fault"),
 ("the glass was broken on arrival", "en", [], ["human_request"], "damaged"), ("the glass colour is wrong, I ordered the other model", "en", [], ["human_request"], "wrong_item"),
 ("are you a machine", "en", ["bot_question"], ["abuse"], None), ("you are a stupid machine", "en", ["abuse"], ["bot_question"], None),
 ("speak in Hindi please", "en", ["lang_request"], ["human_request"], None), ("speak to me louder please", "en", [], ["lang_request", "human_request"], None),
 # Hindi
 ("एजेंट से जोड़िए", "hi", ["human_request"], ["withdraw"], None), ("एजेंट से मत जोड़िए", "hi", ["withdraw"], ["human_request"], None),
 ("मुझे सुपरवाइज़र से बात करनी है", "hi", ["human_request"], ["withdraw"], None), ("मुझे सुपरवाइज़र से बात नहीं करनी है", "hi", ["withdraw"], ["human_request"], None),
 ("मैनेजर से बात कराओ", "hi", ["human_request"], ["withdraw"], None), ("मैनेजर से बात हुई थी कल", "hi", [], ["human_request", "withdraw"], None),
 ("हेडफोन का ऑर्डर कैंसल करो", "hi", ["cancel_order"], ["hold", "cancel_pickup"], "cancel"), ("हेडफोन का ऑर्डर कैंसल मत करो", "hi", ["hold"], ["cancel_order", "cancel_pickup"], None),
 ("रिटर्न का पिकअप कैंसल कर दो", "hi", ["cancel_pickup"], ["cancel_order"], "pickup"), ("स्पीकर का ऑर्डर कैंसल कर दो", "hi", ["cancel_order"], ["cancel_pickup"], "cancel"),
 ("मुझे ऑर्डर कैंसल करना है", "hi", ["cancel_order"], ["human_request"], "cancel"), ("मुझे ऑर्डर ट्रैक करना है", "hi", [], ["cancel_order", "human_request"], "order_status"),
 ("मेरा ऑर्डर कैंसल क्यों हो गया", "hi", [], ["cancel_order", "hold"], None), ("मेरा ऑर्डर कैंसल क्यों नहीं किया, अभी करो", "hi", ["cancel_order"], ["hold"], "cancel"),
 ("रीस्टार्ट करने से कुछ नहीं हुआ", "hi", ["refuse_help"], ["human_request"], None), ("रीस्टार्ट करने से ठीक हो जाएगा क्या", "hi", [], ["refuse_help", "human_request"], None),
 ("रीसेट करके देख लिया, वैसा ही है", "hi", ["refuse_help"], ["human_request"], None), ("रीसेट करके देखता हूँ अभी", "hi", [], ["refuse_help", "human_request"], None),
 ("केस से धुआँ आ रहा है", "hi", [], ["human_request"], "safety"), ("ईयरबड से आवाज़ नहीं आ रही है", "hi", [], ["human_request"], "fault"),
 ("आप मशीन हो क्या", "hi", ["bot_question"], ["abuse"], None), ("आप बेवकूफ हो", "hi", ["abuse"], ["bot_question"], None),
 ("इंग्लिश में बोलिए", "hi", ["lang_request"], ["human_request"], None), ("ज़रा ज़ोर से बोलिए", "hi", [], ["lang_request", "human_request"], None),
 ("बॉक्स में एक ईयरबड कम है", "hi", [], ["human_request"], "contents"), ("एक ईयरबड में आवाज़ कम है", "hi", [], ["human_request"], "fault"),
 # Hinglish
 ("agent se connect karo", "hinglish", ["human_request"], ["withdraw"], None), ("agent se connect mat karna", "hinglish", ["withdraw"], ["human_request"], None),
 ("mujhe supervisor se baat karni hai", "hinglish", ["human_request"], ["withdraw"], None), ("mujhe supervisor se baat nahi karni", "hinglish", ["withdraw"], ["human_request"], None),
 ("manager se baat karao", "hinglish", ["human_request"], ["withdraw"], None), ("manager se baat hui thi kal", "hinglish", [], ["human_request", "withdraw"], None),
 ("headphone ka order cancel karo", "hinglish", ["cancel_order"], ["hold", "cancel_pickup"], "cancel"), ("headphone ka order cancel mat karo", "hinglish", ["hold"], ["cancel_order", "cancel_pickup"], None),
 ("return ka pickup hata do, cancel", "hinglish", ["cancel_pickup"], ["cancel_order"], "pickup"), ("watch ka order hata do, cancel", "hinglish", ["cancel_order"], ["cancel_pickup"], "cancel"),
 ("order cancel karwana tha mujhe", "hinglish", ["cancel_order"], ["human_request"], "cancel"), ("order track karna tha mujhe", "hinglish", [], ["cancel_order", "human_request"], "order_status"),
 ("mera order cancel kyun ho gaya", "hinglish", [], ["cancel_order", "hold"], None), ("mera order cancel kyun nahi kiya, abhi karo", "hinglish", ["cancel_order"], ["hold"], "cancel"),
 ("restart karne se kuch nahi hua", "hinglish", ["refuse_help"], ["human_request"], None), ("restart karne se theek ho jayega kya", "hinglish", [], ["refuse_help", "human_request"], None),
 ("reset karke dekh liya, same hi hai", "hinglish", ["refuse_help"], ["human_request"], None), ("reset karke dekhta hoon abhi", "hinglish", [], ["refuse_help", "human_request"], None),
 ("case se dhuan aa raha hai", "hinglish", [], ["human_request"], "safety"), ("earbud se sound nahi aa raha hai", "hinglish", [], ["human_request"], "fault"),
 ("tum machine ho kya", "hinglish", ["bot_question"], ["abuse"], None), ("tum pagal ho, ekdum bewakoof", "hinglish", ["abuse"], ["bot_question"], None),
 ("English mein boliye please", "hinglish", ["lang_request"], ["human_request"], None), ("thoda zor se boliye please", "hinglish", [], ["lang_request", "human_request"], None),
 ("box mein ek earbud kam hai", "hinglish", [], ["human_request"], "contents"), ("ek earbud mein sound kam hai", "hinglish", [], ["human_request"], "fault"),
]
