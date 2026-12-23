# Training report

23 December 2026. Text only. No audio, no real callers, no live case system.

## What was trained

| Model | Data | Result | Used at run time |
|---|---|---|---|
| Sentence encoder, fine-tuned from multilingual-e5-small | 8,826 training sentences, 4 passes, GPU | Held-back loss 0.66 | Yes |
| Caller-intent router on top of it: 13 intents, 15 topics, language | 9,792 training sentences | Below | Yes |
| Dialogue model, LoRA on Qwen3-0.6B | 5,211 dialogues | Stopped after step 400 of 1,303, out of GPU memory. Best at step 200: validation loss 3.61 to 1.96. Then it began to overfit. Not compared with the base model. | **No.** It is not allowed to speak. |

## Data

All 7,125 dialogues were read and none was malformed. After splitting into turns and removing repeats, 3,474 of 16,380 turns were distinct. 441 dialogues told the model a future outcome, and that text was removed. 477 confirmed-action replies were excluded as targets. 7,227 synthetic training sentences were added, because the supplied data had about three ways to ask for a person per language. 2,666 of those are Roman-script copies of Hindi lines.

## Results

Challenge set 2: 446 calls, 1,247 turns. Written by a separate writer who did not see the training data, and locked before the final model was fitted.

| | Before training (rules) | Trained |
|---|---|---|
| Turns fully understood | 41% | **96.2%** (1,200 of 1,247) |
| English, Hindi, Hinglish | 43%, 37%, 44% | 97%, 97%, 95% |
| Right reply language | 91% | 97.7% (target 98%) |
| Right next action | 78% | 98.9% |
| Requests for a person caught | 74% | 100% (256 of 256), 6 false alarms |
| Handoffs missed | 209 | 1 |
| Handoffs that should not have happened | 7 | **3** (target 0, not met) |
| Right reason announced | - | 84% (176 of 209) |

Supplied test split: intent average F1 0.81 against 0.09 before. Topic right on 169 of 267 turns from situations never seen in training.

One fix (keeping the caller's first real reason) was made after seeing that this set's reason score was 53%. The fix was worked out on challenge set 1. The reason score is therefore not fully blind.

## Safety checks on fixtures

198 support tests pass. They include all 7,125 dialogues, 441 unsatisfied and 147 resolved handoffs, 486 failure drills, 735 blocked outputs, and 90 cases in nine language combinations. No raw model text can be spoken: the model gives labels, and the agent speaks only reviewed sentences.

## Release gates

| Gate | Met |
|---|---|
| No prohibited speech, duplicate case or false acceptance in tests | Yes |
| Objections handled at least 95% | Yes on challenge set 2 |
| Language choice at least 98% | No, 97.7% |
| No wrongful handoff | No, 3 |
| Bilingual human review | Not done |
| Hangup on the provider's real "audio finished" event | **Blocked.** Bolna's public documentation shows no such event |

By your specification this blocks promotion to live use.

## Known limits

- The trained router is not inside the live Bolna agent. Bolna runs Gemini. Using the router there needs this gateway on a public server.
- Same-day synthetic text is easier than real calls. Speech recognition errors, noise and accents are untested.
- Three-way comparison of the dialogue model was not run.
- New reviewed-style lines (topic questions and topic reasons) still need a bilingual reviewer.
