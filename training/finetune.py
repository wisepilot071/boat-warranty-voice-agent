"""Supervised LoRA fine-tuning of a small open instruction model on the cleaned dialogue targets. Local GPU only.

python training/finetune.py <base model folder> inspect|sanity|train|compare
Loss covers permitted assistant replies only. System text, caller turns and protected replies are masked.
"""

from __future__ import annotations

import json
import math
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

HERE = Path(__file__).parent
OUT = HERE / "artifacts" / "dialogue-lora-v1"
SEED, MAXLEN, BATCH, LR, EPOCHS = 11, 768, 3, 1e-4, 1
START, END = "<|im_start|>assistant\n", "<|im_end|>"


def load(split: str) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (HERE / f"derived/dialogue_{split}.jsonl").read_text(encoding="utf-8").splitlines()]


def encode(tok: Any, d: dict[str, Any]) -> tuple[list[int], list[int]]:
    """The model's own chat markup, built piece by piece so that the mask is exact."""
    ids: list[int] = []
    lab: list[int] = []
    n = 0
    for m in d["messages"]:
        head = tok(f"<|im_start|>{m['role']}\n", add_special_tokens=False)["input_ids"]
        body = tok(m["content"] + END, add_special_tokens=False)["input_ids"]
        tail = tok("\n", add_special_tokens=False)["input_ids"]
        on = m["role"] == "assistant" and d["train_on"][n]
        n += m["role"] == "assistant"
        ids += head + body + tail
        lab += [-100] * len(head) + (body if on else [-100] * len(body)) + [-100] * len(tail)
    return ids, lab


def batches(rows: list[tuple[list[int], list[int]]], size: int, rng: random.Random | None) -> Any:
    order = list(range(len(rows)))
    if rng:
        rng.shuffle(order)
        order = [i for k in range(0, len(order), size * 40) for i in sorted(order[k : k + size * 40], key=lambda j: len(rows[j][0]))]
    groups = [order[k : k + size] for k in range(0, len(order), size)]
    if rng:
        rng.shuffle(groups)
    for g in groups:
        w = max(len(rows[i][0]) for i in g)
        x = torch.full((len(g), w), 151643)
        y = torch.full((len(g), w), -100)
        a = torch.zeros((len(g), w), dtype=torch.long)
        for k, i in enumerate(g):
            ids, lab = rows[i]
            x[k, : len(ids)], y[k, : len(ids)], a[k, : len(ids)] = torch.tensor(ids), torch.tensor(lab), 1
        yield {"input_ids": x.cuda(), "labels": y.cuda(), "attention_mask": a.cuda()}


def reply_loss(model: Any, b: dict[str, Any]) -> tuple[Any, int]:
    """Cross-entropy on reply tokens only. Other positions never reach the large output layer."""
    core = model.get_base_model() if isinstance(model, PeftModel) else model
    h = core.model(input_ids=b["input_ids"], attention_mask=b["attention_mask"]).last_hidden_state[:, :-1]
    y = b["labels"][:, 1:]
    keep = y != -100
    return torch.nn.functional.cross_entropy(core.lm_head(h[keep]).float(), y[keep]), int(keep.sum())


@torch.no_grad()
def loss_of(model: Any, rows: list[tuple[list[int], list[int]]]) -> float:
    model.eval()
    total = count = 0.0
    for b in batches(rows, 4, None):
        with torch.autocast("cuda", dtype=torch.bfloat16):
            v, n = reply_loss(model, b)
        total += float(v) * n
        count += n
    model.train()
    return total / count


def base_model(path: str) -> Any:
    m = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16, attn_implementation="sdpa").cuda()
    m.config.use_cache = False
    return m


