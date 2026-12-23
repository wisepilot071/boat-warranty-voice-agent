"""Choose encoder weight and regularisation by grouped cross-validation on train. Never reads validation, test or challenge rows."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
from joblib import Parallel, delayed
from scipy.sparse import csr_matrix, hstack
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import labels as L  # noqa: E402
import train_router as T  # noqa: E402

from boat_agent.support.encoder import Encoder  # noqa: E402
from boat_agent.support.router import clean  # noqa: E402


def score(X, y, tp, use, groups, w, c):
    folds = list(GroupKFold(4).split(X, groups=groups))
    f = {}
    for act in L.ACTS:
        cv = np.zeros(X.shape[0])
        for a, b in folds:
            a = a[use[act][a]]
            cv[b] = T.lr(c).fit(X[a], y[act][a], sample_weight=w[a]).predict_proba(X[b])[:, 1]
        u = use[act]
        t = T.pick(cv[u], y[act][u])
        f[act] = round(f1_score(y[act][u], cv[u] >= t), 3)
    ti = np.flatnonzero(tp != "")
    guess = np.empty(len(tp), dtype=object)
    for a, b in folds:
        a, b = np.intersect1d(a, ti), np.intersect1d(b, ti)
        guess[b] = T.lr(c * 1.5).fit(X[a], tp[a], sample_weight=w[a]).predict(X[b])
    return {"acts_macro_f1": round(float(np.mean(list(f.values()))), 4), "topic_macro_f1": round(f1_score(tp[ti].astype(str), guess[ti].astype(str), average="macro"), 4), "acts": f}


def main() -> None:
    tr = [d for d in map(json.loads, (HERE / "derived/turns.jsonl").read_text(encoding="utf-8").splitlines()) if d["split"] == "train"]
    text = [d["text"] for d in tr]
    f = T.features().fit([clean(t) for t in text])
    cache = HERE / "derived/embeddings.joblib"
    e = Encoder(sys.argv[1])
    if cache.exists():
        e._seen = joblib.load(cache)
    v = e(text)
    joblib.dump(e._seen, cache)
    g = np.array([d.get("group") or (d["family"] if not d["family"].startswith("add") else clean(d["text"])) for d in tr])
    size = {x: (g == x).sum() for x in set(g)}
    w = np.array([1 / np.sqrt(size[x]) for x in g])
    y = {a: np.array([a in d["acts"] for d in tr]) for a in L.ACTS}
    use = {a: np.array([d.get("known", "both") != "topic" or a in ("human_request", "withdraw", "lang_request", "bot_question") for d in tr]) for a in L.ACTS}
    tp = np.array([d["topic"] if d.get("known", "both") != "acts" or d["topic"] != "none" else "" for d in tr], dtype=object)
    base = f.transform([clean(t) for t in text])
    jobs = [(s, c) for s in (6.0, 12.0) for c in (1.0, 4.0)]
    res = Parallel(n_jobs=4)(delayed(score)(hstack([base, csr_matrix((v - v.mean(0)) * s)]).tocsr(), y, tp, use, g, w, c) for s, c in jobs)
    out = [{"scale": s, "C": c, **r} for (s, c), r in zip(jobs, res, strict=True)]
    (HERE / "reports/router_tuning.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    for o in out:
        print(o)


if __name__ == "__main__":
    main()
