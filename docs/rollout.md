# From prototype to GCB: steps, upkeep and people

This is a plan, not a quote. **Every number of days here is our own estimate**, for GCB and its suppliers to correct. We have no GCB prices.

## Steps

| Step | What happens | Money moves? | Move on when |
|---|---|---|---|
| 1. Old records | Run TraceBack on past payments with names removed | No | It finds 90% of the failures GCB already knows about |
| 2. Watch only | It reads new payments and suggests. Staff work as they do now | No | Four weeks with no wrong refund suggested |
| 3. Staff approve | A person approves every refund | Yes, by a person | Eight weeks with no wrong or double refund |
| 4. Small refunds automatic | Only small, clear failures, within GCB's own limit | Yes, by fixed rules | GCB decides |

A supervisor can go back to an earlier mode at any time. That also stops refunds already scheduled.

## What it must connect to, and the yearly upkeep

Old bank systems change slowly, but every change can break a connection. So each source has its own small reader, and everything after the reader stays the same.

| Connection | How it would start | Days to build | Days a year to look after |
|---|---|---|---|
| Core banking: debits and the bank's own reversals | A file every few minutes | 20 | 12 |
| ATM and card switch | A file or message copy | 20 | 12 |
| GhIPSS: gh-link and Instant Pay | Files the bank already receives | 15 | 10 |
| Mobile money operators | Daily files first, then live | 15 | 12 |
| Shop payment companies | Daily files | 10 | 8 |
| SMS, WhatsApp and calls | The bank's present supplier | 15 | 8 |
| Staff sign-in | The bank's own | 5 | 2 |
| **All connections** | | **100** | **64** |
| Security updates, backups, monitoring | | | 24 |
| Checking the AI and Twi speech again, every 3 months | | | 12 |
| New message wording and rule changes | | | 20 |
| **Total** | | **100** | **120** |

That is about half of one engineer's time each year, before hosting, messages and calls.

**To turn this into money:** 120 x GCB's cost for one engineer day, plus yearly hosting, plus messages sent x price of one message. Set that against the savings calculator on the Report page.

**What keeps upkeep low**
- Start with files, not live connections. No change is needed inside core banking.
- A new format is added in `codes.py` and tested. The money rules are not touched.
- If a source stops sending, its cases wait for a person. TraceBack never treats silence as proof of failure.
- The outside AI can be switched off, and the system still works.

## People

Our team covers reconciliation, accounting, public administration and field research. These are the gaps we need to fill before a pilot:

| Need | Why | When |
|---|---|---|
| A software engineer who knows payment switches | gh-link and card message formats are not public | Before step 1 |
| A telephony mentor | Real calls, USSD and phone-quality audio | Before step 2 |
| Someone from GCB operations | The real codes, limits, owners and refund times | Before step 1 |
| A Twi language reviewer | Wording and voice | Before any customer hears it |
| An independent security tester | Before real records are used | Before step 1 |
