"""Run the whole suite N times and append every run, good or bad, to evidence/journal.csv."""

from __future__ import annotations

import csv
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parents[1]
LOG = ROOT / "evidence" / "journal.csv"

for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 3):
    start = time.time()
    r = subprocess.run([sys.executable, "-m", "pytest", "-n", "8", "--color=no"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=180)
    count = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error)", r.stdout)}
    new = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["finished_at", "layer", "passed", "failed", "errors", "seconds", "exit_code"])
        w.writerow([datetime.now().astimezone().isoformat(timespec="seconds"), "text, HTTP and simulator", count.get("passed", 0), count.get("failed", 0), count.get("error", 0), round(time.time() - start, 1), r.returncode])
    print(count)
