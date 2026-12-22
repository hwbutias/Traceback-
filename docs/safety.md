# Safety and AI guardrails

## Before any refund

Every check must pass, and all are run again at the moment of payment. AI confidence is not an input.

**Always:** hard evidence of failure; no record of delivery; not already refunded; the money is with GCB, not another institution; the bank's own undo has had 30 minutes to arrive; the amount is valid.

**Automatic refunds also need:** automatic mode on; GHS 500 or less; a full failure; matching amounts; no more than 2 refunds and GHS 1,000 per customer per day; no warning; proof that came from a system, not only from staff.

**Staff refunds also need:** an officer, or a supervisor above GHS 2,000.

**Two-person rule:** when the refund rests on what a staff member recorded, confirmed or overruled, a different person must approve it, whatever the amount. An accepted claim from the other institution also counts as independent proof. Proof that one person has confirmed cannot be confirmed again under another name.

**Declining** a refund above GHS 2,000 also needs a supervisor.

**Who sees what:** the server checks this on every request.

| Role | Sees | Can do |
|---|---|---|
| Call-centre agent | Customers waiting for a call, and their case | Call, and tell the next person what was said |
| Officer | Cases with the officer | Check, confirm proof, approve up to GHS 2,000, pass on |
| Supervisor | Large refunds, late cases, alarms, second approvals, and what was passed up | Decide, pass back, change the mode |
| Manager | Everything, with the team's progress, the audit log and the report | Move work and add notes. Never approve, decline or record evidence |

Someone who cannot finish a case leaves it for a colleague in the same role, with a note on what was done and what is left. The manager can do this for them. Every deadline keeps running.

Staff can look back at cases they worked on, but only the person whose turn it is can act. A large refund cannot be handed down to an officer, even by the manager.

**Warning points:** card used at another terminal within 10 minutes, 40; three or more cases in 90 days, 20; a phone the customer has not used before, 15. Any warning sends the case to a person. GCB can choose to send only scores of 40 or more (`any_warning_needs_person`). A possible double debit or a customer report always goes to a person. Points never refuse a claim. We check for a new phone, not a new location.

**High-priority cases** (60 or more) that need a person must be taken by a named person within an hour, or the case is marked and sent to the supervisor.

Cases, the audit log, the report, the call list, failing ATMs and shops, and proof for other banks can be seen only after a staff sign-in. Visitors to the demo see totals, the stories and the pretend customers' phones. In a real bank there are no visitors: customers use their own phone and staff sign in. A call-centre agent can view them and add notes, but cannot decide a case. The role comes from the staff sign-in on the server. Nothing the browser sends can change it, and every decision is logged under the signed-in account. Eight wrong passwords from one place in five minutes blocks further tries from there.

"Hard evidence" is a known message format matched on the exact reference, or anything a named person has confirmed (which then needs the two-person rule). An AI reading or a guessed match never counts until someone confirms it.

If the bank's undo or a delivery record arrives after a refund, TraceBack raises an alarm. It does not take money back. The case returns to the top of the staff list until a supervisor writes down what was done.

## What the AI may do

| AI | Allowed | Not allowed |
|---|---|---|
| Evidence reader | Choose one of 8 reason codes, or unknown | Count as hard evidence, or quietly close a payment as delivered |
| Case-type classifier | Suggest a type when no proof exists | Support a refund |
| Customer's own words | Pick one of 4 intents and find a payment of theirs, which they must confirm | See the case, see other customers, ask for a refund |
| Case brief writer | Shorten the brief staff already see | Add a number, see the customer's name, decide anything |
| Customer assistant | Look up the verified customer's cases, open a report, hand over to a person | Refund, see other customers, change a decision |

**Gemini prompt guardrails:** long numbers and emails are masked, and a message with a PIN or password is never sent; the text is sent as quoted, untrusted data; the reply must match a fixed schema; anything else is discarded and the local model or rules are used. A shortened brief that contains a number not in the notes is thrown away. Only signed-in staff can ask for one.

AI may work out what a customer means, but every reply comes from fixed menus and approved templates, never written by a model. It asks for the last four digits of the account and stops after three wrong tries. A real service would need stronger identity checks.

## Speech recognition gate

Before Twi speech goes live: at least 90% of amounts, dates and yes/no answers understood correctly in tests with native speakers, including phone-quality audio. Below that, callers use the keypad. The assistant always repeats the amount and time back for confirmation.

**First test:** our own recogniser passed for yes, no, balance, help and two fixed amounts, on recorded speech made to sound like a phone call. Dates, other amounts and real calls are untested, so the keypad stays.

**In the app:** voice works only after the account check, never acts until the customer confirms what was heard, and leads to the same assistant as typing, which cannot move money. Recordings are read in memory and not stored. See [the speech test](../speech/README.md).

**When GCB rings the customer:** the call first says only that it is GCB, and asks them to press 1 if it is their own phone. Then it says what the SMS would say: the kind of payment, the amount and the time. Pressing 1 does not prove who they are. We do not ask for account digits, because that would shut out people who cannot read. It never says an account number, a balance or a PIN, and it cannot move money: 8 plays it again and 0 calls a person. GCB must decide whether this is acceptable on shared phones. Calling in still needs the last 4 digits.

## Personal data

The repository holds no real data and `.gitignore` blocks data files. Synthetic phone numbers use the placeholder prefix 099. Real data would fall under the Data Protection Act, 2012 (Act 843), and needs individual staff accounts, restricted viewing and encryption that this prototype does not have.
