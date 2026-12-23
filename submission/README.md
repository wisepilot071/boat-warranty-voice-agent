# One pager: boAt warranty replacement voice agent

Sagar Choudhary, Mesa School. 23 December 2026. Mock API and mock customers. Not affiliated with boAt.

**Problem.** Every warranty call repeats the same checks: who is calling, which order, is it covered, when can a courier collect it.

**Agent.** Asha, on Bolna, handles the call in English, Hindi or Hinglish. She verifies the caller, checks the warranty, books a free pickup after a clear yes, or raises a ticket.

**Build.** Sarvam saaras v4 (listening), Gemini 3.1 Flash-Lite (thinking), Sarvam Bulbul v3 (speaking), six tools.

**Proof.** All 13 test scenarios passed in Bolna text chat, in 16 calls. Median reply 2.0 s, worst 11.0 s. Voice delay is not measured. The ticket cases failed at first and passed after a prompt fix; the other tests ran before that fix.

**Money.** About ₹1.63 lakh saved a month on 10,000 calls. This assumes 60% are resolved without a person and 3 minutes a call. Break-even is 30%. Volume, length and resolution rate are estimates.

**Limits.** No live phone transfer: the agent raises a ticket and promises a callback. The automatic hang-up is not confirmed.

| File | What it is |
|---|---|
| [prompt.md](prompt.md) | System prompt of the live agent |
| [tools.json](tools.json) | The six tools, without the class address and key |
| [test-log.md](test-log.md) | Test results |
| [test-log.csv](test-log.csv) | Tool calls, data and Bolna call IDs |
| [Pitch deck](https://wisepilot071.github.io/boat-warranty-voice-agent/pitch/) | 10 slides |
