# Policy decisions

Set in `config/policy.<environment>.json`. Production will not start until `approved_by` and `brand_name` are filled in.

| Decision | Current value | Source | Approval |
|---|---|---|---|
| Brand name in the greeting | None, neutral greeting | Specification | Needed |
| Agent name | Asha | Specification, configurable | Needed |
| Disclosure that it is an AI | Always, first sentence | Specification | Needed |
| Failed verification attempts | 2, then account access closes for the call | Three-lens reference, gap 1 | Needed |
| Who decides eligibility | Only the warranty service | Specification | Fixed in code |
| Consent | A clear yes after the full recap | Specification | Fixed in code |
| Refund, exception, address change, cancel, reschedule | Ticket and staff only | No tool exists | Fixed in code |
| Transfer hours | 9 am to 7 pm, not Sundays | boAt's public support page, 23 December 2026 | Needed |
| Public holidays | Empty | – | Needed |
| Safety advice for heat or smoke | Urgent transfer and emergency number 112 only | No approved wording | Needed |
| Troubleshooting steps | None given | No approved wording | Needed |
| Audit retention | 30 days | Engineering default | Needed |
| Language model hint | Off | Specification | Needed before use |
