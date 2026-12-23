"""Build the persistent checklist from the specification and from recorded test evidence. Nothing is marked by hand as PASS.

python tools/coverage.py            write requirements.jsonl, coverage.csv, evidence/results.csv
python tools/coverage.py --check    also fail when any identifier is missing, duplicated or unexplained
"""

from __future__ import annotations

import collections
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import dispositions as D  # noqa: E402

ROOT = Path(__file__).parents[1]
FIELDS = ["id", "source_group", "title", "risk", "owner", "applicability", "reason", "code_function", "test_file", "negative_control", "injected_fault", "observed_event",
          "expected_state", "actual_state", "speech_check", "forbidden_effects", "evidence_ref", "environment", "build_version", "status", "remaining_risk"]  # fmt: skip
EXPECT = {"control": 392, "business": 75, "mesa": 13, "workflow": 30, "decision": 36, "entity": 20, "optout": 20, "paired": 11, "contract": 6, "experiment": 11, "source": 49,
          "metric": 10, "persona": 15, "capability": 9, "gap": 20, "principle": 10, "release_risk": 6}  # fmt: skip


def between(text: str, a: str, b: str) -> str:
    return text.split(a, 1)[1].split(b, 1)[0]


def table(block: str) -> list[list[str]]:
    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in block.splitlines() if x.startswith("|")]
    return [r for r in rows[1:] if not set("".join(r)) <= set("-: ")]


def inventory() -> list[dict[str, Any]]:
    spec = (ROOT / "spec" / "master-spec.md").read_text(encoding="utf-8")
    out: list[dict[str, Any]] = []

    def add(i: str, group: str, title: str, risk: str = "", **k: Any) -> None:
        out.append({"id": i, "source_group": group, "title": re.sub(r"\s+", " ", title)[:240], "risk": risk, **k})

    for line in (ROOT / "spec" / "controls.jsonl").read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        add(c["id"], "control", c["title"], c["meta"].split()[0], assertions=c["assertions"], test=c["test"])
    a = between(spec, "## Appendix A.", "## Appendix B.")
    for m in re.finditer(r"^([A-I]\d\d) (P\d) (.+)$", a, re.M):
        add(m[1], "business", m[3], m[2])
    b = between(spec, "## Appendix B.", "## Appendix C.")
    seen: set[str] = set()
    for m in re.finditer(r"^\W*(M(?:0\d|1[0-3]))\b(.*)$", b, re.M):
        if m[1] not in seen:
            seen.add(m[1])
            add(m[1], "mesa", m[2].strip(" .|•*-"), "P0")
    for r in table(spec):
        if re.fullmatch(r"W\d\d", r[0]):
            add(r[0], "workflow", " → ".join(r[1:3]), "P1")
        elif re.fullmatch(r"B0\d\d", r[0]):
            add(r[0], "decision", " → ".join(r[1:]), "P0")
        elif re.fullmatch(r"ENT-\d\d", r[0]):
            add(r[0], "entity", " → ".join(r[1:]), "P0")
    for m in re.finditer(r"^- (OPT-\d\d) • (.+)$", spec, re.M):
        add(m[1], "optout", m[2], "P0")
    for n, r in enumerate(table(between(spec, "### Required paired tests", "Run quiet, noisy")), 1):
        add(f"PAIR-{n:02d}", "paired", " → ".join(r), "P0")
    for n, r in enumerate(table(between(spec, "| Setting | Trial and paired failure check |", "Prewarm authorised")), 1):
        add(f"EXP-{n:02d}", "experiment", " → ".join(r), "P1")
    for n, name in enumerate(("verify_customer", "get_order_status", "check_warranty", "get_pickup_slots", "book_replacement", "raise_ticket"), 1):
        add(f"CON-{n:02d}", "contract", f"{name} baseline contract", "P0")
    for m in re.finditer(r"^- (S\d\d) . (.+)$", spec.split("## Appendix E", 1)[1], re.M):
        add(m[1], "source", re.sub(r"\]\(.*?\)", "]", m[2]), "")
    group, heads = "", {}
    for no, line in enumerate(spec.split("## Appendix A.", 1)[0].splitlines(), 1):
        if m := re.match(r"## (\d+)\. ", line):
            group = m[1]
        elif group and re.match(r"(- |\d+\. |[A-Z“])", line) and len(line) > 60:
            heads[group] = heads.get(group, 0) + 1
            add(f"N{group}-{heads[group]:02d}", "narrative", line.strip("- "), "P1", line=no)
    for i, (group, title) in D.LENS.items():
        add(i, group, title, "P0" if group == "release_risk" else "P1")
    for i, title in D.OPERATIONS.items():
        add(i, "operation", title, "P0")
    return out


