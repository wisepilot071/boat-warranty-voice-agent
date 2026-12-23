"""Fit the multilingual router on the derived train split only. Thresholds come from validation, or from grouped
cross-validation inside train where validation has fewer than five positives.

python training/train_router.py <encoder folder>
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from joblib import Parallel, delayed
from scipy.sparse import csr_matrix, hstack
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_recall_fscore_support
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import FeatureUnion

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import labels as L  # noqa: E402
from finetune_encoder import held  # noqa: E402

from boat_agent.support.encoder import Encoder  # noqa: E402
from boat_agent.support.router import TOKEN, clean  # noqa: E402

OUT = HERE / "artifacts" / "router-v3"
SEED, SCALE = 7, 6.0


def features() -> FeatureUnion:
    return FeatureUnion([("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)), ("word", TfidfVectorizer(token_pattern=TOKEN, ngram_range=(1, 2), min_df=1, sublinear_tf=True))])


def lr(c: float = 4.0) -> LogisticRegression:
    return LogisticRegression(C=c, class_weight="balanced", max_iter=3000, random_state=SEED)


def pick(p: np.ndarray, y: np.ndarray) -> float:
    grid = np.arange(0.2, 0.86, 0.05)
    f = [f1_score(y, p >= t, zero_division=0) for t in grid]
    good = [t for t, v in zip(grid, f, strict=True) if v >= max(f) - 1e-9]
    return float(round(good[len(good) // 2], 2))


def main() -> None:
    start = time.time()
    data = [json.loads(x) for x in (HERE / "derived/turns.jsonl").read_text(encoding="utf-8").splitlines()]
    tr = [d for d in data if d["split"] == "train"]
    va = [d for d in data if d["split"] == "validation"]
    f = features()
    enc = Encoder(sys.argv[1])
    tuned = Path(sys.argv[1]).resolve() == (HERE / "artifacts/encoder-v3").resolve()
    cache = HERE / f"derived/embeddings{'-v3' if tuned else ''}.joblib"
    if cache.exists():
        enc._seen = joblib.load(cache)
    f.fit([clean(d["text"]) for d in tr])
    mean = enc([d["text"] for d in tr]).mean(0)

    def vec(texts: list[str]) -> Any:
        return hstack([f.transform([clean(t) for t in texts]), csr_matrix((enc(texts) - mean) * SCALE)]).tocsr()

    X, V = vec([d["text"] for d in tr]), vec([d["text"] for d in va])
    groups = np.array([d.get("group") or (d["family"] if not d["family"].startswith("add") else clean(d["text"])) for d in tr])
    # Repeated wrappers of one script line should not outweigh other lines.
    size = {g: (groups == g).sum() for g in set(groups)}
    w = np.array([1 / np.sqrt(size[g]) for g in groups])
    folds = list(GroupKFold(5).split(X, groups=groups))
    judged = np.ones(len(tr), dtype=bool)
    if tuned:  # the encoder has seen the other groups' labels, so only its held-back groups can set a threshold
        judged = np.array([held(d) for d in tr])
        folds = [(np.flatnonzero(~judged), np.flatnonzero(judged))]
    joblib.dump(enc._seen, cache)
    clause = [[c.strip() for c in re.split(r"[.!?\u0964]+", d["text"]) if len(clean(c).split()) >= 2] or [d["text"]] for d in va]
    acts, thresholds, report = {}, {}, {}
    for act in L.ACTS:
        # Topic-only sentences ask for no person, but whether they also cancel, correct or repeat is not labelled.
        use = np.array([d.get("known", "both") != "topic" or act in ("human_request", "withdraw", "lang_request", "bot_question") for d in tr])
        y, yv = np.array([act in d["acts"] for d in tr]), np.array([act in d["acts"] for d in va])
        cv = np.zeros(len(tr))
        fits = Parallel(n_jobs=5)(delayed(clone(lr()).fit)(X[a[use[a]]], y[a[use[a]]], sample_weight=w[a[use[a]]]) for a, _ in folds)
        for m, (_, b) in zip(fits, folds, strict=True):
            cv[b] = m.predict_proba(X[b])[:, 1]
        acts[act] = lr().fit(X[use], y[use], sample_weight=w[use])
        pv = np.array([max(acts[act].predict_proba(vec([t, *c]))[:, 1]) for t, c in zip([d["text"] for d in va], clause, strict=True)])
        use_val = not tuned and yv.sum() >= 30 and act not in ("human_request", "refuse_help", "withdraw")
        thresholds[act] = pick(pv, yv) if use_val else pick(cv[use & judged], y[use & judged])
        p, r, s, _ = precision_recall_fscore_support(y[use & judged], cv[use & judged] >= thresholds[act], average="binary", zero_division=0)
        report[act] = {"train_positive": int(y.sum()), "validation_positive": int(yv.sum()), "threshold": thresholds[act], "threshold_from": "validation" if use_val else "held-back groups" if tuned else "grouped cross-validation on train", "cv_precision": round(p, 3), "cv_recall": round(r, 3), "cv_f1": round(s, 3)}
    ti = np.array([i for i, d in enumerate(tr) if d.get("known", "both") != "acts" or d["topic"] != "none"])
    topic = lr(6).fit(X[ti], [tr[i]["topic"] for i in ti], sample_weight=w[ti])

    def top(head: LogisticRegression) -> list[tuple[str, float]]:
        out = []
        for parts in clause:
            p = head.predict_proba(vec(parts))
            c = [(str(head.classes_[int(r.argmax())]), float(r.max())) for r in p]
            c = [x for x in c if x[0] != "none"]
            out.append(max(c, key=lambda x: x[1]) if c else ("none", 1.0))
        return out

    guesses = top(topic)
    truth = [d["topic"] for d in va]
    if tuned:
        hi = [i for i in ti if judged[i]]
        part = lr(6).fit(X[[i for i in ti if not judged[i]]], [tr[i]["topic"] for i in ti if not judged[i]])
        pp = part.predict_proba(X[hi])
        guesses, truth = [(str(part.classes_[int(r.argmax())]), float(r.max())) for r in pp], [tr[i]["topic"] for i in hi]
    grid = [0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55]
    score = []
    for t in grid:
        guess = [k if v >= t else "none" for k, v in guesses]
        score.append(f1_score(truth, guess, average="macro", zero_division=0))
    # Case codes exist for train families only. Validation families are unseen, so every match there would be a false reason.
    case_y = [d["family"] if d["family"].startswith("C") and d["turn"] == 0 and d["topic"] != "none" else "none" for d in tr]
    case = lr(6).fit(X, case_y, sample_weight=w)
    wrong = [v for k, v in top(case) if k != "none"]
    case_t = float(round(min(0.95, max([0.5, *[v + 0.02 for v in wrong]])), 2))
    li = [i for i, d in enumerate(tr) if d["text_lang"]]
    lang = lr().fit(X[li], [tr[i]["text_lang"] for i in li])
    want = lr().fit(X, [d["lang_wanted"] or "none" for d in tr], sample_weight=w)
    lv = [i for i, d in enumerate(va) if d["text_lang"]]
    lang_acc = float(np.mean([a == va[i]["text_lang"] for a, i in zip(lang.predict(V[lv]), lv, strict=True)]))
    wv = [i for i, d in enumerate(va) if d["lang_wanted"]]
    want_acc = float(np.mean([a == va[i]["lang_wanted"] for a, i in zip(want.predict(V[wv]), wv, strict=True)]))
    OUT.mkdir(parents=True, exist_ok=True)
    joblib.dump({"features": f, "encoder_mean": mean, "acts": acts, "topic": topic, "case": case, "lang": lang, "want": want}, OUT / "model.joblib", compress=3)
    cfg = {"version": "router-v3", "seed": SEED, "sklearn": sklearn.__version__, "python": platform.python_version(), "rows": {"train": len(tr), "validation": len(va)}, "features": int(X.shape[1]), "encoder": "encoder-v3" if tuned else "intfloat/multilingual-e5-small", "encoder_sha256": hashlib.sha256((Path(sys.argv[1]) / "model.safetensors").read_bytes()).hexdigest(), "encoder_scale": SCALE,
           "data_sha256": hashlib.sha256((HERE / "derived/turns.jsonl").read_bytes()).hexdigest(), "model_sha256": hashlib.sha256((OUT / "model.joblib").read_bytes()).hexdigest(),
           "labels": {"acts": L.ACTS, "topics": L.TOPICS, "cases": [str(c) for c in case.classes_]},
           "thresholds": {"acts": thresholds, "topic": grid[int(np.argmax(score))], "case": case_t, "lang": 0.6, "lang_min_words": 3, "want": 0.4},
           "reload": "python -c \"from pathlib import Path; from boat_agent.support.router import Router; print(Router(Path('training/artifacts/router-v3'), Encoder(<encoder folder>)).propose('manager chahiye'))\""}  # fmt: skip
    (OUT / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    out = {"seconds": round(time.time() - start, 1), "acts": report, "topic_held_back_macro_f1" if tuned else "topic_validation_macro_f1": round(max(score), 3), "case_threshold": case_t, "language_validation_accuracy": round(lang_acc, 3), "requested_language_validation_accuracy": round(want_acc, 3)}
    (HERE / "reports/router_training.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
