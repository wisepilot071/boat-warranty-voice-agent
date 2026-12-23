"""Readable list of distinct failing turns from one evaluation report. Do not run it on a set you still need blind."""
import collections, json, sys  # noqa: E401, I001
r = json.load(open(sys.argv[1], encoding="utf-8"))["router_guarded"]
seen = {}
for f in r["failures"]:
    k = (f["say"], tuple(f["problems"]), tuple(f["action"]) if f["action"][0] != f["action"][1] else "", tuple(f["reply_language"]) if f["reply_language"][0] != f["reply_language"][1] else "")
    seen[k] = seen.get(k, 0) + 1
print(collections.Counter(p.split(" not ")[0] for f in r["failures"] for p in f["problems"]).most_common(20))
for (say, p, a, l), n in seen.items():
    print(n, say[:95], list(p), a, l)
