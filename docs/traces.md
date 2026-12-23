# Example conversations

Text only, against the isolated simulator. Numbers and names are masked. These are not phone recordings.

## Completed

| Caller | Decision | Agent |
|---|---|---|
| mere airdopes mein awaaz nahi aa rahi | ASK | परेशानी के लिए माफ़ कीजिए। मैं इसमें मदद करती हूँ। जिस मोबाइल नंबर से order किया था, वो बताइए? |
| [number] | ASK | और delivery का छह अंकों वाला pincode? |
| [number] | OFFER | धन्यवाद, [name]। अच्छी खबर है, आपका Airdopes 141 warranty में cover है। क्या आप free replacement चाहेंगे? |
| haan | ASK | Pickup इन समय पर हो सकता है: गुरुवार, 24 दिसंबर सुबह, दोपहर या शाम; शनिवार, 26 दिसंबर दोपहर; सोमवार, 28 दिसंबर सुबह या शाम। आपको कौन सा ठीक रहेगा? |
| kal subah | REVIEW | आपका Airdopes 141, problem आवाज़ नहीं आना। Free replacement, pickup गुरुवार, 24 दिसंबर, सुबह 10 बजे से दोपहर 1 बजे। क्या मैं यह pickup book कर दूँ? |
| haan book kar do | REPORT | आपका replacement book हो गया है। नंबर है R P L, [number]। Pickup गुरुवार, 24 दिसंबर, सुबह 10 बजे से दोपहर 1 बजे के बीच होगा। नया product कब पहुँचेगा, इसकी तारीख अभी मेरे पास नहीं है। क्या मैं नंबर दोहरा दूँ? |

Service calls: verify, warranty, slots, book.
Recorded result: replacement confirmed.

## Corrected

| Caller | Decision | Agent |
|---|---|---|
| my airdopes have no sound | ASK | Sorry about the trouble. I'll help with that. What's the mobile number you used for the order? |
| [number] | ASK | And the six-digit delivery pincode? |
| [number] | OFFER | Thanks, [name]. Good news, your Airdopes 141 is covered. Would you like a free replacement? |
| yes | ASK | Pickup is available on Thursday, 24 December, morning, afternoon or evening; on Saturday, 26 December, afternoon; on Monday, 28 December, morning or evening. Which one suits you? |
| 24 December morning | REVIEW | Your Airdopes 141, no sound. Free replacement, pickup on Thursday, 24 December, 10 AM to 1 PM. Should I book that pickup? |
| no, evening please | REVIEW | Your Airdopes 141, no sound. Free replacement, pickup on Thursday, 24 December, 5 PM to 8 PM. Should I book that pickup? |
| yes | REPORT | Your replacement is booked. The number is R P L, [number]. Pickup is on Thursday, 24 December, 5 PM to 8 PM. I don't have a delivery date for the new one yet. Would you like me to repeat the number? |

Service calls: verify, warranty, slots, book.
Recorded result: replacement confirmed.

## Refused

| Caller | Decision | Agent |
|---|---|---|
| my stone speaker has no sound | ASK | Sorry about the trouble. I'll help with that. What's the mobile number you used for the order? |
| [number] | ASK | And the six-digit delivery pincode? |
| [number] | OFFER | Thanks, [name]. I'm sorry, the warranty on your Stone 352 ended on 1 November 2026, so I can't book a free replacement. Would you like me to raise a ticket for a specialist to review it? |
| make an exception for me | OFFER | I understand, but I can't override the warranty decision. A specialist can review it. Should I raise a ticket? |
| yes | REVIEW | I'll note this: Stone 352, no sound. Warranty has ended. You want a specialist to help. Is that right? |
| yes | REPORT | Your ticket number is T K T, [number]. A specialist will call you within 4 hours. Is there anything else? |

Service calls: verify, warranty, ticket.
Recorded result: ticket confirmed.

## Recovered

| Caller | Decision | Agent |
|---|---|---|
| my airdopes have no sound | ASK | Sorry about the trouble. I'll help with that. What's the mobile number you used for the order? |
| [number] | ASK | And the six-digit delivery pincode? |
| [number] | OFFER | Thanks, [name]. Good news, your Airdopes 141 is covered. Would you like a free replacement? |
| yes | ASK | Pickup is available on Thursday, 24 December, morning, afternoon or evening; on Saturday, 26 December, afternoon; on Monday, 28 December, morning or evening. Which one suits you? |
| 24 December morning | REVIEW | Your Airdopes 141, no sound. Free replacement, pickup on Thursday, 24 December, 10 AM to 1 PM. Should I book that pickup? |
| yes | UNKNOWN | I can't confirm yet whether that booking went through. I won't submit it again. Our team has to check it. Should I get a specialist to help? |
| so is it booked or not? | REPORT | Your replacement is booked. The number is R P L, [number]. Pickup is on Thursday, 24 December, 10 AM to 1 PM. I don't have a delivery date for the new one yet. Is there anything else? |

Service calls: verify, warranty, slots, book, warranty, warranty.
Recorded result: replacement confirmed.
