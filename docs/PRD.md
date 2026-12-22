# TraceBack product requirements

Version 1, 22 December 2026. This is the one list both build projects follow.

**Sources, strongest first:** the approved challenge proposal, the full proposal document, then the Final MVP Priority Brief and the team's written build instructions. Where they disagree, the earlier source wins unless this page says otherwise.

## Purpose

When a payment fails but the customer is debited, GCB should find it first, tell the customer, and return the money safely. The customer should not have to chase the bank, and GCB should spend less time on each case.

**Users:** GCB customers (including basic-phone and Twi users), call-centre agents, operations officers, supervisors, and other banks or shops that hold the proof.

**In scope:** a working demo on synthetic data for ATM, transfer and merchant payments.

**Out of scope for the challenge:** GCB's live systems, real money, real phone lines and message gateways, email matching, and open Twi speech.

## Rules that never change

1. Fixed rules decide all money. AI may read wording and suggest; it never releases a refund.
2. Each debit can be refunded once.
3. No refund without hard evidence that the payment failed.
4. Warnings send a case to a person. They never decline a claim.
5. Every action is written to a log that shows any later change.
6. No real customer data and no keys in the repository.

## Requirements

**Live** means on the demo site and covered by automatic tests or a browser check.

| # | Requirement | Done when | State |
|---|---|---|---|
| 1 | Match debits in all three channels, own bank and others | At least 90% of planted failures found in each channel | Live |
| 2 | Label each case: real failure, temporary hold, or delivered but unconfirmed | At least 85% correct in each channel | Live |
| 3 | Refund small, proven failures automatically | No wrong or double refund in the evaluation; none on AI alone | Live |
| 4 | Send everything else to one owner with a deadline | Every open case shows an owner; overdue cases are escalated | Live |
| 5 | Two-person rule for proof supplied by staff | The person who supplied the proof cannot also approve the refund, and it never runs automatically | Live |
| 6 | Priority score out of 100, with high, medium and normal bands | The document's three worked examples score 64, 57 and 3 | Live |
| 7 | High-priority cases picked up within an hour | A case nobody takes in an hour is escalated | Live |
| 8 | Staff can take a case and add notes | Both appear in the log; notes never count as evidence | Live |
| 9 | Show risk points: card used elsewhere 40, three or more claims 20, new phone 15 | Points and reasons show on the case | Live |
| 10 | Tell customers first, in English or Twi | Within 1 hour of detection | Live, simulated channels |
| 11 | Customers can report, check a case, say it is urgent, or ask for a person | Works on WhatsApp, USSD, the app screen and the phone line | Live, simulated channels |
| 12 | Press 0 for a person on USSD and calls | Works at any point, even before the account check | Live |
| 13 | Twi speech falls back to the keypad when unsure | The confidence limit is a bank setting | Live |
| 14 | Claims to other banks, and a call when they are late | The officer sees who to call and records the call | Live, simulated replies |
| 15 | Send proof to other banks for their own customers | Only certain proof is sent; the rest waits for a person | Live, simulated |
| 16 | Catch the same transfer charged twice | It always goes to a person | Live |
| 17 | Hotspots by ATM, partner and hour | Planted hotspots are found | Live |
| 18 | Hotspots by shop, and detection rate and resolution time on the dashboard | Both show on Overview | Live |
| 19 | Monthly report and savings calculator | The report downloads; assumptions are labelled | Live |
| 20 | Resolve cases at least 50% faster than by hand | Median time against the baseline. The baseline is our assumption | Live on synthetic data |
| 21 | Shadow, staff-approval and automatic modes | Shadow mode cannot post a refund | Live |
| 22 | Anyone can run it from a fresh copy | The README commands work as written | Live |
| 23 | Name GCB's own entry points and wallet: *422#, WhatsApp, the toll-free line and G-Money | Shown on the simulated phones and transfers, clearly marked as simulated | Live |
| 24 | One complete recovery journey anyone can follow | A short script goes from failed debit to detection, evidence, approval, refund, customer message and audit log, and passes an automatic test | Live. See [the demo journey](demo-journey.md) |
| 25 | Role-based access, as the approved proposal promises | Without a staff sign-in, no case, evidence, log, report or failing location is shown | Live |
| 26 | A full USSD menu for this service on every network | All nine choices work in English and Twi and fit a 182-character screen. MTN, Telecel and AT open the same menu | Live, simulated |
| 27 | Each role sees only its own work, and finished work passes to the next person | An officer cannot open a supervisor's case. A case handed on leaves one list and appears in the other, with a note | Live |
| 28 | One person oversees all three roles | The manager sees what is not started, being worked on, late and done, and can move work, but cannot approve money | Live |
| 29 | Unfinished work can be left for a colleague | The person, or the manager, says what was done and what is left. The case shows as left unfinished, and the deadline does not stop | Live |

## Decisions

- **Which warnings need a person.** Decided for now: any single warning does. The full document and the brief say 40 points. The points are shown, and the limit is a bank setting, so GCB can choose 40 later (`any_warning_needs_person`).
- **Small automatic refunds stay.** The approved proposal and the brief both allow them. They need a fixed rule, system evidence and an amount under the bank's limit. Everything else needs a person.
- **Double debits and customer reports** always go to a person, whatever the points.

## Still needs people

- 10 to 15 customer tests and 5 to 8 bank staff tests, with at least 85% of tasks finished without help.
- A fluent Twi reader for every Twi line.
- GCB's own limits, codes, owners, contacts and current handling times.

## How the two projects work together

1. The demo site runs from `claude/festive-shannon-g3bhwa`. The second project works on `claude/amazing-darwin-uam732`.
2. The second project's first set of work was merged on 22 December 2026. New work starts from the demo branch and is agreed here first.
3. Before a merge: all tests pass, the evaluation is run again, and the main screens are checked at phone size.
4. A merge resets the demo, so none happens while someone is testing.
5. After a merge, the testing sheet, Twi review sheet and this page are updated together.
