# Safety and AI guardrails

## Before any refund

Every check must pass, and all are run again at the moment of payment. AI confidence is not an input.

**Always:** hard evidence of failure; no record of delivery; not already refunded; the money is with GCB, not another institution; the bank's own undo has had 30 minutes to arrive; the amount is valid.

**Automatic refunds also need:** automatic mode on; GHS 500 or less; a full failure; matching amounts; no more than 2 refunds and GHS 1,000 per customer per day; no doubtful-claim flag.

**Staff refunds also need:** an officer, or a supervisor above GHS 2,000.

The role comes from the staff sign-in on the server. Nothing the browser sends can change it, and every decision is logged under the signed-in account. Eight wrong passwords from one place in five minutes blocks further tries from there.

"Hard evidence" is a known message format matched on the exact reference, or anything a named person has confirmed. An AI reading or a guessed match never counts until someone confirms it.

If the bank's undo or a delivery record arrives after a refund, TraceBack raises an alarm. It does not take money back.

## What the AI may do

| AI | Allowed | Not allowed |
|---|---|---|
| Evidence reader | Choose one of 8 reason codes, or unknown | Count as hard evidence, or quietly close a payment as delivered |
| Case-type classifier | Suggest a type when no proof exists | Support a refund |
| Customer assistant | Look up the verified customer's cases, open a report, hand over to a person | Refund, see other customers, change a decision |

**Gemini prompt guardrails:** numbers and emails are masked; the log line is sent as quoted, untrusted data; the reply must match a fixed schema; anything else is discarded and the local model is used.

The customer assistant uses fixed menus, keywords and approved templates, not a generative model. It asks for the last four digits of the account and stops after three wrong tries. A real service would need stronger identity checks.

## Speech recognition gate

Before Twi speech goes live: at least 90% of amounts, dates and yes/no answers understood correctly in tests with native speakers, including phone-quality audio. Below that, callers use the keypad. The assistant always repeats the amount and time back for confirmation.

**First test:** our own recogniser passed for yes, no, balance, help and two fixed amounts, on recorded speech made to sound like a phone call. Dates, other amounts and real calls are untested, so the keypad stays.

**In the app:** voice works only after the account check, never acts until the customer confirms what was heard, and leads to the same assistant as typing, which cannot move money. Recordings are read in memory and not stored. See [the speech test](../speech/README.md).

## Personal data

The repository holds no real data and `.gitignore` blocks data files. Synthetic phone numbers use the placeholder prefix 099. Real data would fall under the Data Protection Act, 2012 (Act 843), and needs individual staff accounts, restricted viewing and encryption that this prototype does not have.
