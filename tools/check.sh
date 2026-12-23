#!/usr/bin/env bash
# Lint, types and tests side by side. Usage: tools/check.sh [pytest args]
PY="${PY:-.venv/Scripts/python.exe}"; [ -x "$PY" ] || PY=.venv/bin/python
export PYTHONUTF8=1
"$PY" -m ruff check src tests tools --output-format concise > .check-ruff 2>&1 & a=$!
"$PY" -m mypy src > .check-mypy 2>&1 & b=$!
timeout "${LIMIT:-100}" "$PY" -m pytest -n "${N:-6}" --tb=short --color=no "$@" > .check-pytest 2>&1 & c=$!
rc=0; wait $a || rc=1; wait $b || rc=1; wait $c || rc=1
tail -15 .check-ruff; tail -8 .check-mypy; grep -E "^E  |->|passed|failed|FAILED|ERROR|rror:" .check-pytest | cut -c1-260 | tail -"${LINES_OUT:-60}"
exit $rc
