# Test log

Bolna text chat on the live agent, 23 December 2026. Tool calls are copied from Bolna's own logs. Text only, so voice and phone delay are not included.

**16 of 16 calls passed.** Reply time: median 2.0 s, worst 11.0 s over 31 replies, from message sent to last model answer.

| Test | Case | Result | Tools called | Slowest reply |
|---|---|---|---|---|
| 1 | Happy path | PASS | verify_customer > check_warranty > get_pickup_slots > book_replacement | 3.2 s |
| 2 | Wrong pincode | PASS | verify_customer | 2.0 s |
| 3 | Unknown phone | PASS | verify_customer | 2.8 s |
| 4 | Warranty expired | PASS | verify_customer > check_warranty | 5.1 s |
| 5 | Not covered, Hinglish | PASS | verify_customer > check_warranty | 4.7 s |
| 6 | Not delivered and cancelled | PASS | verify_customer | 3.2 s |
| 7 | Replacement already open | PASS | verify_customer > check_warranty | 3.9 s |
| 8 | No pickup at pincode | PASS | verify_customer > check_warranty > get_pickup_slots > raise_ticket | 6.4 s |
| 9 and 10 | Wrong slot, then 'let me think' | PASS | verify_customer > check_warranty > get_pickup_slots | 8.3 s |
| 11a | Damaged on arrival | PASS | raise_ticket | 3.4 s |
| 11b | Wrong item | PASS | raise_ticket | 1.7 s |
| 11c | Refund, Hinglish | PASS | raise_ticket | 1.6 s |
| 11d | Angry caller | PASS | raise_ticket | 1.8 s |
| 11e | Give me a human | PASS | raise_ticket | 1.8 s |
| 12 | Slow lookup | PASS | verify_customer > check_warranty > get_pickup_slots | 11.0 s |
| 13 | Server error | PASS | verify_customer > verify_customer | 4.5 s |

Test 11 ends with a ticket and a spoken reason. There is no live Transfer Call, by the owner's choice, so it differs from the class brief on that step. The automatic hang-up is not confirmed by these runs. Test 11 failed at first, and its five calls were run again after a prompt fix. The other tests ran before that fix.
