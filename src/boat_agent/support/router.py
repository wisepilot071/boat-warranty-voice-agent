"""Loads the fitted router and turns one caller sentence into a proposal. It has no authority to act or to speak."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TOKEN = r"[\w\u0900-\u097f]+"  # noqa: S105


def clean(text: str) -> str:
    s = unicodedata.normalize("NFC", text).lower().replace("\u2019", "'").replace("don't", "do not").replace("won't", "will not").replace("can't", "can not").replace("n't", " not")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\u0900-\u097f]", " ", s)).strip()


@dataclass(frozen=True)
class Proposal:
    acts: frozenset[str] = frozenset()
    topic: str = "none"
    case: str | None = None
    lang: str | None = None
    lang_wanted: str | None = None
    scores: dict[str, float] = field(default_factory=dict)
    leaning: frozenset[str] = frozenset()


class Router:
    def __init__(self, folder: Path, encoder: Any = None) -> None:
        import joblib

        self.config: dict[str, Any] = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        blob = folder / "model.joblib"
        if hashlib.sha256(blob.read_bytes()).hexdigest() != self.config["model_sha256"]:  # joblib runs code on load, so check first
            raise ValueError("The router file does not match its recorded checksum")
        self.m = joblib.load(blob)
        self._encoder = encoder
        if self.config.get("encoder"):
            if encoder is None:
                raise ValueError("This router needs its sentence encoder")
            self._mean = self.m["encoder_mean"]

    def vectors(self, texts: list[str]) -> Any:
        """Word and letter patterns, plus sentence meaning when the router was fitted with the encoder."""
        x = self.m["features"].transform([clean(t) for t in texts])
        if not self.config.get("encoder"):
            return x
        from scipy.sparse import csr_matrix, hstack

        return hstack([x, csr_matrix((self._encoder(texts) - self._mean) * self.config["encoder_scale"])]).tocsr()

    def propose(self, text: str) -> Proposal:
        # The complaint or the request is usually one clause. Scoring clauses too keeps the rest of the turn from hiding it.
        parts = [c.strip() for c in re.split(r"[.!?\u0964]+", text) if len(clean(c).split()) >= 2] or [text]
        block = self.vectors([text, *parts])
        x, rows = block[0], [block[i + 1] for i in range(len(parts))]
        t, scores = self.config["thresholds"], {}
        acts = set()
        for act, clf in self.m["acts"].items():
            scores[act] = float(clf.predict_proba(block)[:, 1].max())
            if scores[act] >= t["acts"][act]:
                acts.add(act)

        def best(head: str, row: Any) -> tuple[str, float]:
            p = self.m[head].predict_proba(row)[0]
            i = int(p.argmax())
            return str(self.m[head].classes_[i]), float(p[i])

        found = [b for b in (best("topic", r) for r in rows) if b[0] != "none"]
        topic, ps = max(found, key=lambda b: b[1]) if found else ("none", 1.0)
        known = [b for b in (best("case", r) for r in rows) if b[0] != "none"]
        case, pc = max(known, key=lambda b: b[1]) if known else ("none", 1.0)
        lang, pl = best("lang", x)
        want, pw = best("want", x)
        scores |= {"topic": ps, "case": pc, "lang": pl, "want": pw}
        words = len(clean(text).split())
        near = frozenset(a for a, v in scores.items() if a in t["acts"] and v >= 0.45 * t["acts"][a])
        return Proposal(frozenset(acts), topic if ps >= t["topic"] else "none", case if pc >= t["case"] and case != "none" else None,
                        lang if pl >= t["lang"] and words >= t["lang_min_words"] else None, want if "lang_request" in acts and want != "none" and pw >= t["want"] else None, scores, near)  # fmt: skip