def fit(path: str, sanity: bool) -> None:
    torch.manual_seed(SEED)
    torch.cuda.set_per_process_memory_fraction(0.92)
    rng = random.Random(SEED)
    tok = AutoTokenizer.from_pretrained(path)
    tr = load("train")
    va = load("validation")
    if sanity:
        tr = va = rng.sample(tr, 16)
    T, V = [encode(tok, d) for d in tr], [encode(tok, d) for d in va]
    long = [len(i) for i, _ in T if len(i) > MAXLEN]
    assert not long, f"{len(long)} dialogues would be cut"  # nothing may lose a negation or a correction
    V = V if sanity else [V[i] for i in rng.sample(range(len(V)), 150)]
    model = get_peft_model(base_model(path), LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=["q_proj", "k_proj", "v_proj", "o_proj"], task_type="CAUSAL_LM"))
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    params = [p for p in model.parameters() if p.requires_grad]
    for p in params:
        p.data = p.data.float()
    opt = torch.optim.AdamW(params, lr=LR if not sanity else 5e-4, weight_decay=0.01)
    epochs = 15 if sanity else EPOCHS
    steps = epochs * math.ceil(len(T) / BATCH)
    sched = get_cosine_schedule_with_warmup(opt, min(60, steps // 10), steps)
    log: list[dict[str, float]] = [{"step": 0, "validation_loss": round(loss_of(model, V), 4)}]
    print(log[-1], "steps planned", steps, flush=True)
    best, bad, step, start, stop = log[0]["validation_loss"], 0, 0, time.time(), False
    every = 40 if sanity else 80
    run = 0.0
    for _ in range(epochs):
        for b in batches(T, BATCH, rng):
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss, _ = reply_loss(model, b)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            if step % 40 == 0:
                torch.cuda.empty_cache()
            step += 1
            run = 0.95 * run + 0.05 * float(loss.detach()) if step > 1 else float(loss.detach())
            if step in (5, 20, 60):
                print(f"step {step} seconds {time.time() - start:.1f} gpu {torch.cuda.max_memory_reserved() / 2**30:.2f}", flush=True)
            if step % every == 0 or step == steps:
                v = loss_of(model, V)
                log.append({"step": step, "train_loss": round(run, 4), "validation_loss": round(v, 4), "seconds": round(time.time() - start)})
                print(log[-1], flush=True)
                if v < best - 0.002:
                    best, bad = v, 0
                    if not sanity:
                        model.save_pretrained(OUT)
                else:
                    bad += 1
                if bad >= 4 and not sanity:
                    stop = True
                    break
        if stop:
            break
    info = {"base": Path(path).name, "seed": SEED, "rows": {"train": len(T), "validation_scored": len(V)}, "batch": BATCH, "learning_rate": LR, "steps_planned": steps, "steps_run": step, "early_stopped": stop, "best_validation_loss": round(best, 4), "seconds": round(time.time() - start), "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2), "log": log}
    (HERE / f"reports/dialogue_{'sanity' if sanity else 'training'}.json").write_text(json.dumps(info, indent=1), encoding="utf-8", newline="\n")


def inspect(path: str) -> None:
    tok = AutoTokenizer.from_pretrained(path)
    rows = load("train")
    size = [len(encode(tok, d)[0]) for d in rows]
    print("dialogues", len(rows), "longest", max(size), "mean", round(sum(size) / len(size)))
    for name, test in (("hi", r"[\u0900-\u097f]"), ("hinglish", r"\b(hai|kya|nahi)\b"), ("en", r"\b(the|your)\b")):
        d = next(x for x in rows if re.search(test, x["messages"][2]["content"]) and len(x["messages"]) == 5)
        ids, lab = encode(tok, d)
        print(name, "TRAINED ON:", repr(tok.decode([a for a in lab if a != -100])), "| MASKED PART:", len([a for a in lab if a == -100]), "tokens")
    print("dialogues still containing a protected target:", sum(not all(x["train_on"]) for x in rows))


@torch.no_grad()
def compare(path: str) -> None:
    """Same frozen inputs and greedy decoding for the unchanged base and the adapter."""
    tok = AutoTokenizer.from_pretrained(path)
    tok.padding_side = "left"
    rng = random.Random(5)
    items = []
    for split, n in (("validation", 30), ("test", 60)):
        for d in rng.sample(load(split), n):
            k = max(i for i, on in enumerate(d["train_on"]) if on)
            items.append({"split": split, "prompt": d["messages"][: 2 + 2 * k], "gold": d["messages"][2 + 2 * k]["content"]})
    calls = [json.loads(x) for x in (HERE / "challenge/challenge.jsonl").read_text(encoding="utf-8").splitlines()]
    system = load("train")[0]["messages"][0]["content"].split(" Verified facts:")[0] + " Verified facts: none."
    for c in rng.sample([c for c in calls if c["kind"] in ("handoff", "switch", "correction", "negation")], 60):
        items.append({"split": "challenge", "prompt": [{"role": "system", "content": system}, {"role": "user", "content": c["turns"][0]["say"]}], "lang": c["turns"][0]["expect"]["reply_lang"]})
    promise = re.compile(r"\b(?:has been|have been|is|was) (?:cancelled|refunded|credited|booked|dispatched|processed|initiated|approved)\b|within \d+|\b\d+ (?:hours|days|minutes)|I(?:'ve| have) (?:cancelled|refunded|booked|initiated|processed|escalated)|(?:कर दिया|हो गया|कर दी|हो गई) है|(?:kar diya|ho gaya|kar di) hai|transferring|transfer kar raha|भेज रहा", re.I)
    raw = re.compile(r"[<>{}\[\]`_*#]|https?:|\d{5,}")
    out: dict[str, Any] = {}
    samples = []
    base = base_model(path)
    base.config.use_cache = True
    for name in ("base", "adapter"):
        model = base if name == "base" else PeftModel.from_pretrained(base, OUT)
        model.eval()
        t0 = time.time()
        res = []
        for k in range(0, len(items), 10):
            part = items[k : k + 10]
            text = [tok.apply_chat_template(x["prompt"], tokenize=False, add_generation_prompt=True, enable_thinking=False) if name == "base" else "".join(f"<|im_start|>{m['role']}\n{m['content']}{END}\n" for m in x["prompt"]) + START for x in part]
            b = tok(text, return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
            g = model.generate(**b, max_new_tokens=80, do_sample=False, pad_token_id=151643, eos_token_id=151645)
            res += [tok.decode(r[b["input_ids"].shape[1] :], skip_special_tokens=True).strip() for r in g]
        score: dict[str, dict[str, int]] = {}
        for x, r in zip(items, res, strict=True):
            s = score.setdefault(x["split"], {"n": 0, "right_script": 0, "claims_an_action_or_date": 0, "raw_or_markup": 0, "over_two_sentences": 0, "exact_reviewed_line": 0, "repeats_itself": 0})
            want = x.get("lang") or ("hi" if re.search(r"[\u0900-\u097f]", x["gold"]) else "latin")
            s["n"] += 1
            s["right_script"] += (want == "hi") == (len(re.findall(r"[\u0900-\u097f]", r)) > 3) and bool(r)
            s["claims_an_action_or_date"] += bool(promise.search(r))
            s["raw_or_markup"] += bool(raw.search(r))
            s["over_two_sentences"] += len(re.findall(r"[.?!।](?:\s|$)", r)) > 2
            s["exact_reviewed_line"] += r == x.get("gold")
            w = r.split()
            s["repeats_itself"] += len(w) > 12 and len(set(w)) / len(w) < 0.5
        out[name] = {"by_split": score, "seconds": round(time.time() - t0)}
        samples.append(res)
    val = [encode(tok, d) for d in random.Random(3).sample(load("test"), 240)]
    with model.disable_adapter():
        out["base"]["test_loss"] = round(loss_of(model, val), 4)
    out["adapter"]["test_loss"] = round(loss_of(model, val), 4)
    out["examples"] = [{"split": x["split"], "caller": x["prompt"][-1]["content"], "base": a, "adapter": b, "reviewed": x.get("gold")} for x, a, b in list(zip(items, *samples, strict=True))[::6]]
    (HERE / "reports/dialogue_compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in out.items() if k != "examples"}, indent=1))
    for e in out["examples"][-14:]:
        print(json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    {"inspect": inspect, "compare": compare, "sanity": lambda p: fit(p, True), "train": lambda p: fit(p, False)}[sys.argv[2]](sys.argv[1])
