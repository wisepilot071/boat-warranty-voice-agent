"""Local multilingual sentence encoder (intfloat/multilingual-e5-small, MIT licence). CPU only, no network at run time."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


class Encoder:
    def __init__(self, folder: str | Path) -> None:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._t = torch
        self._tok: Any = AutoTokenizer.from_pretrained(str(folder), local_files_only=True)
        self._m: Any = AutoModel.from_pretrained(str(folder), local_files_only=True).eval()
        self._seen: dict[str, Any] = {}

    def __call__(self, texts: list[str]) -> Any:
        import numpy as np

        new = [t for t in dict.fromkeys(texts) if t not in self._seen]
        for k in range(0, len(new), 64):
            part = new[k : k + 64]
            b = self._tok(["query: " + t for t in part], padding=True, truncation=True, max_length=96, return_tensors="pt")
            with self._t.inference_mode():
                h = self._m(**b).last_hidden_state
            w = b["attention_mask"].unsqueeze(-1)
            v = self._t.nn.functional.normalize((h * w).sum(1) / w.sum(1), dim=1).numpy()
            if len(self._seen) > 20000:
                self._seen.clear()
            self._seen.update(zip(part, v, strict=True))
        return np.stack([self._seen[t] for t in texts])
