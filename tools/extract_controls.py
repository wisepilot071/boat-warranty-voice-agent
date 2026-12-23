import json, re, sys, hashlib
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
catalogue = text.split("## Appendix D.",1)[1].split("## Appendix E.",1)[0]
records = []
for block in re.split(r"^#### ", catalogue, flags=re.M)[1:]:
    key, title = block.splitlines()[0].split(" · ",1)
    def field(label):
        return re.search(r"^\*\*" + label + r"\*\* (.+)$",block,re.M)[1].strip()
    checks = json.loads(field("Assert").strip(chr(96)))
    assert checks and all(set(x)=={"metric","op","value"} for x in checks)
    records.append(dict(id=key,title=title,test=field("Test"),control=field("Control"),
        meta=block.splitlines()[2].strip(),assertions=checks,status="UNRUN"))
assert len(records)==len({a["id"] for a in records})==392
assert sum(len(a["assertions"]) for a in records)==529
payload=json.dumps({r["id"]:r["assertions"] for r in records},sort_keys=True,ensure_ascii=False)
assert hashlib.sha256(payload.encode()).hexdigest()=="66cd56786fb8bb8dce74bbc6f249e79876984758ff74365f721aa34a1830294b"
with Path(sys.argv[2]).open("x",encoding="utf-8") as out:
    for row in records:
        out.write(json.dumps(row,ensure_ascii=False)+"\n")
print("Extracted 392 controls. No runtime results inferred.")
