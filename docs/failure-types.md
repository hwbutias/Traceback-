# Failure types and ownership (draft for GCB to confirm)

Everything here is the team's working proposal. GCB has not agreed it.

## The three case types

| Type | Meaning | What TraceBack does |
|---|---|---|
| Real failure | Debited, not delivered | Refund, or claim the money from whoever holds it |
| Temporary hold | Reserved, not final | Watch it, tell the customer, escalate if it does not clear |
| Delivered, not confirmed | It worked but looked failed | Send proof so nobody pays twice |

If records conflict or are missing, the case goes to a person.

## Who owns what

| Channel | Checked after | Owner | Where the proof comes from |
|---|---|---|---|
| GCB ATM | 5 min | ATM Operations | ATM journal |
| Other bank's ATM | 10 min | Interbank Claims | The other bank, over gh-link |
| Bank transfer | 10 min | Transfers Reconciliation | GhIPSS and the receiving bank |
| Mobile money | 10 min | Mobile Money Desk | G-Money or another wallet operator |
| Card at shop, online | 15 min | Merchant Services | Acquirer |
| GhQR | 10 min | Merchant Services | Acquirer |

## Deadlines

The customer must have the money back within 24 hours (GCB ATM) or 5 working days (other bank's ATM), as Bank of Ghana requires. Other channels: 7 days. See [where our rules come from](ghana-rules.md).

Our own steps: automatic refund 2 h, refund approval 8 h, investigation 24 h, claim 2 working days, hold 72 h. No step can be due after the refund limit. Past the deadline, the case is escalated to the owner's supervisor.

## Questions for GCB

1. Are these the right owners and deadlines, and are the 2018 Bank of Ghana limits still current?
2. What are the real reason codes and message formats?
3. How long after a failure can GCB's own automatic reversal still arrive? We wait 30 minutes. If the true figure is longer, that setting must rise or customers could be paid twice.
4. What automatic refund limit, if any, would compliance accept? We use GHS 500.
5. How many of these failures happen each month, and how long do they take to resolve today?
