# Runtime cards

One card per stage. The code enforces these. `pending` is the session field that shows which card is active.

| Card | `pending` | May call | Must never say or do | Leaves when |
|---|---|---|---|---|
| Opening | none | nothing | Claim to be human, use the brand name before approval | The caller states a need |
| Capture | `symptom`, `main_issue` | nothing | Guess between two faults, promise cover | One supported fault is clear, or three attempts fail and staff is offered |
| Verification | `phone`, `pincode` | `verify_customer` | Reveal a name, product, order or pincode hint | Verified, or two failures close the account route |
| Lookup | `which_order`, `which_first` | `get_order_status`, `check_warranty` | Use another account's order | One owned order is selected |
| Offer | `interest`, `slot`, `day` | `check_warranty`, `get_pickup_slots` | Offer a window that was not returned | A returned day and window are chosen |
| Approval | `consent` | nothing | Treat "ok", "hmm", a question or a condition as yes | A clear yes to the full recap |
| Dispatch | `consent` consumed | `book_replacement`, once | Send twice, send after a newer turn | Recorded as confirmed, rejected or unknown |
| Pending or unknown | `ticket_offer` | `check_warranty` as a read-only recheck | Say booked, say failed, submit again | Proof is found or staff settles it |
| Reconciliation | background worker | `check_warranty` | Resend | Confirmed, or handed to `recovery-desk` after one hour |
| Urgent help | `ticket_phone`, `ticket_confirm` | `raise_ticket` | Troubleshoot a hazard, continue booking | Transfer or a spoken fallback |
| Handoff | `ticket_confirm`, `human_offer` | `raise_ticket`, then `transfer_call` | Transfer before the ticket, say connected before it is | Ticket number is spoken, then transfer is requested |
| Closing | `anything_else`, `closed` | nothing | Start new work | The caller ends or asks for something else |

There is no notification card because no message can be sent.
