# Setting up Bolna

Based on the public documentation read on 23 December 2026. Not yet run against a live account.

## 1. Before you start

- The gateway is running on a public https address. Bolna cannot reach a private one.
- You have a Bolna API key in your shell as `BOLNA_API_KEY`. Do not paste it into chat or files.

## 2. Register the gateway as the model

In Bolna: **Settings → Integrations → LLM → Custom LLM → Add model**

| Field | Value |
|---|---|
| Provider | Other (OpenAI-compatible) |
| Model name | `boat-gateway` |
| Endpoint URL | `https://<your gateway>/v1` |
| API key | The gateway token |
| Family | `gateway` |

## 3. Create the draft agent

```powershell
$env:GATEWAY_PUBLIC_URL = "https://<your gateway>"
```
```powershell
$env:TRANSFER_DESTINATION = "<staffed number>"
```
```powershell
.venv\Scripts\python -m boat_agent.bolna create
```

Read the dry run. Then:

```powershell
$env:ENABLE_BOLNA_CREATE = "true"
```
```powershell
.venv\Scripts\python -m boat_agent.bolna create --apply
```

It prints the agent id, reads the agent back and lists any difference. Keep the id as `BOLNA_AGENT_ID`.

To build it by hand instead, run `render` and copy these tabs:

| Tab | Setting |
|---|---|
| Agent | Welcome message and prompt from the output. Keep the `[session …]` line exactly as it is. |
| LLM | `boat-gateway` |
| Audio | Sarvam `saaras:v4`, Hindi. Sarvam `bulbul:v3`, Priya. |
| Engine | Interrupt after 1 word, endpointing 300 ms, delay 400 ms, no ambient noise, no backchannel |
| Call | Silence limit 30 s, call limit 600 s, one check-in at 12 s, voicemail off, model-decided hang-up off |
| Tools | Transfer call only. The six business tools run inside the gateway. `bolna/tools.contract.json` documents them. |
| Analytics | Webhook `https://<your gateway>/webhooks/bolna` |

## 4. Test, then attach a number

Use the web call in Bolna first. Work through "Live tests" in [readiness.md](readiness.md). Then:

```powershell
$env:ENABLE_BOLNA_CALLS = "true"
```
```powershell
.venv\Scripts\python -m boat_agent.bolna attach --phone-number-id <id> --apply
```

This connects an inbound number. Nothing in this project can place a call.

## 5. Update or roll back

`update --expect-name "<current name>" --apply` needs `ENABLE_BOLNA_UPDATE=true`. It refuses if the name does not match, saves a redacted backup in `var/bolna-backups/`, shows the difference and prints the version to go back to.

```powershell
.venv\Scripts\python -m boat_agent.bolna rollback --version <version id> --apply
```

## What Bolna cannot guarantee

| Limit | What the gateway does | What is left |
|---|---|---|
| No receipt that audio was heard | Accepts consent only if the full recap is in Bolna's history and enough time passed to say it | A caller could miss words on a bad line |
| No speaker labels | Asks again on anything but a clear yes | A clear "yes" from someone nearby would count |
| Webhooks are not signed | Accepts only Bolna's published addresses, and a webhook can never cause a booking | A proxy must pass the true client address |
| On a SIP trunk, an unanswered transfer ends the call | Creates and reads out the ticket before the transfer | The caller must phone again |
