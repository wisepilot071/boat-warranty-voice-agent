# Training and support flow

Commands run from the project folder. `PY` is a Python with the packages in `training/requirements.txt`. `ENC` is a folder holding `intfloat/multilingual-e5-small`. `BASE` is a folder holding `Qwen/Qwen3-0.6B`.

```bash
$PY training/prepare.py                       # audit and derived data, writes training/reports/audit.json
$PY training/train_router.py $ENC             # trains the caller-intent model on CPU, about a minute
export ENCODER_DIR=$ENC
$PY training/evaluate.py validation           # choose settings here only
$PY training/evaluate.py test                 # supplied held-out test
$PY training/evaluate.py challenge2           # locked independent calls
USE_HUB_KERNELS=NO $PY training/finetune.py $BASE sanity    # overfit check
USE_HUB_KERNELS=NO $PY training/finetune.py $BASE train     # dialogue fine-tune, 4 GB GPU
USE_HUB_KERNELS=NO $PY training/finetune.py $BASE compare   # base against fine-tuned, same inputs
$PY training/decision_table.py                # every C, P and X case
$PY -m pytest tests/test_support.py           # speech, handoff, failures, HTTP
$PY training/simulate.py                      # four example calls with event order
$PY training/simulate.py --call challenge2-020   # replay one challenge call turn by turn
```

Run it in the gateway: set `SUPPORT_ROUTER_DIR=training/artifacts/router-v3` and `SUPPORT_ENCODER_DIR=$ENC`, then ask for the model `boat-support`. `SUPPORT_ROUTER_DIR=rules` is the rollback to the behaviour before training. The model name `boat-gateway` is the original flow and is not affected.

## Labelling guide

A label needs evidence in the caller's own words in that turn. An angry call is not a request for a person.

| Label | Means | Does not mean |
|---|---|---|
| human_request | asks to speak to, or be passed to, a person now | a manager mentioned in a story |
| withdraw | does not want a person, or takes that back | not wanting to cancel |
| refuse_help | steps failed, were already done, or no more questions | simply being upset |
| hold | do not cancel, keep the order | declining a transfer |
| cancel_order, cancel_pickup | asks to cancel that exact thing | asking where a refund is |
| correction | replaces something said earlier | a new problem |
| repeat_contact | has reported it before | one late delivery |
| urgency, upset, abuse | time pressure, anger, insult | each other |
| lang_request | names the language they want | speaking another language |
| bot_question | asks if this is a machine | insulting the machine |

Topic is one of 15 problem types or `none`. It is set only when the sentence itself states the problem.

## What is not in this folder

The original ZIP is unpacked read-only in `training/package`. Failure drills, blocked outputs and the optional error examples are used in tests only. Validation, test and both challenge sets are never used to fit anything. Model files stay local and are ignored by git.
