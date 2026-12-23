"""Fine-tune the multilingual sentence encoder on the train labels, mainly so Roman-script Hindi is understood.

python training/finetune_encoder.py <encoder folder>
One sentence group in seven is held back from this step. The router takes its thresholds only from those groups.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import labels as L  # noqa: E402

from boat_agent.support.router import clean  # noqa: E402

OUT, SEED, EPOCHS, BATCH = HERE / "artifacts" / "encoder-v3", 5, 4, 32
PARTIAL = {"human_request", "withdraw", "lang_request", "bot_question"}


def group_of(d: dict) -> str:
    return d.get("group") or (d["family"] if not d["family"].startswith("add") else clean(d["text"]))


def held(d: dict) -> bool:
    """Stable choice by group. Supplied families all stay in training, their held-out check is the validation split."""
    g = group_of(d)
    return d["family"].startswith("add") and int(hashlib.sha256(g.encode()).hexdigest(), 16) % 7 == 0


def main() -> None:
    torch.manual_seed(SEED)
    rng = random.Random(SEED)
    torch.cuda.set_per_process_memory_fraction(0.8)
    rows = [d for d in map(json.loads, (HERE / "derived/turns.jsonl").read_text(encoding="utf-8").splitlines()) if d["split"] == "train"]
    tr, dev = [d for d in rows if not held(d)], [d for d in rows if held(d)]
    tok = AutoTokenizer.from_pretrained(sys.argv[1])
    enc = AutoModel.from_pretrained(sys.argv[1]).cuda().train()
    heads = torch.nn.ModuleDict({"acts": torch.nn.Linear(384, len(L.ACTS)), "topic": torch.nn.Linear(384, len(L.TOPICS))}).cuda()
    size: dict[str, int] = {}
    for d in tr:
        size[group_of(d)] = size.get(group_of(d), 0) + 1

    def tensors(part: list[dict]) -> tuple:
        b = tok(["query: " + d["text"] for d in part], padding=True, truncation=True, max_length=80, return_tensors="pt").to("cuda")
        y = torch.tensor([[float(a in d["acts"]) for a in L.ACTS] for d in part], device="cuda")
        m = torch.tensor([[float(d.get("known", "both") != "topic" or a in PARTIAL) for a in L.ACTS] for d in part], device="cuda")
        t = torch.tensor([L.TOPICS.index(d["topic"]) if d.get("known", "both") != "acts" or d["topic"] != "none" else -100 for d in part], device="cuda")
        w = torch.tensor([size.get(group_of(d), 1) ** -0.5 for d in part], device="cuda")
        return b, y, m, t, w

    def forward(b: dict) -> tuple:
        h = enc(**b).last_hidden_state
        k = b["attention_mask"].unsqueeze(-1)
        v = torch.nn.functional.normalize((h * k).sum(1) / k.sum(1), dim=1) * 12
        v = torch.nn.functional.dropout(v, 0.1, enc.training)
        return heads["acts"](v), heads["topic"](v)

    def loss(part: list[dict]) -> torch.Tensor:
        b, y, m, t, w = tensors(part)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            a, p = forward(b)
        bce = torch.nn.functional.binary_cross_entropy_with_logits(a.float(), y, pos_weight=torch.full((len(L.ACTS),), 4.0, device="cuda"), reduction="none")
        ce = torch.nn.functional.cross_entropy(p.float(), t, ignore_index=-100, reduction="none")
        return ((bce * m).mean(1) * w).sum() / w.sum() * 4 + (ce * w).sum() / w.sum()

    def dev_loss() -> float:
        enc.eval()
        with torch.no_grad():
            v = float(np.mean([float(loss(dev[k : k + 64])) for k in range(0, len(dev), 64)]))
        enc.train()
        return v

    steps = EPOCHS * (len(tr) // BATCH + 1)
    opt = torch.optim.AdamW([{"params": enc.parameters(), "lr": 4e-5}, {"params": heads.parameters(), "lr": 2e-3}], weight_decay=0.01)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 80) * max(0.05, 1 - s / steps))
    log, best, start = [{"epoch": 0, "held_loss": round(dev_loss(), 4)}], 9e9, time.time()
    for e in range(1, EPOCHS + 1):
        rng.shuffle(tr)
        total = 0.0
        for k in range(0, len(tr), BATCH):
            v = loss(tr[k : k + BATCH])
            v.backward()
            torch.nn.utils.clip_grad_norm_(enc.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            total += float(v.detach())
        d = dev_loss()
        log.append({"epoch": e, "train_loss": round(total / (len(tr) // BATCH + 1), 4), "held_loss": round(d, 4), "seconds": round(time.time() - start)})
        print(log[-1], flush=True)
        if d < best:
            best = d
            enc.save_pretrained(OUT)
            tok.save_pretrained(OUT)
    (HERE / "reports/encoder_training.json").write_text(json.dumps({"base": "intfloat/multilingual-e5-small", "train_rows": len(tr), "held_rows": len(dev), "steps": steps, "best_held_loss": round(best, 4), "log": log, "sha256": hashlib.sha256((OUT / "model.safetensors").read_bytes()).hexdigest()}, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
