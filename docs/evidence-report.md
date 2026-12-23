# Evidence report

23 December 2026, version 0.1.0.

## What was tested

Text conversations and HTTP requests, through the real gateway code, against an isolated simulator of the assignment contract. **No audio, no phone call, no live Bolna agent and no boAt system.**

| | Rows | Pass | Blocked | Excluded |
|---|---|---|---|---|
| Numbered controls | 392 | 263 | 105 | 24 |
| Business, Mesa, workflow, decision, entity and opt-out cases | 194 | 188 | 5 | 1 |
| Paired tests and tool contracts | 17 | 15 | 1 | 1 |
| Platform experiments | 11 | 0 | 11 | 0 |
| Narrative requirements, sections 1–10 | 108 | 88 | 18 | 2 |
| Three-lens reference | 70 | 62 | 8 | 0 |
| Operations and security checks | 24 | 24 | 0 | 0 |
| Research citations | 49 | – | – | 49 |
| **Total** | **865** | **640** | **148** | **77** |

- **Pass:** every measurement the specification asks for was recorded and met, or the linked test's assertions held.
- **Blocked:** it applies, but needs something this project does not have. Any text-level part that passed is noted, and the row still counts as blocked.
- **Excluded:** not part of an inbound warranty agent, with the reason in the row.

Narrative rows are matched to tests by judgement, not by an exact measurement. Read them as weaker evidence than numbered controls.

## How to check it

| Claim | Where |
|---|---|
| Every identifier is present once, and counts match the specification | `python tools/coverage.py --check` |
| Observed and required values | `evidence/results.csv` |
| Status, reason and remaining risk of each row | `coverage.csv`, `requirements.jsonl` |
| Three full recorded runs, 344 of 344 passed each time | `evidence/journal.csv` |
| Example conversations | [traces.md](traces.md) |

The journal starts with the finished version. Earlier development runs, many with failures, are not in it.

## Also run by hand

- Clean install, then the real server with a full booking over local network connections. Six turns, replies began in 29 to 646 ms. The slowest includes a deliberate 0.6 second pause before booking, so that a late "no" can still stop it.
- `tools/contract_check.py` against the simulator.
- `bolna create` as a dry run. Nothing was sent.

## Faults found and fixed late

These passed the original tests and were caught by new phrasings or a clean install, so more of this kind should be expected:

- Someone saying "I am not that person" and then "yes" could still book.
- "Don't call me again" was not recognised as an opt-out.
- An instruction hidden in a product name was read aloud.
- "Inspection required" was announced as "not covered".
- "Right" counted as consent.
- A clean install left out the project's own package.

A batch of 112 phrasings (53 unclear answers, 28 clear agreements, 31 fault descriptions) was then run unseen. It found one wrong booking and several misunderstood faults. After fixes: no wrong booking, no missed agreement, no wrong fault. That batch is now part of the tests, so it no longer counts as unseen.
