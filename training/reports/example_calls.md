# Example calls from the trained flow

Text simulation with fake providers. No audio, no real cases.

### Solved without a handoff

1. **Caller:** Hi, my earbuds were delivered but the charging case is missing
2. **Agent:** I'm sorry. What exactly was missing, and do you have photos of the box?
3. **Caller:** Actually wait, I found it under the packing
4. **Agent:** I'm glad that's sorted. Is there anything else you need?
5. **Caller:** thanks, no need for a manager or anything
6. **Agent:** Of course. I won't send it on. Let's sort it out here.
7. **System:** call still open, disconnects sent: 0, cases sent: 0

### Angry caller, two languages, handed over

1. **Caller:** mera refund abhi tak nahi aaya
2. **Agent:** Itna wait karna pada, sorry. Refund ka reference mila tha ya sirf cancellation ka message?
3. **Caller:** Your service is stupid. I called three times about this refund
4. **Agent:** I hear you're upset, and I want to help. Please let's keep it respectful. What is still unresolved?
5. **Caller:** मुझे मैनेजर से बात करनी है
6. **Agent:** पैसे भेजना शुरू होना और बैंक में आना अलग बातें हैं। आखिरी संदेश में क्या लिखा है?
7. **Caller:** इससे कोई फ़ायदा नहीं हुआ, और सवाल मत पूछिए
8. **System:** case accepted, receipt matched
9. **Agent, final sentence:** पैसे वापस मिलने में देरी के बारे में आपकी बात सहायता टीम को भेज रही हूँ।
10. **System:** that exact audio finished, disconnect sent, call ended

### Refund answer lost

1. **Caller:** When will my refund reach my bank
2. **Agent:** I'm sorry you're still waiting. Did you get a refund reference, or only a cancellation message?
3. **System:** llm_timeout while a refund request is unfinished
4. **Agent:** I can't confirm the refund yet. We need to trace the first request before sending another.
5. **System:** call still open, disconnects sent: 0, cases sent: 0

### Case not accepted, so no announcement and no hangup

1. **Caller:** my refund has not come
2. **Agent:** I'm sorry you're still waiting. Did you get a refund reference, or only a cancellation message?
3. **Caller:** connect me to an agent
4. **Agent:** A started refund and money in the bank are two different things. What does your last message say?
5. **Caller:** that did not help, I want an agent now
6. **Agent:** I'm sorry, I couldn't confirm that the team received your case. Let's check its status.
7. **System:** call still open, disconnects sent: 0, cases sent: 1
