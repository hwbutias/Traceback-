# What we promised and what works

Checked on 22 December 2026 against the approved proposal. Everything runs on synthetic data.

| Promise | State | Where to see it |
|---|---|---|
| Match every ATM, transfer and merchant debit, including other banks | Works | Overview, play any story |
| Label each case: real failure, temporary hold, or delivered but unconfirmed, with cause and confidence | Works | Top of any case |
| Rank by need and flag doubtful claims | Works. Score out of 100: share of balance 40, waiting 25, repeat failure 15, urgent need 10, phone call only 10. High from 60, medium from 30. It uses fixed, visible points, not machine learning, so staff can see why | "Why this priority" on a case; Selorm's story |
| Refund evidence-confirmed, low-value cases automatically; everything else to one owner with a deadline | Works | Ama's and Esi's stories |
| Claims to other banks and acquirers | Works, with simulated replies | Yaw's story |
| Append-only audit log | Works | Audit log page |
| Failure hotspots by ATM, partner and time of day | Works | Overview |
| Tell the customer first, by SMS, WhatsApp or voice | Works, simulated. Voice messages are also read aloud, in Twi or English | Customer phones |
| Proof to both the customer and the shop | Works | Akosua's case, "Messages sent" |
| Assistant on WhatsApp, USSD, the app and phone that knows the customer's payments | Works, simulated | Customer phones |
| Customers report a failure in their own words, English or Twi | Works. Gemini when on, word rules when off | Efua's story |
| Speak English or Twi | TraceBack reads every call aloud in both languages. It understands whole English sentences, through the browser's speech service, but only a few Twi commands | Customer phones |
| Short case brief for staff | Works. Built from the record, each line with its source; Gemini can shorten it | "Case brief" on a case |
| Role-based access | Works. Each role sees only its own work, passes it on, and a manager oversees all three | My work and Team, signed in |
| A person takes over with the case notes | Works | "Customers waiting for a call" |
| Shadow, staff-approval and automatic modes | Works | Mode menu, supervisor only |
| 90% detection, 85% correct case type, told within 1 hour, 50% faster, no refund on AI alone | Met on synthetic data. The manual time we compare with is our assumption | Results page |

## Extras from the full proposal document

| Extra | State | Where to see it |
|---|---|---|
| Customer can say it is urgent | Works. Moves the case up the queue, never changes the decision | "It is urgent" after opening a case |
| Full USSD menu: report, check, payments, refund times, urgent, safety, language, person | Works, simulated, same on MTN, Telecel and AT | Yaw's phone, USSD |
| Status label on each payment, one-tap report | Works in our simulated app screen, not GCB's real app | Customer phones, GCB app |
| Late partner: who to call, and the call recorded | Works. Phone numbers are placeholders | Abena's story, then +1 day until it is late |
| Proof sent to other banks for their customers | Works, simulated. Unclear proof is held for a person | "Another bank's customers" story |
| Same transfer charged twice | Works for the same receiver and amount within 10 minutes. Always goes to a person | Kojo's story |
| Monthly failure report | Works, with download. The demo starts with about five days of data | Report page |
| Savings calculator | Works. Starting numbers are our assumptions | Report page |

Doubtful claims are stricter than the document: any single warning sends the case to a person.

## Added for the MVP priority brief

| Priority | What was added | Where to see it |
|---|---|---|
| P1 | Two-person rule: whoever supplies the proof cannot approve the refund | Efua's and Kwame's stories |
| P1, P3 | Warning points out of 100, including a new phone | Selorm's (40) and Adwoa's (15) stories |
| P3 | High-priority cases must be taken within an hour, or they are escalated | Overview, and "Working on it" on a case |
| P3 | Staff can take a case, see their own cases and add notes | Cases, signed in |
| P4 | Press 0 for a person at any point on USSD and calls. The speech confidence limit and number of tries are settings | Yaw's phone |
| P5 | Shops with the most failures; detection rate and time to return money on Overview | Overview and Report |

Not covered: a new location as a warning, and saving open cases across a restart.

## Not done yet

- **Tests with people:** 5–8 bank staff, 10–15 customers, and the 85% unassisted completion target.
- **Twi wording and the computer-made Twi voice** checked by native speakers, best of all people who cannot read.
- **WhatsApp, SMS and phone sandbox gateways.** All channels are simulated inside the app.
- **Twi speech** beyond a few commands, and any real phone call.
- **GCB's own** limits, codes, owners and manual baseline.
