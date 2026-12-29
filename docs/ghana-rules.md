# Where our rules come from

Checked 22 December 2026 from public documents. GCB has not confirmed any of this.

## Official Bank of Ghana rules we follow

From the *Guideline on Operations of Electronic Payment Channels in Ghana* (April 2018) [1]:

| Rule | Paragraph | In TraceBack |
|---|---|---|
| Own-bank ATM, cash not dispensed: refund within **24 hours** | 1.3(g) | Refund limit for GCB ATMs |
| Other bank's ATM: refund within **5 working days** | 1.3(g) | Refund limit for other banks' ATMs |
| Card error: resolve within **T + 7 days** of being told | 2.7(3) | Refund limit for shop card payments |
| Web payment dispute: acknowledge in 24 hours, resolve within T + 7 days | Web issuer duties (g), (h) | Refund limit for online payments; customers told within the hour |
| The other bank answers a claim within **2 working days** | 6.2(1) | Claim deadline, all channels |
| No answer: the claim is approved automatically | 6.1(5) | Not built. We escalate to a person instead |
| No claim on a payment older than **90 days** | 6.3.1 | Shown on each claim |
| Details a claim must hold | 6.0(3) | In the claim: bank, customer, masked account, time, amount, reference, other party, location |
| ATM failures must be detected by monitoring | 1.3(h) | Hotspots |
| Partial cash dispensing must be switched off | 1.3(f) | We still handle it, and always send it to a person |

From the *Consumer Recourse Mechanism Guidelines* (February 2017) [2]: every complaint gets a unique number, and a decision within 20 working days, with up to 10 more if the customer is told why.

**How we count:** from the moment of the debit, which is stricter than counting from the complaint. Public holidays count as working days, so our date can be early but never late.

**Not confirmed:** whether a newer rule replaces either document. We found none.

## Still our assumptions

| Setting | Our value | Why it is not official |
|---|---|---|
| Bank transfer, mobile money and GhQR refund limit | 7 days | We found no published limit. We copied the card rule |
| Wait before refunding | 30 minutes | No public figure for when GCB's own reversal can arrive. **If it is longer, a customer could be paid twice** |
| Largest automatic refund | GHS 500 | No public figure |
| Supervisor needed above | GHS 2,000 | No public figure |
| Daily automatic limit per customer | 2 refunds, GHS 1,000 | No public figure |
| Team names | See failure-types.md | GCB's structure is not public |
| Reason codes and message formats | Synthetic | GCB's and GhIPSS's specifications are not public |
| Today's manual process | See the Results page | Neither the failure count nor GCB's current refund time is published |

Before going live, the 30-minute wait should be replaced by a check of the core banking ledger at the moment of refund.

## How big is this in Ghana?

Bank of Ghana, *Payment Systems Oversight Annual Report 2025*, Tables A1 and A2 [3]. National totals, not GCB's:

| 2025 | Transactions | Value | Average |
|---|---|---|---|
| ATM | 60.1 million | GHS 102.7 billion | GHS 1,707 |
| gh-link | 0.87 million | GHS 821 million | GHS 939 |
| GhIPSS Instant Pay | 202.8 million | GHS 712 billion | GHS 3,510 |
| POS terminals | 21.7 million | GHS 62.1 billion | GHS 2,858 |

The report gives no failure rate, so we do not claim one.

### An estimate for GCB's ATMs

**GCB has not published its failure numbers. This is our estimate, to be replaced by GCB's own.**

1. Ghana had 2,272 ATMs at the end of 2025 [3]. GCB says it has more than 340 [5], which is about 15%.
2. Ghana's ATMs handled 60.1 million transactions in 2025 [3].
3. If GCB's machines are used as much as the average, they handled about **9 million**.

| If this many go wrong | GCB cases a year | A month | Money stuck in a year |
|---|---|---|---|
| 1 in 1,000 | about 9,000 | about 750 | about GHS 15 million |
| 5 in 1,000 | about 45,000 | about 3,750 | about GHS 77 million |
| 10 in 1,000 | about 90,000 | about 7,500 | about GHS 154 million |

The money uses the national average of GHS 1,707 per ATM transaction. The failure rates are examples, not findings. GCB's machines may be busier or quieter than average, and some transactions are not withdrawals.

We make no estimate for transfers or shop payments, because GCB's share of them is not public. **The first thing we would ask GCB for** is one month of counts for each: payments, failures, reversals and complaints.

The average ATM withdrawal is well above our GHS 500 automatic limit, so many real refunds would need one staff approval unless GCB raises it.

Bank of Ghana's 2022 complaints report names "cash not dispensed at ATM but account debited", incomplete wallet to account transfers and delays in reversing funds among customers' complaints [4]. Its 2023 report lists the ATM complaint again, but complaints that reach the central bank are only the few that were not settled earlier: 695 of every kind in 2023, of which 357 were about banks [6].

## Changing a rule when GCB answers

Put only what changes in a file and start the app with `BANK_RULES=rules.json`:

```json
{"auto_wait_minutes": 120, "auto_limit": 100000, "refund_within": {"transfer_bank": [2, "working days"]}}
```

Money is in pesewas, so 100000 is GHS 1,000. A limit that no longer matches Bank of Ghana's is labelled "Team target" on screen.

## Sources

1. https://www.bog.gov.gh/wp-content/uploads/2019/08/Guidelines-on-Operations-of-Electronic-Payment-Channels-in-Ghana.pdf
2. https://www.bog.gov.gh/wp-content/uploads/2020/03/RECOURSE-MECHANISMS-FINAL-20-Feb-2017.pdf
3. https://www.bog.gov.gh/wp-content/uploads/2026/08/Payment-Systems-Annual-Report-2025.pdf
4. https://www.bog.gov.gh/wp-content/uploads/2023/05/2022-COMPLAINT-MANAGEMENT-REPORT.pdf
5. GCB Bank, 2025 Annual Report, summary: https://www.gcbbank.com.gh/group-results-and-reporting/462-2025-annual-report. We read the summary in search results on 29 December 2026. We could not open the full report, because the site's security certificate had expired.
6. https://www.bog.gov.gh/wp-content/uploads/2024/07/2023-COMPLAINTS-MANAGEMENT-REPORT_Publication.pdf
