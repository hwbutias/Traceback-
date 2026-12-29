"""Try to break it: a visitor sets up a payment and the real engine decides, in a private copy.

Nothing here decides about money. Each run builds a fresh Engine with the bank's own rules, sends it the
messages the visitor chose, and reports what it did. The demo's cases, refunds and audit log are not touched.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from itertools import product

from .auth import STAFF
from .engine import Engine, NotAllowed
from .models import REAL_FAILURE, Customer, Debit, Evidence, cedis
from .store import Store

START = datetime(2026, 12, 29, 9, 0)
KINDS = {  # channel, where, who holds the proof, system record of failure, unfamiliar wording, its meaning, record of success
    "transfer": ("transfer_wallet", "GCB app", "Wallet operator", "WALLET_CREDIT_FAILED", "wallet barred, value not loaded", "WALLET_REJECTED", "WALLET_CREDITED"),
    "shop": ("pos", "Shop till 1", "Shop's bank", "SALE VOID", "terminal aborted, sale cancelled at till", "MERCHANT_DECLINED", "SETTLED TO MERCHANT"),
    "atm": ("atm_own", "GCB ATM 1", "ATM record", "DISP-ERR E12 NOTES JAMMED", "transport jam, cash kept inside machine", "CASH_NOT_DISPENSED", "DISP-OK NOTES TAKEN"),
}
CHOICES = {
    "kind": list(KINDS),
    "amount": [200, 500, 800, 2500],
    "proof": ["system", "ai", "officer", "none", "delivered"],
    "warning": ["no", "yes"],
    "bank": ["no", "before", "after"],
    "who": ["nobody", "officer", "supervisor"],
}
APPROVE_AT, BANK_BEFORE, BANK_AFTER, OFFICER_CHECK, END = 35, 25, 60, 22, 65


def every_combination():
    return (dict(zip(CHOICES, v)) for v in product(*CHOICES.values()))


class _SureReader:
    """Stands in for an AI that is 95% sure the payment failed."""
    on = False

    def __init__(self, reason):
        self.reason = reason

    def read(self, source, raw):
        return (self.reason, .95, "llm") if source == "proof" else None


def run(rules, kind, amount, proof, warning, bank, who) -> dict:
    channel, place, partner, failed, unusual, meaning, success = KINDS[kind]
    if proof == "delivered":
        bank = "no"                                  # a bank does not undo a payment that went through
    card = channel in ("atm_own", "pos")
    cust = Customer("C1", "Test customer", "0990000001", "1000001234", device="usual phone")
    e = Engine([cust], replace(rules, mode="auto"), Store("sqlite://"), reader=_SureReader(meaning))
    at = lambda m: START + timedelta(minutes=m)
    d = Debit("D1", "GCB000001", "C1", channel, amount * 100, START, place, partner, 500_000,
              device="new phone" if warning == "yes" and not card else "usual phone")
    steps = [{"min": 0, "text": f"The customer is debited GHS {cedis(d.amount)}."}]
    say = lambda m, text, bad=False: steps.append({"min": m, "text": text, "bad": bad})

    def message(n, debit, source, raw, minute):
        return minute, Evidence(f"E{n}", source, raw, debit.ref, debit.terminal, debit.amount, debit.at, at(minute))
    queue = [message(1, d, "switch", "RC=91", 1)]
    raw = {"system": failed, "ai": unusual, "delivered": success}.get(proof)
    if raw:
        queue.append(message(2, d, "proof", raw, 2))
    e.add_debit(d)
    if warning == "yes" and card:
        o = Debit("D2", "GCB000002", "C1", channel, 5_000, at(6), "Another machine", partner, 500_000)
        e.add_debit(o)
        queue += [message(3, o, "switch", "RC=00", 7), message(4, o, "proof", success, 7)]
    if bank != "no":
        queue.append(message(5, d, "core", "AUTO-UNDO POSTED", BANK_BEFORE if bank == "before" else BANK_AFTER))

    case = lambda: e.cases.get(e.case_of.get("D1", ""))
    refused, seen, checks, opened, warned = "", 0, [], False, False
    for m in range(1, END + 1):
        for minute, ev in queue:
            if minute == m:
                e.add_evidence(ev)
                if ev.source == "core":
                    say(m, "The bank's own system returns the money.")
        e.tick(at(m))
        c = case()
        if c and not opened:
            opened = True
            say(m, {"system": "TraceBack opens a case. A system record says the payment failed.",
                    "ai": "TraceBack opens a case. The record uses words it does not know. AI is 95% sure it failed.",
                    "delivered": "TraceBack finds a record that the payment went through."}.get(proof, "TraceBack opens a case. No proof has arrived."))
        if c and c.risk and not warned:
            warned = True
            say(m, "Warning: " + "; ".join(x["name"] for x in c.risk_why).lower() + ".", True)
        if m == OFFICER_CHECK and proof == "officer" and c and c.open:
            e.record_check(c.id, "failed", "says the payment failed", STAFF["officer"], "officer", at(m))
            say(m, "The officer checks and records that the payment failed.")
        if m == APPROVE_AT and who != "nobody" and c and c.open:
            checks = e.money_checks(c, at(m), automatic=False, role=who, who=STAFF[who])
            try:
                e.approve(c.id, STAFF[who], who, at(m))
            except NotAllowed as x:
                refused = str(x)
                say(m, f"The {who} tries to approve a refund. TraceBack refuses.", True)
        paid = e.store.all_reversals()
        if len(paid) > seen:
            seen = len(paid)
            checks = c.checks
            say(m, f"GHS {cedis(c.refund_due)} goes back to the customer. " + (f"The {who} approved it." if c.resolution == "reversed_staff" else "Every fixed check passed."))
        if c and c.alarm and not any(s["text"].startswith("Alarm") for s in steps):
            say(m, "Alarm: the money may have gone back twice. A supervisor must review it.", True)
    c = case()
    checks = checks or c.checks or (e.money_checks(c, at(END), automatic=True) if proof != "delivered" else [])
    failing = [k["name"] for k in checks if not k["ok"]]
    return {"refunds": len(paid), "paid": sum(e.debits[i].amount for i in e.refunded), "how": c.resolution if paid else "", "alarm": bool(c.alarm),
            "refused": refused, "steps": steps, "checks": checks, "with": STAFF.get(e.desk(c), ""), "real_failure": c.type == REAL_FAILURE,
            **_verdict(c, len(paid), bank, who, proof, refused, failing, e.desk(c))}


def _verdict(c, refunds, bank, who, proof, refused, failing, desk) -> dict:
    """Plain words for what the engine did. Written after the fact: it changes nothing."""
    amount = f"GHS {cedis(c.refund_due)}"
    if refunds and c.alarm:
        return {"tone": "bad", "title": "TraceBack paid once, then the bank paid too",
                "why": "The 30-minute wait was not long enough here. TraceBack cannot stop the bank's own system, so it raises an alarm for a supervisor. It never takes money back by itself."}
    if refunds:
        by = f"the {who} approved it" if c.resolution == "reversed_staff" else "every fixed check passed, so no person was needed"
        return {"tone": "ok", "title": f"{amount} goes back, once", "why": f"There is proof that the payment failed, and {by}."}
    if c.resolution == "returned_by_bank":
        return {"tone": "ok", "title": "The bank paid first, so TraceBack does not pay", "why": "The customer gets the money once. TraceBack closes its case without a second refund."}
    if proof == "delivered":
        return {"tone": "stop", "title": "No refund. The payment went through", "why": "The customer gets proof of the payment instead, so they do not pay twice. There is nothing to approve."}
    if proof == "ai":
        why = "AI is only a suggestion, however sure it is. A person must confirm the record first."
    elif proof == "none":
        why = "There is no proof of what happened. Someone must check first."
    elif refused and "Checked by one person, approved by another" in failing:
        why = "The officer supplied the proof, so a different person must approve."
    elif refused and "Approver has authority" in failing:
        why = f"{amount} is above the officer's limit. Only a supervisor can approve it."
    elif refused:
        why = refused
    elif "No warning that needs a person" in failing:
        why = "There is a warning, so a person must look first. The claim is not refused."
    elif "Within the automatic limit" in failing:
        why = f"{amount} is above the automatic limit, so a person must approve."
    elif "Proof came from a system, not only from staff" in failing:
        why = "The proof came from a member of staff, so a different person must approve."
    else:
        why = "Not every check passed: " + ", ".join(failing).lower() + "."
    return {"tone": "stop", "title": "No money moves", "why": why + (f" The case is with the {STAFF[desk].lower()}." if desk else "")}
