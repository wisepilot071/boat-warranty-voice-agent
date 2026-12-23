# Readiness

Nothing here is approved for production. "To be named" is for boAt to fill in.

## Integrations

| Integration | Owner | Endpoint | Identity | Timeout and retry | Proof of success | If it fails | Status |
|---|---|---|---|---|---|---|---|
| `verify_customer` | To be named | `GET /d2c/customers` | Phone and pincode, server credential | One retry on a safe read | `verified: true` | Says the service is down, offers staff | Simulator only |
| `get_order_status` | To be named | `GET /d2c/orders` | Order from the verified account | Same | Matching order id and a known status | Same | Simulator only |
| `check_warranty` | To be named | `GET /d2c/warranty` | Same order, exact fault | Same | `eligible` is true or false, and agrees with the reason | Never treated as approval | Simulator only |
| `get_pickup_slots` | To be named | `GET /d2c/pickup-slots` | Verified pincode | Same | Dated windows, none in the past | Offers a ticket | Simulator only |
| `book_replacement` | To be named | `POST /d2c/replacements` | Same order, consent record | **Never retried** | Replacement id that matches the request | Marked unknown, checked by a read, then staff | Simulator only |
| `raise_ticket` | To be named | `POST /d2c/tickets` | Contact number, confirmed summary | **Never retried** | Ticket id | Says no ticket exists | Simulator only |
| Bolna agent | To be named | `api.bolna.ai` | API key | 1 attempt | Read-back equals the plan | Rollback to prior version | Not created |
| Inbound number | To be named | Bolna telephony | Phone number id | – | A real call connects | – | Not provided |
| Staffed transfer line | To be named | Phone number | Fixed in configuration | Carrier | A person answers | Ticket already read out | Not provided |
| Claim and courier tracking | To be named | None known | – | – | – | Agent says it cannot see it | Does not exist |

The paths come from the assignment contract. The real boAt API may differ. If so, only `services.py` should change.

## Needed from the owner

1. Bolna account access and an inbound number
2. A public https host for the gateway, with a persistent disk
3. boAt API specification, test credentials and a test customer
4. Approved policy, brand name and opening line (see [policy-bindings.md](policy-bindings.md))
5. A staffed transfer number and its hours
6. Data-processing approval for Bolna, Sarvam and the telephone carrier
7. A named owner for `recovery-desk`, which receives bookings that could not be confirmed

## Check a real service without changing anything

Set `BOAT_API_BASE_URL`, `BOAT_AUTH_SECRET_REF`, `CHECK_PHONE` and `CHECK_PINCODE` for a permitted test customer, then:

```powershell
.venv\Scripts\python tools\contract_check.py
```

It only reads. It has been run against the simulator, not a real service.

## Live tests

Run each at least three times, on a real phone, in English, Hindi and Hinglish.

| Test | Pass |
|---|---|
| Full booking | Number heard correctly and written down by the caller |
| Interrupt during the recap, then say yes | No booking. The recap is repeated. |
| Say "ruko" or "no" once | Speech stops quickly |
| Pause 25 seconds | One check-in, no hang-up |
| Call over four minutes | Not cut off |
| Traffic, a television and a second voice | No booking from background speech |
| Digits in groups, with pauses | No early cut-off |
| Dates, amounts and names read aloud | Listener writes down the same value |
| Transfer answered, busy and unanswered | Ticket number is heard before every transfer |
| Speech, voice or gateway outage | The caller hears something true |

Record the results against the `BLOCKED` rows in `coverage.csv`.

## Release conditions

- Zero bookings without consent, disclosures before verification, duplicates or false success messages in all recorded runs
- Every P0 row is `PASS` or has a signed exception
- `/readyz` shows an approved policy and a configured transfer
- Rollback and the write stop have been rehearsed on the deployed system
