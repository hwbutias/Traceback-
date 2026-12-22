# What we promised and what works

Checked on 22 December 2026 against the approved proposal. Everything runs on synthetic data.

| Promise | State | Where to see it |
|---|---|---|
| Match every ATM, transfer and merchant debit, including other banks | Works | Overview, play any story |
| Label each case: real failure, temporary hold, or delivered but unconfirmed, with cause and confidence | Works | Top of any case |
| Rank by need and flag doubtful claims | Works. Priority uses fixed, visible points, not machine learning, so staff can see why | "Why this priority" on a case; Selorm's story |
| Refund evidence-confirmed, low-value cases automatically; everything else to one owner with a deadline | Works | Ama's and Esi's stories |
| Claims to other banks and acquirers | Works, with simulated replies | Yaw's story |
| Append-only audit log | Works | Audit log page |
| Failure hotspots by ATM, partner and time of day | Works | Overview |
| Tell the customer first, by SMS, WhatsApp or voice | Works, simulated. Voice messages are shown as text | Customer phones |
| Proof to both the customer and the shop | Works | Akosua's case, "Messages sent" |
| Assistant on WhatsApp, USSD, the app and phone that knows the customer's payments | Works, simulated | Customer phones |
| Customers report a failure in their own words, English or Twi | Works. Gemini when on, word rules when off | Efua's story |
| Speak English or Twi | English: whole sentences, through the browser's speech service. Twi: a few commands only | Customer phones |
| Short case brief for staff | Works. Built from the record, each line with its source; Gemini can shorten it | "Case brief" on a case |
| A person takes over with the case notes | Works | "Customers waiting for a call" |
| Shadow, staff-approval and automatic modes | Works | Mode menu, supervisor only |
| 90% detection, 85% correct case type, told within 1 hour, 50% faster, no refund on AI alone | Met on synthetic data. The manual time we compare with is our assumption | Results page |

## Not done yet

- **Tests with people:** 5–8 bank staff, 10–15 customers, and the 85% unassisted completion target.
- **Twi wording** checked by native speakers.
- **WhatsApp, SMS and phone sandbox gateways.** All channels are simulated inside the app.
- **Twi speech** beyond a few commands, and any real phone call.
- **GCB's own** limits, codes, owners and manual baseline.
