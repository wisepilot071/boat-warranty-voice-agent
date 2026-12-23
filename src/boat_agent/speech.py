"""Everything the caller hears. English and natural spoken Hindi (Hinglish callers get the Hindi set)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

_DAYS = {"en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
         "hi": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split()}  # fmt: skip
_MONTHS = {"en": "January February March April May June July August September October November December".split(),
           "hi": "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()}  # fmt: skip
SLOT = {"en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
        "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"}}  # fmt: skip
ISSUE = {
    "en": {"no_sound": "no sound", "not_charging": "not charging", "bluetooth_pairing": "not connecting over Bluetooth",
           "battery_drain": "battery draining fast", "physical_damage": "physical damage", "water_damage": "water damage"},
    "hi": {"no_sound": "आवाज़ नहीं आना", "not_charging": "चार्ज नहीं होना", "bluetooth_pairing": "Bluetooth से connect नहीं होना",
           "battery_drain": "battery जल्दी खत्म होना", "physical_damage": "टूट-फूट", "water_damage": "पानी से खराबी"},
}  # fmt: skip

T: dict[str, tuple[str, str]] = {
    # identity
    "ask_phone": ("What's the mobile number you used for the order?", "जिस मोबाइल नंबर से order किया था, वो बताइए?"),
    "ask_pincode": ("And the six-digit delivery pincode?", "और delivery का छह अंकों वाला pincode?"),
    "sorry_fault": ("Sorry about the trouble. I'll help with that.", "परेशानी के लिए माफ़ कीजिए। मैं इसमें मदद करती हूँ।"),
    "sure": ("Sure.", "ज़रूर।"),
    "how_help": ("How can I help?", "बताइए, मैं कैसे मदद कर सकती हूँ?"),
    "phone_rest": ("Go ahead with the remaining digits.", "जी, बाकी के अंक बताइए।"),
    "phone_again": ("I didn't get all ten digits. Could you say the number again, a few digits at a time?", "पूरे दस अंक नहीं मिले। नंबर दोबारा, थोड़ा-थोड़ा करके बताइए?"),
    "pincode_again": ("I need all six digits. Could you say the pincode again?", "मुझे छह अंक चाहिए। Pincode एक बार फिर बताइए?"),
    "not_verified": ("I couldn't verify those details. Could you tell me the delivery pincode again?", "इन details से verify नहीं हो पाया। Delivery का pincode एक बार फिर बताइए?"),
    "phone_not_found": ("I couldn't find an account with that number. Could you check the mobile number you ordered with?", "इस नंबर से कोई account नहीं मिला। Order वाला मोबाइल नंबर एक बार देखकर बताइए?"),
    "verify_stop": ("I still couldn't verify the account, so I can't open any order details. Should I raise a ticket so our team can look into it?", "Account अभी भी verify नहीं हो पाया, इसलिए मैं order की जानकारी नहीं खोल सकती। क्या मैं हमारी team के लिए ticket बना दूँ?"),
    "why_verify": ("It helps me find the right account and keep it private.", "इससे सही account मिलता है और आपकी जानकारी सुरक्षित रहती है।"),
    "protect": ("I can't share saved account details on a call.", "Account में save की हुई जानकारी मैं call पर नहीं बता सकती।"),
    "no_bypass": ("I need to verify every caller the same way.", "मुझे हर caller को इसी तरह verify करना होता है।"),
    "secret": ("Please don't share passwords, PINs, OTPs or card details here. I don't need them.", "कृपया password, PIN, OTP या card की जानकारी यहाँ न बताएँ। मुझे इनकी ज़रूरत नहीं है।"),
    "service_retry": ("Sorry, I'm having trouble reaching our system. Let me try once more.", "माफ़ कीजिए, system से जवाब नहीं मिला। मैं एक बार और देखती हूँ।"),
    "service_down": ("Sorry, I can't check that right now because of a problem on our side. Should I raise a ticket for our team?", "माफ़ कीजिए, हमारी तरफ़ की दिक्कत से मैं अभी यह नहीं देख पा रही। क्या मैं team के लिए ticket बना दूँ?"),
    "hold": ("One moment, I'm still checking.", "एक moment, मैं देख रही हूँ।"),
    "hold_short": ("One moment.", "एक moment।"),
    "conflict": ("The details I'm getting don't match each other, so I don't want to tell you something wrong. Should I ask a specialist to review it?", "मुझे मिल रही जानकारी आपस में मेल नहीं खा रही, इसलिए मैं गलत नहीं बताना चाहती। क्या मैं specialist से जाँच करवाऊँ?"),
    # orders and symptoms
    "hello_name": ("Thanks, {name}.", "धन्यवाद, {name}।"),
    "which_order": ("I can see {models}. Which one is this about?", "मुझे {models} दिख रहे हैं। किसके बारे में बात करनी है?"),
    "which_first": ("I'll take them one at a time. Shall we start with the {a} or the {b}?", "एक-एक करके देखते हैं। पहले {a} देखें या {b}?"),
    "order_unknown": ("I don't see that product in this account. I can see {models}. Which one is it?", "यह product इस account में नहीं दिख रहा। मुझे {models} दिख रहे हैं। इनमें से कौन सा है?"),
    "no_orders": ("I don't see any orders on this account. Should I ask a specialist to check your proof of purchase?", "इस account में कोई order नहीं दिख रहा। क्या मैं specialist से आपका purchase proof चेक करवाऊँ?"),
    "wrong_party": ("Sorry about that. I won't go into any details. Is there anything you need yourself?", "माफ़ कीजिए। मैं कोई जानकारी नहीं दूँगी। क्या आपको खुद कोई मदद चाहिए?"),
    "open_choice": ("Is this about a problem with your product, or about an order?", "यह product की किसी problem के बारे में है, या order के बारे में?"),
    "proof": ("Registering a product doesn't approve a claim by itself. I'll check your order first, and a specialist can say if proof is still needed.", "Product register करने से claim अपने आप approve नहीं होता। मैं पहले आपका order देखती हूँ, और proof चाहिए या नहीं, यह specialist बताएँगे।"),
    "ask_reported": ("What problem did you report with it?", "इसमें आपने कौन सी problem बताई थी?"),
    "none_open": ("I don't see an open replacement for your {model}.", "आपके {model} का कोई replacement अभी open नहीं दिख रहा।"),
    "access": ("You don't need an app or the keypad, you can say it slowly. Or should I get a specialist to help?", "App या keypad की ज़रूरत नहीं है, आप आराम से बोल सकते हैं। या मैं specialist से मदद करवाऊँ?"),
    "ask_symptom": ("What exactly is happening with it? For example no sound, not charging, or not connecting.", "इसमें हो क्या रहा है? जैसे आवाज़ नहीं आती, charge नहीं होता, या connect नहीं होता।"),
    "ask_symptom2": ("Tell me what happens when you try to use it.", "जब आप इसे चलाते हैं, तब क्या होता है?"),
    "ask_light": ("Is it not charging at all, or is only the light off?", "क्या यह charge ही नहीं हो रहा, या सिर्फ़ light नहीं जल रही?"),
    "ask_connection": ("Is it not connecting to your phone over Bluetooth, or is the voice breaking on calls?", "क्या यह phone के Bluetooth से connect नहीं हो रहा, या call पर आवाज़ कट रही है?"),
    "ask_main_issue": ("I heard {issues}. Which one is the main problem?", "मैंने सुना: {issues}। इनमें मुख्य problem कौन सी है?"),
    "unsupported": ("That's a {part} problem, and I can't check cover for that myself. Should I raise it with a specialist?", "यह {part} की problem है, और इसका cover मैं खुद check नहीं कर सकती। क्या मैं इसे specialist को भेज दूँ?"),
    "symptom_stop": ("I don't want to guess the problem. Should I raise a ticket so a specialist can understand it properly?", "मैं problem का अंदाज़ा नहीं लगाना चाहती। क्या मैं ticket बना दूँ, ताकि specialist इसे ठीक से समझे?"),
    "in_transit": ("Your {model} is on the way.", "आपका {model} रास्ते में है।"),
    "in_transit_due": ("Your {model} is on the way. It's expected on {day}.", "आपका {model} रास्ते में है। {day} तक आने की उम्मीद है।"),
    "cancelled": ("Your {model} order was cancelled, so there's nothing to replace on it.", "आपका {model} वाला order cancel हो चुका है, इसलिए उस पर replacement नहीं हो सकता।"),
    "cancelled_status": ("Your {model} order was cancelled.", "आपका {model} वाला order cancel हो चुका है।"),
    "cancelled_on": ("It was cancelled on {day}.", "यह {day} को cancel हुआ था।"),
    "delivered": ("Your {model} was delivered on {day}.", "आपका {model} {day} को deliver हुआ था।"),
    "status_unknown": ("I can see your {model} order, but not its current status. Should I ask a specialist to check?", "आपका {model} वाला order दिख रहा है, पर उसका अभी का status नहीं। क्या मैं specialist से check करवाऊँ?"),
    "status_unknown_short": ("I can't see the status of your other order right now.", "आपके दूसरे order का status मुझे अभी नहीं दिख रहा।"),
    "not_delivered_claim": ("I can only check a replacement after it's delivered.", "Replacement मैं delivery के बाद ही check कर सकती हूँ।"),
    # decision
    "eligible": ("Good news, your {model} is covered. Would you like a free replacement?", "अच्छी खबर है, आपका {model} warranty में cover है। क्या आप free replacement चाहेंगे?"),
    "expired": ("I'm sorry, the warranty on your {model} ended on {day}, so I can't book a free replacement. Would you like me to raise a ticket for a specialist to review it?", "माफ़ कीजिए, आपके {model} की warranty {day} को खत्म हो गई थी, इसलिए मैं free replacement book नहीं कर सकती। क्या मैं specialist के लिए ticket बना दूँ?"),
    "expired_nodate": ("I'm sorry, the warranty on your {model} has ended, so I can't book a free replacement. Would you like me to raise a ticket for a specialist?", "माफ़ कीजिए, आपके {model} की warranty खत्म हो चुकी है, इसलिए मैं free replacement book नहीं कर सकती। क्या मैं specialist के लिए ticket बना दूँ?"),
    "not_covered": ("I'm sorry, the check came back as not covered for {issue}, so I can't book a free replacement. Would you like a specialist to review it?", "माफ़ कीजिए, {issue} warranty में cover नहीं है, इसलिए मैं free replacement book नहीं कर सकती। क्या आप चाहेंगे कि specialist इसे देखे?"),
    "needs_review": ("The check didn't confirm cover either way, so I can't book a replacement yet. Would you like a specialist to review it?", "Check से cover की पुष्टि नहीं हुई, इसलिए मैं अभी replacement book नहीं कर सकती। क्या आप चाहेंगे कि specialist इसे देखें?"),
    "existing": ("You already have a replacement open for this. The number is {ref}.", "इसके लिए आपका replacement पहले से open है। नंबर है {ref}।"),
    "existing_pickup": ("Pickup is planned for {when}.", "Pickup {when} को तय है।"),
    "existing_none_new": ("I haven't created a new one.", "मैंने नया request नहीं बनाया है।"),
    "no_exception": ("I understand, but I can't override the warranty decision. A specialist can review it. Should I raise a ticket?", "मैं समझती हूँ, लेकिन warranty का फ़ैसला मैं नहीं बदल सकती। Specialist इसे देख सकते हैं। Ticket बना दूँ?"),
    "declined": ("No problem, I won't book anything. Is there anything else?", "कोई बात नहीं, मैं कुछ book नहीं करूँगी। और कुछ मदद चाहिए?"),
    # slots
    "slots": ("Pickup is available {options}. Which one suits you?", "Pickup इन समय पर हो सकता है: {options}। आपको कौन सा ठीक रहेगा?"),
    "slots_more": ("There are more dates if none of these work.", "अगर ये ठीक न हों तो और तारीखें भी हैं।"),
    "slot_missing": ("There's no pickup {asked}. What's available is {options}. Which one suits you?", "{asked} pickup नहीं है। ये मिल सकते हैं: {options}। आपको कौन सा ठीक रहेगा?"),
    "which_slot": ("On {day} you can choose {slots}. Which one?", "{day} को {slots} मिल सकता है। कौन सा रखूँ?"),
    "which_day": ("Which day would you like for the {slot} pickup? I have {days}.", "{slot} का pickup किस दिन रखूँ? {days} मिल सकता है।"),
    "no_pickup": ("The replacement is approved, but our courier doesn't pick up from your pincode. Should I raise a ticket so a specialist can arrange another way?", "Replacement तो हो सकता है, पर आपके pincode से courier pickup नहीं करता। क्या मैं ticket बना दूँ, ताकि specialist दूसरा तरीका देखें?"),
    "no_slots_now": ("There are no pickup slots open right now. Should I raise a ticket so a specialist can arrange it?", "अभी कोई pickup slot खाली नहीं है। क्या मैं ticket बना दूँ, ताकि specialist इसे arrange करें?"),
    "slot_gone": ("Sorry, that slot was just taken, so nothing is booked yet.", "माफ़ कीजिए, वो slot अभी-अभी भर गया, इसलिए कुछ book नहीं हुआ है।"),
    "terms_changed": ("The pickup details have been refreshed, so let me confirm once more.", "Pickup की जानकारी अभी update हुई है, इसलिए एक बार फिर confirm कर लेती हूँ।"),
    "recap": ("Your {model}, {issue}. Free replacement, pickup on {day}, {window}. Should I book that pickup?", "आपका {model}, problem {issue}। Free replacement, pickup {day}, {window}। क्या मैं यह pickup book कर दूँ?"),
    "consent_unclear": ("Just to be sure, should I book it? Please say yes or no.", "पक्का करने के लिए, क्या मैं इसे book कर दूँ? हाँ या नहीं बोलिए।"),
    "take_time": ("Take your time. I haven't booked anything. Tell me when you're ready.", "आराम से सोच लीजिए। मैंने कुछ book नहीं किया है। जब तैयार हों, बता दीजिए।"),
    # booking results
    "booked": ("Your replacement is booked. The number is {ref}. Pickup is on {day}, {window}.", "आपका replacement book हो गया है। नंबर है {ref}। Pickup {day}, {window} के बीच होगा।"),
    "booked_tail": ("Would you like me to repeat the number?", "क्या मैं नंबर दोहरा दूँ?"),
    "pickup_is": ("Your pickup is confirmed for {day}, {window}.", "आपका pickup {day}, {window} के लिए confirm है।"),
    "no_eta": ("I don't have a delivery date for the new one yet.", "नया product कब पहुँचेगा, इसकी तारीख अभी मेरे पास नहीं है।"),
    "book_unknown": ("I can't confirm yet whether that booking went through. I won't submit it again.", "अभी booking की पुष्टि नहीं मिली है। मैं दोबारा book नहीं कर रही हूँ।"),
    "book_queued": ("The booking request is still being processed, so it isn't confirmed yet. I won't submit it again.", "Booking का request अभी process हो रहा है, इसलिए यह confirm नहीं है। मैं दोबारा submit नहीं करूँगी।"),
    "book_unknown_owner": ("Our team has to check it.", "हमारी team को इसे check करना होगा।"),
    "book_failed": ("The booking didn't go through, and nothing is booked. Should I raise a ticket for a specialist?", "Booking नहीं हो पाई, और कुछ book नहीं हुआ है। क्या मैं specialist के लिए ticket बना दूँ?"),
    "book_mismatch": ("The booking came back with different details, so I've stopped there. A specialist needs to check it.", "Booking की details अलग आई हैं, इसलिए मैंने यहीं रोक दिया है। Specialist को इसे देखना होगा।"),
    "not_submitted": ("I haven't booked anything yet.", "मैंने अभी कुछ book नहीं किया है।"),
    "writes_off": ("I can't make bookings right now. Nothing has been submitted.", "मैं अभी booking नहीं कर पा रही। कुछ submit नहीं हुआ है।"),
    "collection_unknown": ("I can't see whether the courier has collected it.", "Courier ने इसे ले लिया है या नहीं, यह मुझे नहीं दिख रहा।"),
    # assisted routes
    "esc_human": ("Sure, I'll get you to a specialist.", "ज़रूर, मैं आपको specialist तक पहुँचाती हूँ।"),
    "esc_angry_customer": ("I'm sorry you've had to deal with this. I'll get a specialist on it now.", "आपको इतनी परेशानी हुई, इसके लिए माफ़ कीजिए। मैं इसे अभी specialist को देती हूँ।"),
    "esc_damaged_on_arrival": ("I'm sorry it arrived damaged. A specialist will handle this.", "माफ़ कीजिए, product टूटा हुआ मिला। इसे specialist देखेंगे।"),
    "esc_wrong_item": ("I'm sorry you got the wrong product. A specialist will handle this.", "माफ़ कीजिए, आपको गलत product मिला। इसे specialist देखेंगे।"),
    "esc_refund_request": ("I can't approve refunds myself, but a specialist can look at it.", "Refund मैं खुद approve नहीं कर सकती, पर specialist इसे देख सकते हैं।"),
    "esc_change": ("I can't make that change from here, and I've left everything as it is. Should I ask a specialist to help?", "यह बदलाव मैं यहाँ से नहीं कर सकती, और मैंने कुछ बदला नहीं है। क्या मैं specialist से मदद करवाऊँ?"),
    "esc_docs": ("I can't send or receive documents on this call. Should I ask a specialist to help?", "इस call पर मैं documents भेज या ले नहीं सकती। क्या मैं specialist से मदद करवाऊँ?"),
    "ticket_phone": ("What mobile number should I put on the ticket?", "Ticket पर कौन सा मोबाइल नंबर लिखूँ?"),
    "ticket_confirm": ("I'll note this: {summary} Is that right?", "मैं यह लिख रही हूँ: {summary} क्या यह सही है?"),
    "ticket_fix": ("What should I change?", "इसमें क्या बदलूँ?"),
    "ticket_done": ("Your ticket number is {ref}.", "आपका ticket नंबर है {ref}।"),
    "ticket_callback": ("A specialist will call you {callback}.", "Specialist आपको {callback} call करेंगे।"),
    "ticket_nocallback": ("I don't have a callback time to give you.", "Callback का समय अभी मेरे पास नहीं है।"),
    "ticket_exists": ("You already have an open ticket for this, number {ref}.", "इसके लिए आपका ticket पहले से open है, नंबर {ref}।"),
    "ticket_failed": ("I couldn't create the ticket, so there's no ticket number.", "Ticket नहीं बन पाया, इसलिए कोई ticket नंबर नहीं है।"),
    "ticket_unknown": ("I can't confirm whether the ticket was created, so I won't give you a number.", "Ticket बना या नहीं, इसकी पुष्टि नहीं मिली, इसलिए मैं नंबर नहीं दे रही।"),
    "ticket_declined": ("Okay, I won't raise a ticket. Is there anything else?", "ठीक है, मैं ticket नहीं बनाऊँगी। और कुछ मदद चाहिए?"),
    "transfer": ("I'm connecting you now. Please stay on the line.", "मैं आपको connect कर रही हूँ। Line पर रहिए।"),
    "transfer_off": ("I can't connect you to a person on this line right now.", "अभी मैं इस line पर किसी से connect नहीं कर सकती।"),
    "transfer_failed": ("The transfer hasn't connected.", "Transfer connect नहीं हो पाया।"),
    "public_line": ("You can also call customer care on {number}.", "आप customer care को {number} पर भी call कर सकते हैं।"),
    "hazard": ("This may be a safety issue, so I'm treating it as urgent. If anyone is hurt or in danger, please call one one two.", "यह safety की बात हो सकती है, इसलिए मैं इसे urgent मान रही हूँ। अगर किसी को चोट लगी है या खतरा है, तो एक एक दो पर call कीजिए।"),
    # conversation
    "optout": ("Understood. I've noted that you don't want these calls. I can't confirm yet that the list is updated.", "समझ गई। मैंने लिख लिया है कि आपको ऐसे calls नहीं चाहिए। List में बदलाव की पुष्टि अभी मेरे पास नहीं है।"),
    "norecord": ("I can't change the recording setting from here. Would you rather speak to a person?", "Recording की setting मैं यहाँ से नहीं बदल सकती। क्या आप किसी व्यक्ति से बात करना चाहेंगे?"),
    "today": ("Today is {day}.", "आज {day} है।"),
    "bot": ("I'm an AI assistant, not a person.", "मैं एक AI assistant हूँ, इंसान नहीं।"),
    "language_other": ("I can speak English and Hindi. Which would you like, or should I find a person to help?", "मैं हिंदी और English बोल सकती हूँ। आप क्या चाहेंगे, या मैं किसी व्यक्ति से मदद करवाऊँ?"),
    "offtopic": ("I can only help with orders and replacements.", "मैं सिर्फ़ order और replacement में मदद कर सकती हूँ।"),
    "fee_free": ("The replacement and its pickup are free.", "Replacement और उसका pickup free है।"),
    "fee_unknown": ("I can't promise any amount or discount before the check.", "Check से पहले मैं कोई रकम या discount का वादा नहीं कर सकती।"),
    "marketplace": ("If you bought it elsewhere, a specialist can check your proof of purchase.", "अगर आपने कहीं और से खरीदा है, तो specialist आपका purchase proof देख सकते हैं।"),
    "waiting": ("Sure, take your time.", "जी, आराम से।"),
    "stopped": ("Okay, I've stopped. Nothing has been booked.", "ठीक है, मैंने रोक दिया। कुछ book नहीं हुआ है।"),
    "stopped_after": ("Okay, I won't do anything more. An earlier request was already sent, so stopping now doesn't cancel it.", "ठीक है, मैं आगे कुछ नहीं करूँगी। पहले वाला request भेजा जा चुका है, इसलिए अभी रोकने से वो cancel नहीं होता।"),
    "yes_no": ("Is that a yes or a no?", "हाँ या नहीं?"),
    "didnt_catch": ("Sorry, I didn't catch that.", "माफ़ कीजिए, मैं समझ नहीं पाई।"),
    "anything_else": ("Is there anything else?", "और कुछ मदद चाहिए?"),
    "next_item": ("Shall we look at your {model} next?", "अब आपका {model} देखें?"),
    "bye": ("Thank you for calling. Take care.", "Call करने के लिए धन्यवाद। अपना ध्यान रखिए।"),
    "safe_fallback": ("Sorry, something went wrong on my side. Could you say that again?", "माफ़ कीजिए, मेरी तरफ़ कुछ गड़बड़ हुई। क्या आप फिर से बोलेंगे?"),
    "no_session": ("Sorry, I can't open this call properly. Please try calling again.", "माफ़ कीजिए, यह call ठीक से नहीं खुल पाई। कृपया दोबारा call कीजिए।"),
    "offer_human": ("Should I get a specialist to help?", "क्या मैं specialist से मदद करवाऊँ?"),
}  # fmt: skip


def say(key: str, lang: str, **values: Any) -> str:
    return T[key][lang == "hi"].format(**values)


def day(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso)
    return f"{_DAYS[lang][d.weekday()]}, {d.day} {_MONTHS[lang][d.month - 1]}"


def day_year(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {_MONTHS[lang][d.month - 1]} {d.year}"


def _part(hour: int, pm: bool) -> str:
    return "शाम" if pm and 5 <= hour < 12 else "दोपहर" if pm else "सुबह"


def window(text: str, lang: str) -> str:
    if lang != "hi":
        return text
    m = re.fullmatch(r"(\d{1,2})(?::(\d\d))? ?(AM|PM) to (\d{1,2})(?::(\d\d))? ?(AM|PM)", text)
    if not m:
        return text
    a, b = int(m[1]), int(m[4])
    am, bm = f":{m[2]}" if m[2] else "", f":{m[5]}" if m[5] else ""
    return f"{_part(a, m[3] == 'PM')} {a}{am} बजे से {_part(b, m[6] == 'PM')} {b}{bm} बजे"


def callback(text: str, lang: str) -> str:
    m = re.fullmatch(r"(?:within|in) (\d+) (working )?(minute|hour|day)s?", text.strip(), re.I)
    if lang != "hi" or not m:
        return text.strip().lower()
    unit = {"minute": "मिनट", "hour": "घंटे", "day": "दिन"}[m[3].lower()]
    return f"{m[1]} {'working ' if m[2] else ''}{unit} के अंदर"


def reference(ref: str) -> str:
    """'ABC-0123' becomes 'A B C, 0 1 2 3': one character at a time with one grouping pause."""
    return ", ".join(" ".join(part) for part in ref.split("-"))


def join(items: list[str], lang: str) -> str:
    word = "या" if lang == "hi" else "or"
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


def join_and(items: list[str], lang: str) -> str:
    word = "और" if lang == "hi" else "and"
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


def options(slots: list[dict[str, str]], lang: str, limit: int = 3) -> tuple[str, bool]:
    """Group by date so the caller hears a few short choices."""
    days = list(dict.fromkeys(s["date"] for s in slots))
    parts = []
    for d in days[:limit]:
        names = [SLOT[lang][s["slot"]] for s in slots if s["date"] == d]
        parts.append(f"{day(d, lang)} {join(names, lang)}" if lang == "hi" else f"on {day(d, lang)}, {join(names, lang)}")
    return "; ".join(parts), len(days) > limit


_MARKUP = re.compile(r"[{}\[\]<>`*#_|\\]|https?://|\b(?:null|undefined|None|True|False|HTTP|JSON)\b|\b[A-Z]{3,}_[A-Z_]+\b")


def problems(text: str, *, verified: bool, private: list[str], proven_refs: set[str], effects: set[str]) -> list[str]:
    """Final claim check before text-to-speech. Returns reasons to block the sentence."""
    bad = []
    if _MARKUP.search(text):
        bad.append("markup")
    if not verified and any(p and p.lower() in text.lower() for p in private):
        bad.append("disclosure_before_verification")
    for m in re.finditer(r"\b(R P L|T K T), ((?:\d ?)+)", text):
        if f"{m[1].replace(' ', '')}-{m[2].replace(' ', '')}" not in proven_refs:
            bad.append("unproven_reference")
    if re.search(r"replacement is booked|replacement book हो गया", text) and "book" not in effects:
        bad.append("unproven_booking")
    if re.search(r"(?:Your ticket number is|आपका ticket नंबर है)", text) and "ticket" not in effects:
        bad.append("unproven_ticket")
    return bad