def evidence() -> dict[str, list[dict[str, Any]]]:
    ev: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for f in sorted((ROOT / "evidence" / "raw").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["id"]:
                ev[r["id"]].append(r)
    return ev


def judge(r: dict[str, Any], got: list[dict[str, Any]]) -> tuple[str, str]:
    """Status and reason. A block or exclusion wins over partial text-level evidence, a failure wins over everything."""
    i = r["id"]
    if any(x["outcome"] != "passed" for x in got):
        return "FAIL", "a linked test failed"
    if i in D.EXCLUDED:
        return "EXCLUDED", D.EXCLUDED[i]
    if i in D.BLOCKED:
        return "BLOCKED", D.BLOCKED[i] + (" Text-level part passed." if got else "")
    if r["source_group"] == "source":
        return "EXCLUDED", "Research citation. Traceability only, nothing to execute."
    if "assertions" in r:
        missing = [a["metric"] for a in r["assertions"] if a["metric"] not in {x["metric"] for x in got}]
        return ("PASS", "") if not missing else ("UNRUN", "no observation for " + ", ".join(missing))
    return ("PASS", "") if got else ("UNRUN", "no linked test")


def build() -> list[dict[str, Any]]:
    ev, version, rows = evidence(), re.search(r'version = "(.+?)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8")), []
    for r in inventory():
        got = list(ev.get(r["id"], []))
        note, code = "", D.code_for(r)
        if r["source_group"] == "narrative":
            links, note = D.NARRATIVE.get(r["id"], ([], ""))
            got = [x for k in links for x in ev.get(k, [])]
            if len({k for k in links if ev.get(k)}) < len(links):
                got = []
            if note.startswith(("BLOCKED:", "EXCLUDED:")):
                (D.BLOCKED if note[0] == "B" else D.EXCLUDED)[r["id"]] = note.split(":", 1)[1].strip()
            elif not links:
                note = note or "not mapped"
        status, reason = judge(r, got)
        if status == "UNRUN" and note:
            reason = note
        want = "; ".join(f"{a['metric']} {a['op']} {json.dumps(a['value'])}" for a in r.get("assertions", [])) or r["title"]
        seen = "; ".join(dict.fromkeys(f"{x['metric']}={json.dumps(x['observed'], ensure_ascii=False)}" for x in got))[:400]
        tests = list(dict.fromkeys(x["test"] for x in got))
        rows.append({
            "id": r["id"], "source_group": r["source_group"], "title": r["title"], "risk": r["risk"], "owner": D.owner(r["id"], status), "applicability": "excluded" if status == "EXCLUDED" else "applicable",
            "reason": reason or note, "code_function": code, "test_file": "; ".join(tests[:4]), "negative_control": D.negative(r) if got else "", "injected_fault": r.get("test", r["title"])[:240] if got else "",
            "observed_event": seen, "expected_state": want, "actual_state": seen if got else "not observed", "speech_check": "asserted in linked test" if got else "", "forbidden_effects": D.forbidden(r) if got else "",
            "evidence_ref": "evidence/results.csv#" + r["id"] if got else "", "environment": "local text simulation, isolated contract simulator" if got else "none", "build_version": version[1] if version else "",
            "status": status, "remaining_risk": D.risk(r, status)})  # fmt: skip
    return rows


def problems(rows: list[dict[str, Any]]) -> list[str]:
    bad = [f"duplicate {k}" for k, n in collections.Counter(r["id"] for r in rows).items() if n > 1]
    count = collections.Counter(r["source_group"] for r in rows)
    bad += [f"{g}: {count[g]} rows, expected {n}" for g, n in EXPECT.items() if count[g] != n]
    ids = {r["id"] for r in rows}
    bad += [f"evidence for unknown id {k}" for k in evidence() if k not in ids and k not in D.EXTRA_EVIDENCE]
    bad += [f"disposition for unknown id {k}" for k in {**D.BLOCKED, **D.EXCLUDED} if k not in ids]
    bad += [f"{r['id']}: {r['status']} {r['reason']}" for r in rows if r["status"] in {"UNRUN", "FAIL"}]
    asserted = sum(len(json.loads(x)["assertions"]) for x in (ROOT / "spec" / "controls.jsonl").read_text(encoding="utf-8").splitlines())
    return bad + ([f"{asserted} assertions, expected 529"] if asserted != 529 else [])


def write(rows: list[dict[str, Any]]) -> None:
    (ROOT / "requirements.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    with (ROOT / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    with (ROOT / "evidence" / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["id", "metric", "operator", "expected", "observed", "outcome", "test"])
        for i, got in sorted(evidence().items()):
            out.writerows([i, x["metric"], x["op"], x["expected"], D.mask(json.dumps(x["observed"], ensure_ascii=False)), x["outcome"], x["test"]] for x in got)


if __name__ == "__main__":
    data = build()
    write(data)
    groups: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for row in data:
        groups[row["source_group"]][row["status"]] += 1
    for g, c in groups.items():
        print(f"{g:14}", dict(c))
    print("TOTAL         ", dict(collections.Counter(r["status"] for r in data)))
    issues = problems(data)
    print(f"{len(issues)} open")
    print("\n".join(issues[: int(sys.argv[2]) if len(sys.argv) > 2 else 400]))
    sys.exit(bool(issues) and "--check" in sys.argv)
