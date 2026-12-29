"""The case engine: match, detect, diagnose, prioritise, route and act.

Rules decide money. The AI layer may suggest a case type or read an unfamiliar
message, but nothing it returns can satisfy the money checks in `money_checks`.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta

from . import messages
from .codes import REASONS, WITH_OTHER_PARTY, clean_ref, read_by_rules
from .config import BankRules, add_time
from .auth import STAFF
from .models import (DELIVERED, HOLD, REAL_FAILURE, UNDETERMINED, Case, Customer, Debit, Evidence, cedis)
from .store import Store

SYSTEM = "TraceBack rules"


class NotAllowed(Exception):
    """A fixed check refused the action."""


class Engine:
    def __init__(self, customers: list[Customer], rules: BankRules | None = None,
                 store: Store | None = None, reader=None, classifier=None):
        self.rules = rules or BankRules()
        self.store = store or Store()
        self.reader = reader            # reads unfamiliar message formats
        self.classifier = classifier    # suggests a case type when evidence is silent
        self.customers = {c.id: c for c in customers}
        self.debits: dict[str, Debit] = {}
        self.by_ref: dict[str, str] = {}
        self.by_place: dict[tuple, list[str]] = defaultdict(list)
        self.by_customer: dict[str, list[str]] = defaultdict(list)
        self.evidence: dict[str, list[Evidence]] = defaultdict(list)
        self.seen: set[str] = set()
        self.unmatched: list[Evidence] = []
        self.waiting: dict[str, datetime] = {}
        self.completed: set[str] = set()
        self.dirty: set[str] = set()
        self.cases: dict[str, Case] = {}
        self.case_of: dict[str, str] = {}
        self.refunded: dict[str, tuple] = {}     # debit id -> (at, amount, automatic)
        self.sent: set[tuple] = set()
        self.callbacks: list[dict] = []
        self.shared: list[dict] = []             # evidence sent to other banks for their own customers

    # ---------- intake and matching ----------
    def add_debit(self, d: Debit):
        if d.id in self.debits:
            return
        self.debits[d.id] = d
        self.by_ref[clean_ref(d.ref)] = d.id
        self.by_place[(d.terminal, d.amount)].append(d.id)
        self.by_customer[d.customer].append(d.id)
        self.waiting[d.id] = d.at + timedelta(minutes=self.rules.window_minutes[d.channel])

    def add_evidence(self, e: Evidence):
        if e.id in self.seen:           # the same message delivered twice counts once
            return
        self.seen.add(e.id)
        e.reason = read_by_rules(e.source, e.raw)
        e.read_by, e.read_confidence = "rules", 1.0
        if e.reason == "UNKNOWN":
            e.read_confidence = 0.0
            if self.reader:
                got = self.reader.read(e.source, e.raw)
                if got:
                    e.reason, e.read_confidence, e.read_by = got
        if not self._attach(e):
            self.unmatched.append(e)

    def _attach(self, e: Evidence) -> bool:
        did = self.by_ref.get(clean_ref(e.ref))
        if did:
            e.match = "exact"
        else:
            near = [i for i in self.by_place.get((e.terminal, e.amount), [])
                    if abs((self.debits[i].at - e.at).total_seconds()) <= self.rules.match_seconds]
            if len(near) != 1:          # never guess between two look-alike payments
                return False
            did, e.match = near[0], "probable"
        self.evidence[did].append(e)
        self.dirty.add(did)
        return True

    # ---------- the clock ----------
    def tick(self, now: datetime):
        with self.store.tx():
            self.unmatched = [e for e in self.unmatched if not self._attach(e)]
            due = {i for i, t in self.waiting.items() if t <= now}
            for did in sorted(due | {i for i in self.dirty if i not in self.waiting}, key=lambda i: (self.debits[i].at, i)):
                self._evaluate(self.debits[did], now)
                self.waiting.pop(did, None)
                self.dirty.discard(did)
            for c in list(self.cases.values()):
                if not c.open:
                    continue
                self._new_warnings(c, now)
                self._prioritise(c, now)
                self._watch_pickup(c, now)
                if c.status == "auto_pending" and c.execute_at <= now:
                    self._run_auto(c, now)
                if c.open and c.deadline and now > c.deadline and not c.escalated:
                    c.escalated = True
                    self._note(c, now, SYSTEM, "escalated", f"No reply from {c.debit.partner}. An officer must call its dispute desk."
                               if c.status == "claim_sent" else f"Deadline passed. Sent to the {c.owner} supervisor.")
                    self._save(c)

    def _split(self, did):
        ev = self.evidence[did]
        g = defaultdict(list)
        # The latest finding by a person settles a disagreement between earlier system messages.
        staff = [e for e in ev if e.read_by == "staff"]
        verdict = REASONS[staff[-1].reason][0] if staff else ""
        for e in ev:
            kind = REASONS[e.reason][0]
            if staff and kind in ("failed", "delivered") and kind != verdict and e.arrives <= staff[-1].arrives:
                continue
            g[kind].append(e)
        return g

    def _evaluate(self, d: Debit, now):
        g = self._split(d.id)
        case = self.cases.get(self.case_of.get(d.id, ""))
        back = [e for e in g["reversed"] if e.hard]
        if back:
            if d.id in self.refunded:
                self._alarm_double(case, now)
            elif case:
                if case.open:
                    self._bank_returned(case, back[-1], now)
                elif case.resolution in ("proof_sent", "declined"):
                    self._raise_alarm(case, now, "Bank returned the money after this case was closed",
                                      "The bank returned money that this case said was not owed. A supervisor must review.")
            else:
                self.completed.add(d.id)
            return
        delivered = [e for e in g["delivered"] if e.amount == d.amount and e.read_by != "model" and e.read_by != "llm"]
        clean = delivered and not g["failed"] and not g["pending"] and g["ok"]
        if clean and not case:
            self.completed.add(d.id)
            return
        if not case:
            case = self._open(d, now)
        elif case.resolution in ("reversed_auto", "reversed_staff"):
            if g["delivered"]:
                self._reopen_after_refund(case, now)
            return
        self._diagnose(case, g, now)

    def _open(self, d, now, origin="detected", report="") -> Case:
        c = Case(id=f"TB-{len(self.cases) + 1:04d}", debit=d, opened=now, origin=origin, report=report)
        self.cases[c.id] = c
        self.case_of[d.id] = c.id
        self.completed.discard(d.id)
        self._note(c, now, SYSTEM, "case_opened",
                   "Customer reported a problem." if origin == "customer_report"
                   else f"Debit of GHS {cedis(d.amount)} had no clean completion within "
                        f"{self.rules.window_minutes[d.channel]} minutes.")
        return c

    # ---------- diagnosis ----------
    def _diagnose(self, c: Case, g, now):
        d = c.debit
        if not c.open:                      # new evidence reopens a closed case
            c.resolution, c.resolved, c.action = "", None, ""
        full = [e for e in g["delivered"] if e.amount == d.amount]
        odd = [e for e in g["delivered"] if e.amount != d.amount]
        failed, pending = g["failed"], g["pending"]
        proof_pending = [e for e in pending if e.source == "proof"]

        def settle(kind, evs, basis="evidence"):
            best = max(evs, key=lambda e: (e.hard, e.read_confidence))
            conf = 0.98 if best.hard else 0.85 if best.read_by == "rules" else round(best.read_confidence, 2)
            return kind, REASONS[best.reason][1], conf, basis

        if (failed and g["delivered"]) or odd:
            out = (UNDETERMINED, "The records disagree with each other", 0.0, "evidence")
        elif failed:
            out = settle(REAL_FAILURE, failed)
        elif full:
            out = settle(DELIVERED, full)
        elif proof_pending or pending:
            out = settle(HOLD, proof_pending or pending)
        elif self._charged_before(d):
            first = self._charged_before(d)
            out = (UNDETERMINED, f"The same transfer was already charged at {first.at:%H:%M} and went through, so this looks like a double debit", 0.0, "none")
        elif self.classifier:
            kind, p = self.classifier.predict(d, self.evidence[d.id])
            sw = [e.reason for e in self.evidence[d.id] if e.source == "switch" and REASONS[e.reason][0] != "ok"]
            likely = f"{REASONS[sw[-1]][1]}, and no proof has arrived" if sw and sw[-1] != "UNKNOWN" else "No proof has arrived"
            out = (kind, likely, round(p, 2), "model")
        else:
            out = (UNDETERMINED, "No proof has arrived yet", 0.0, "none")
        if c.origin == "customer_report" and out[0] == DELIVERED:
            # The customer disputes records that look complete, so a person looks again.
            out = (UNDETERMINED, "Customer disputes a payment our records show as completed", 0.0, "evidence")

        c.type, c.cause, c.confidence, c.basis = out
        if not c.first_type:
            c.first_type = c.type
        c.refund_due = d.amount - max([e.amount for e in failed if e.reason == "PARTIAL_DISPENSE"], default=0)
        self._assess_risk(c)
        self._prioritise(c, now)
        self._note(c, now, SYSTEM if c.basis != "model" else "AI classifier", "diagnosed",
                   f"{c.type.replace('_', ' ')}: {c.cause}", confidence=c.confidence, basis=c.basis,
                   evidence=[e.id for e in self.evidence[d.id]])
        self._route(c, now)

    def _assess_risk(self, c: Case):
        """Warnings only decide whether a person looks first. They never decline a claim."""
        d, pts, scored, always = c.debit, self.rules.risk_points, [], []
        end = d.at + timedelta(minutes=self.rules.elsewhere_minutes)
        if d.channel in ("atm_own", "atm_other", "pos"):
            for i in self.by_customer[d.customer]:
                o = self.debits[i]
                if i != d.id and d.at < o.at <= end and o.terminal != d.terminal \
                        and i in self.completed and o.channel in ("atm_own", "atm_other", "pos"):
                    scored.append(("card_elsewhere", "Card worked at another terminal minutes later"))
                    break
        if self._charged_before(d):
            always.append("Possible double debit: same receiver and amount minutes earlier")
        if self._repeats(c) >= self.rules.repeat_count:
            scored.append(("repeat_claims", f"{self._repeats(c)} cases in {self.rules.repeat_days} days"))
        known = self.customers[d.customer].device
        if d.device and known and d.device != known:
            scored.append(("new_device", "Sent from a phone this customer has not used before"))
        if c.origin == "customer_report":
            always.append("Opened from a customer report")
        c.risk_why = [{"name": text, "points": pts[k]} for k, text in scored]
        c.risk = min(100, sum(pts[k] for k, _ in scored))
        c.flags = [text for _, text in scored] + always
        c.needs_review = bool(always) or c.risk >= self.rules.risk_review_from or (self.rules.any_warning_needs_person and bool(scored))

    def _new_warnings(self, c: Case, now) -> list[str]:
        """A later payment can bring a warning after the case was opened, so staff must not see an old score."""
        if c.alarm or c.debit.id in self.refunded:       # an alarm keeps its own flag until a supervisor reviews it
            return []
        before = set(c.flags)
        self._assess_risk(c)
        new = [f for f in c.flags if f not in before]
        if new:
            self._note(c, now, SYSTEM, "new_warning", "; ".join(new), risk=c.risk)
            self._save(c)
        return new

    def _charged_before(self, d):
        """An earlier transfer of the same amount to the same person that did go through."""
        if not d.payee:
            return None
        gap = timedelta(minutes=self.rules.double_debit_minutes)
        return next((o for o in (self.debits[i] for i in self.by_customer[d.customer]) if o.id != d.id and o.payee == d.payee
                     and o.amount == d.amount and timedelta(0) <= d.at - o.at <= gap and o.id in self.completed), None)

    def _repeats(self, c, days=None):
        since = c.opened - timedelta(days=days or self.rules.repeat_days)
        return sum(1 for i in self.by_customer[c.debit.customer]
                   if i in self.case_of and since <= self.cases[self.case_of[i]].opened <= c.opened)

    def _prioritise(self, c: Case, now):
        """Changes the order of work only. It never decides whether a claim is paid."""
        d, cust = c.debit, self.customers[c.debit.customer]
        share = min(1.0, d.amount / max(d.balance_before, 1))
        r, w = self.rules, self.rules.priority_points
        hours, others = (now - d.at).total_seconds() / 3600, self._repeats(c, r.priority_repeat_days) - 1
        why = [("Share of balance taken", round(w["balance"] * share), f"{share:.0%} of balance"),
               ("Time waiting", round(w["waiting"] * min(1, hours / r.waiting_target_hours)), f"{hours:.1f} of {r.waiting_target_hours} hours"),
               ("Repeat failure", w["repeat"] if others > 0 else 0, f"{max(others, 0)} other in {r.priority_repeat_days} days"),
               ("Customer says it is urgent", w["urgent"] if c.urgent else 0, c.urgent or "Not said"),
               ("Can only be reached by phone call", w["voice_only"] if cust.contact == "voice" else 0, "Yes" if cust.contact == "voice" else "No")]
        c.priority_why = [{"name": n, "points": p, "detail": t} for n, p, t in why]
        c.priority = sum(p for _, p, _ in why)

    # ---------- routing ----------
    def _with_other_party(self, c):
        # Settlement over gh-link is final, so other-bank ATM money must be claimed back.
        return c.debit.channel == "atm_other" or any(
            e.reason in WITH_OTHER_PARTY for e in self.evidence[c.debit.id])

    def _route(self, c: Case, now):
        r, owner = self.rules, self.rules.owners[c.debit.channel]
        g = self._split(c.debit.id)
        hard_fail = any(e.hard for e in g["failed"])
        claim_ev = [e for e in g["claim"] if e.hard]
        if claim_ev:
            c.claim = "accepted" if claim_ev[-1].reason == "CLAIM_ACCEPTED" else "rejected"
        c.checks, c.execute_at = [], None
        if c.type == DELIVERED and c.basis == "evidence" and any(e.hard for e in g["delivered"]):
            self._set(c, now, "send_proof", owner)
            self._message(c, "proof", now)
            self._tell_merchant(c, now)
            return self._resolve(c, now, "proof_sent", SYSTEM, "Sent the customer proof that the payment completed.")
        if c.type == HOLD and c.basis == "evidence":
            c.status = "monitoring"
            self._set(c, now, "monitor_hold", owner)
            self._message(c, "hold", now)
        elif c.type == REAL_FAILURE and c.basis == "evidence" and hard_fail:
            if self._with_other_party(c) and c.claim in ("", "sent"):
                c.status = "claim_sent"
                if not c.claim:
                    c.claim = "sent"
                    self._note(c, now, SYSTEM, "claim_sent", f"Evidence-backed claim sent to {c.debit.partner}.",
                               packet=self.claim_packet(c))
                self._set(c, now, "claim", owner)
                self._message(c, "claim", now)
            elif c.claim == "rejected":
                c.status = "investigating"
                self._set(c, now, "investigate", owner)
            else:
                c.checks = self.money_checks(c, now, automatic=True)
                if all(k["ok"] for k in c.checks):
                    c.status = "auto_pending"
                    c.execute_at = max(now, c.debit.at + timedelta(minutes=r.auto_wait_minutes))
                    self._set(c, now, "auto_reverse", owner)
                else:
                    c.status = "awaiting_approval"
                    self._set(c, now, "approve_refund", owner)
                # Do not promise a refund while a doubtful claim is with a person.
                self._message(c, "checking" if c.needs_review else "refund_coming", now)
        else:
            c.status = "investigating"
            self._set(c, now, "investigate", owner)
            self._message(c, "checking", now)
        self._save(c)

    def _set(self, c, now, action, owner):
        if c.action != action:
            c.action = action
            due = now + timedelta(hours=self.rules.deadline_hours.get(action, 24))
            if action == "claim":
                due = add_time(now, self.rules.claim_reply_working_days, "working days")
            # A step can never be due later than the date the customer must have the money back.
            c.deadline, c.escalated = min(due, self.rules.refund_by(c.debit.channel, c.debit.at)), False
            self._note(c, now, SYSTEM, "routed", f"{action.replace('_', ' ')} · {owner} · due {c.deadline:%d %b %H:%M}")
        c.owner = owner

    def claim_packet(self, c) -> dict:
        """Holds the details Bank of Ghana 6.0(3) lists for a wrongful-debit claim. Accounts stay masked."""
        d, cust = c.debit, self.customers[c.debit.customer]
        return {"issuer": "GCB Bank", "to": d.partner, "customer": cust.name, "account": f"****{cust.account[-4:]}",
                "file_before": (d.at + timedelta(days=self.rules.claim_max_age_days)).isoformat(), "reference": d.ref, "amount_pesewas": c.refund_due, "time": d.at.isoformat(),
                "terminal": d.terminal, "reason": [e.reason for e in self.evidence[d.id] if e.hard],
                "evidence": [e.raw for e in self.evidence[d.id] if e.hard and e.source == "proof"]}

    # ---------- money ----------
    def second_person_needed(self, c) -> set[str]:
        """Names of staff whose word the refund rests on: they supplied the proof, or overruled a delivery
        record. One of them alone may not also release the money."""
        g = self._split(c.debit.id)
        if any(e.from_system and e.reason == "CLAIM_ACCEPTED" for e in g["claim"]):
            return set()
        overruled = any(REASONS[e.reason][0] == "delivered" for e in self.evidence[c.debit.id])
        if not overruled and any(e.from_system for e in g["failed"]):
            return set()
        return {e.confirmed_by for e in g["failed"] if e.confirmed_by}

    def money_checks(self, c: Case, now, automatic: bool, role: str = "", who: str = "") -> list[dict]:
        """Deterministic gate. AI confidence is deliberately not an input."""
        d, r = c.debit, self.rules
        ev = self.evidence[d.id]
        g = self._split(d.id)
        hard, against = [e for e in g["failed"] if e.hard], g["delivered"]
        out = []

        def check(name, ok, detail):
            out.append({"name": name, "ok": bool(ok), "detail": detail})
        check("Hard evidence of failure", hard, hard[-1].raw if hard else "None on file")
        overruled = [e for e in ev if REASONS[e.reason][0] == "delivered" and e not in against]
        check("No standing record says it was delivered", not against, against[0].raw if against
              else f"Overruled by a staff check: {overruled[0].raw}" if overruled else "None found")
        check("Not already refunded", d.id not in self.refunded and not self.store.reversal(d.id)
              and not any(REASONS[e.reason][0] == "reversed" for e in ev), "Checked ledger and bank undo")
        check("Money is in GCB's hands", not self._with_other_party(c) or c.claim == "accepted",
              "Claim accepted" if c.claim == "accepted" else "Held by another institution"
              if self._with_other_party(c) else "Never left GCB")
        wait = d.at + timedelta(minutes=r.auto_wait_minutes)
        if not automatic or c.status == "auto_pending":      # automatic refunds are scheduled for after the wait
            check("Bank's own undo has had time to arrive", now >= wait, f"From {wait:%H:%M}")
        check("Amount is valid", 0 < c.refund_due <= d.amount, f"GHS {cedis(c.refund_due)} of {cedis(d.amount)}")
        people = self.second_person_needed(c)
        if not automatic:
            check("Checked by one person, approved by another", not people or (who and people - {who}),
                  f"{', '.join(sorted(people))} supplied the proof, so someone else must approve" if people else "Proof came from a system")
            check("Approver has authority", role == "supervisor" or (role == "officer" and d.amount <= r.supervisor_above),
                  f"Above GHS {cedis(r.supervisor_above)} needs a supervisor" if role else "Nobody is signed in")
            return out
        mine = [(a, m) for i, (a, m, auto) in self.refunded.items()
                if auto and self.debits[i].customer == d.customer and a.date() == now.date()]
        check("Automatic mode is on", r.mode == "auto", f"Mode: {r.mode.replace('_', ' ')}")
        check("Within the automatic limit", c.refund_due <= r.auto_limit, f"Limit GHS {cedis(r.auto_limit)}")
        check("Full failure, not partial", c.refund_due == d.amount, "Partial cases need a person")
        check("Evidence amount agrees", hard and all(e.amount == d.amount for e in hard), "Must equal the debit")
        check("Within the customer's daily cap", len(mine) < r.auto_daily_count
              and sum(m for _, m in mine) + c.refund_due <= r.auto_daily_total, f"{len(mine)} automatic today")
        check("Proof came from a system, not only from staff", hard and not people, f"Supplied by {', '.join(sorted(people))}" if people else "System record")
        check(f"Risk score below {r.risk_review_from}", c.risk < r.risk_review_from, f"{c.risk} of 100")
        check("No warning that needs a person", not c.needs_review, "; ".join(c.flags) or "None")
        return out

    def _run_auto(self, c, now):
        self._assess_risk(c)
        c.checks = self.money_checks(c, now, automatic=True)     # everything is checked again at the last moment
        if all(k["ok"] for k in c.checks):
            self._pay(c, now, SYSTEM, "reversed_auto")
        else:
            c.status = "awaiting_approval"
            self._note(c, now, SYSTEM, "auto_stopped", "; ".join(k["name"] for k in c.checks if not k["ok"]))
            self._set(c, now, "approve_refund", c.owner)
            self._save(c)

    def _pay(self, c, now, by, how, reason=""):
        d = c.debit
        proof = [{"id": e.id, "reason": e.reason, "raw": e.raw, "confirmed_by": e.confirmed_by}
                 for e in self.evidence[d.id] if e.hard and REASONS[e.reason][0] in ("failed", "claim")]
        with self.store.tx():
            self.store.post_reversal(d.id, c.id, c.refund_due, by, now, [p["id"] for p in proof])
            self._note(c, now, by, "reversal_posted", f"GHS {cedis(c.refund_due)} returned to the customer (simulated).",
                       amount=c.refund_due, debit=d.id, evidence=proof, checks=c.checks, note=reason)
        self.refunded[d.id] = (now, c.refund_due, how == "reversed_auto")
        self._message(c, "refunded", now)
        self._resolve(c, now, how, by, "")

    # ---------- staff actions ----------
    def approve(self, case_id, staff, role, now, reason=""):
        c = self._need_open(case_id)
        if self.rules.mode == "shadow":
            raise NotAllowed("Shadow mode only recommends. No refunds can be posted.")
        if c.type != REAL_FAILURE:
            raise NotAllowed("Only a confirmed failure can be refunded.")
        with self.store.tx():
            new = self._new_warnings(c, now)
        if new:
            raise NotAllowed("A new warning has appeared: " + "; ".join(new) + ". Look at it, then approve again if you still agree.")
        with self.store.tx():
            checks = self.money_checks(c, now, automatic=False, role=role, who=staff)
            bad = [f"{k['name']} ({k['detail']})" for k in checks if not k["ok"]]
            if bad:
                self._note(c, now, staff, "approval_refused", "; ".join(bad))
            else:
                c.checks = checks
                self._pay(c, now, f"{staff} ({role})", "reversed_staff", reason)
        if bad:
            raise NotAllowed("Refund refused. Check not passed: " + "; ".join(bad))
        return c

    def reject(self, case_id, staff, role, now, reason):
        c = self._need_open(case_id)
        if role not in ("officer", "supervisor"):
            raise NotAllowed("Your role cannot close cases.")
        if c.debit.amount > self.rules.supervisor_above and role != "supervisor":
            raise NotAllowed(f"Above GHS {cedis(self.rules.supervisor_above)}, only a supervisor can decline.")
        if not reason.strip():
            raise NotAllowed("A reason is required to decline a refund.")
        with self.store.tx():
            self._message(c, "rejected", now)
            self._resolve(c, now, "declined", f"{staff} ({role})", reason)
        return c

    def confirm_reading(self, case_id, evidence_id, staff, role, now):
        """A person checks a message the AI read, or a match that was only probable."""
        c = self._need_open(case_id)
        if role not in ("officer", "supervisor"):
            raise NotAllowed("Your role cannot confirm evidence.")
        e = next((x for x in self.evidence[c.debit.id] if x.id == evidence_id), None)
        if e is None or e.reason == "UNKNOWN":
            raise NotAllowed("There is no reading to confirm.")
        if e.hard:                  # otherwise a second name would replace the first and undo the two-person rule
            raise NotAllowed(f"{e.confirmed_by} already confirmed this. Record your own check instead." if e.confirmed_by else "This is already hard evidence.")
        with self.store.tx():
            e.confirmed_by = staff
            self._note(c, now, f"{staff} ({role})", "evidence_confirmed", f"{e.reason}: {e.raw}", evidence=e.id)
            self._diagnose(c, self._split(c.debit.id), now)
            self._hand_over(c)
        return c

    def record_check(self, case_id, outcome, note, staff, role, now):
        """A person looked at the source (for example the ATM cash count) and records what they found."""
        c = self._need_open(case_id)
        if role not in ("officer", "supervisor"):
            raise NotAllowed("Your role cannot record evidence.")
        if outcome not in ("failed", "delivered"):
            raise NotAllowed("Outcome must be failed or delivered.")
        if not note.strip():
            raise NotAllowed("Say what you checked, for example the cash count sheet.")
        d = c.debit
        fail = {"atm": "CASH_NOT_DISPENSED", "transfer": "BENEFICIARY_REJECTED", "merchant": "MERCHANT_DECLINED"}
        if d.channel == "transfer_wallet":
            fail["transfer"] = "WALLET_REJECTED"
        with self.store.tx():
            e = Evidence(id=f"S{len(self.seen) + 1}", source="proof", raw=f"Staff check: {note}", ref=d.ref,
                         terminal=d.terminal, amount=d.amount, at=now, arrives=now, match="exact", read_by="staff",
                         reason=fail[d.family] if outcome == "failed" else "DELIVERED",
                         read_confidence=1.0, confirmed_by=staff)
            self.seen.add(e.id)
            self.evidence[d.id].append(e)
            self._note(c, now, f"{staff} ({role})", "evidence_recorded", e.raw, outcome=outcome, evidence=e.id)
            if outcome == "delivered" and c.origin == "customer_report":
                c.origin = "reviewed_report"
            self._diagnose(c, self._split(d.id), now)
            self._hand_over(c)
        return c

    def customer_report(self, debit_id, note, now) -> Case:
        """Silent failures are invisible to matching, so customers can open a case too."""
        d = self.debits[debit_id]
        if d.id in self.case_of:
            return self.cases[self.case_of[d.id]]
        with self.store.tx():
            c = self._open(d, now, "customer_report", note)
            self.waiting.pop(d.id, None)
            self._diagnose(c, self._split(d.id), now)
        return c

    # ---------- who is working on it ----------
    def _watch_pickup(self, c, now):
        """A high-priority case must be in a named person's hands within the hour."""
        if not (self.needs_person(c) and self.rules.band(c.priority) == "high") or c.assigned:
            c.pickup_by = None
            return
        if not c.pickup_by:
            c.pickup_by = now + timedelta(minutes=self.rules.high_pickup_minutes)
            self._note(c, now, SYSTEM, "high_priority", f"High priority, {c.priority} of 100. {c.owner} must take it by {c.pickup_by:%d %b %H:%M}.")
            self._save(c)
        elif now > c.pickup_by and not c.pickup_missed:
            c.pickup_missed = True
            self._note(c, now, SYSTEM, "escalated", f"Nobody took this high-priority case in time. Sent to the {c.owner} supervisor.")
            self._save(c)

    def take(self, case_id, staff, role, now):
        c = self._need_open(case_id)
        if role not in ("officer", "supervisor"):
            raise NotAllowed("Your role cannot take cases.")
        if c.assigned == staff:
            raise NotAllowed("You already have this case.")
        if c.assigned and role != "supervisor":
            raise NotAllowed(f"{c.assigned} has this case. A supervisor can move it.")
        with self.store.tx():
            self._note(c, now, f"{staff} ({role})", "case_taken", f"Moved from {c.assigned}." if c.assigned else "Took the case.")
            if role == "supervisor":
                c.passed_to = role              # it stays with the supervisor once the late mark is cleared
            c.assigned, c.left, c.pickup_by, c.pickup_missed = staff, "", None, False
            self._save(c)
        return c

    def ran_late(self, c) -> bool:
        """The officer did not act in time, so it went up to the supervisor."""
        return c.pickup_missed or (c.escalated and c.status in ("awaiting_approval", "investigating"))

    def desk(self, c) -> str:
        """The one role whose turn it is. Fixed rules first, then what a person handed over."""
        if c.alarm:
            return "supervisor"
        if not c.open:
            return ""
        if c.status == "awaiting_approval":
            if c.debit.amount > self.rules.supervisor_above:
                return "supervisor"
            proof = self.second_person_needed(c)            # whoever supplied the proof may not approve
            if len(proof) == 1 and proof <= {STAFF["officer"], STAFF["supervisor"]}:
                return "supervisor" if STAFF["officer"] in proof else "officer"
        return c.passed_to or ("supervisor" if self.ran_late(c) else "officer")

    def _hand_over(self, c):
        """When the rules move a case to another role, that person has not started it yet."""
        if c.assigned in STAFF.values() and c.assigned != STAFF.get(self.desk(c)):
            c.assigned = c.left = ""
            self._save(c)

    def can_pass(self, c, role) -> list[str]:
        """Who this role may hand the case to right now."""
        at = self.desk(c)
        if not c.open or not self.needs_person(c) or role not in (at, "manager"):
            return []
        to = "officer" if at == "supervisor" else "supervisor"
        was, c.passed_to = c.passed_to, to
        ok = self.desk(c) == to                             # a large refund cannot be handed down, for example
        c.passed_to = was
        return [to] if ok else []

    def pass_on(self, case_id, to, note, staff, role, now):
        """Hands the case to the next role with a note. It moves no money and changes no evidence."""
        c = self._need_open(case_id)
        if to not in self.can_pass(c, role):
            raise NotAllowed("This case cannot be passed there now.")
        if not note.strip():
            raise NotAllowed("Say what you did and what they should do next.")
        with self.store.tx():
            self._note(c, now, f"{staff} ({role})", "passed_on", f"To the {STAFF[to].lower()}: {note.strip()}")
            c.passed_to, c.assigned, c.left, c.pickup_by, c.pickup_missed = to, "", "", None, False
            self._save(c)
        return c

    def can_leave(self, c, role) -> bool:
        """Someone has taken it, and this is that person or the manager."""
        at = self.desk(c)
        return c.open and bool(c.assigned) and self.needs_person(c) and at in STAFF and role in (at, "manager")

    def leave(self, case_id, note, staff, role, now):
        """Puts an unfinished case back for a colleague in the same role. Every deadline keeps running."""
        c = self._need_open(case_id)
        if not self.can_leave(c, role):
            raise NotAllowed("Nobody has taken this case, so it cannot be left.")
        if not note.strip():
            raise NotAllowed("Say what was done and what is left to do.")
        with self.store.tx():
            self._note(c, now, f"{staff} ({role})", "case_left", f"For another {STAFF[self.desk(c)].lower()}: {note.strip()}")
            c.assigned, c.left = "", note.strip()
            self._save(c)
        return c

    def add_note(self, case_id, text, staff, role, now):
        """Any signed-in staff member may add a note, on open and closed cases. Notes are never evidence."""
        c = self.cases.get(case_id)
        if c is None:
            raise NotAllowed("No such case.")
        if not text.strip():
            raise NotAllowed("Write the note first.")
        with self.store.tx():
            c.notes.append({"at": now.isoformat(), "by": staff, "text": text.strip()})
            self._note(c, now, f"{staff} ({role})", "note_added", text.strip())
            self._save(c)
        return c

    def _need_open(self, case_id) -> Case:
        c = self.cases.get(case_id)
        if c is None:
            raise NotAllowed("No such case.")
        if not c.open:
            raise NotAllowed("This case is already closed.")
        return c

    # ---------- closing ----------
    def _bank_returned(self, c, e, now):
        hold = e.reason == "HOLD_RELEASED"
        self._message(c, "released" if hold else "refunded", now)
        if c.type == UNDETERMINED or c.basis == "model":
            c.type, c.basis = (HOLD if hold else REAL_FAILURE), "evidence"
        self._resolve(c, now, "hold_released" if hold else "returned_by_bank", "Core banking", REASONS[e.reason][1])

    def _resolve(self, c, now, how, by, text):
        c.status, c.resolution, c.resolved = "resolved", how, now
        self._note(c, now, by, "case_closed", text or how.replace("_", " "))
        self._save(c)

    def _raise_alarm(self, c, now, flag, text):
        """Once per case and kind. It stays with a supervisor until they write down what was done."""
        if c and flag not in c.flags:
            c.flags.append(flag)
            c.alarm = flag
            self._note(c, now, SYSTEM, "alarm", text)
            self._save(c)

    def _reopen_after_refund(self, c, now):
        self._raise_alarm(c, now, "Delivery confirmed after refund",
                          "A record now says this payment was delivered, after it was refunded. A supervisor must review.")

    def _alarm_double(self, c, now):
        self._raise_alarm(c, now, "Bank undo arrived after our refund", "Possible double refund. A supervisor must review.")

    # ---------- records ----------
    def _message(self, c, stage, now):
        if (c.id, stage) in self.sent or self.rules.mode == "shadow":
            return
        self.sent.add((c.id, stage))
        cust = self.customers[c.debit.customer]
        body = messages.render(stage, cust.language, c.debit, c.id, c.refund_due, cust.contact)
        self.store.add_message(c.id, cust.id, cust.contact, cust.language, stage, body, now)
        self._note(c, now, SYSTEM, "customer_told", f"{cust.contact} · {stage.replace('_', ' ')}")

    def _tell_merchant(self, c, now):
        """The shop also saw a failure, so it gets the same proof, without the customer's name or account."""
        if c.debit.family != "merchant" or (c.id, "merchant_proof") in self.sent or self.rules.mode == "shadow":
            return
        self.sent.add((c.id, "merchant_proof"))
        self.store.add_message(c.id, "MERCHANT", "merchant", "en", "merchant_proof", messages.merchant_proof(c.debit, c.id), now)
        self._note(c, now, SYSTEM, "merchant_told", f"Proof sent to {c.debit.terminal} through {c.debit.partner}")

    # ---------- other banks ----------
    def needs_person(self, c) -> bool:
        return bool(c.alarm) or c.status in ("awaiting_approval", "investigating") or (c.status in ("claim_sent", "monitoring") and c.escalated)

    def review_alarm(self, case_id, note, staff, role, now):
        """A supervisor records what was done about a refund that a later record contradicts. Moves no money."""
        c = self.cases.get(case_id)
        if c is None or not c.alarm:
            raise NotAllowed("There is no alarm to review.")
        if role != "supervisor":
            raise NotAllowed("Only a supervisor can review an alarm.")
        if not note.strip():
            raise NotAllowed("Say what you found and what was done.")
        with self.store.tx():
            self._note(c, now, f"{staff} ({role})", "alarm_reviewed", f"{c.alarm}: {note.strip()}")
            c.alarm = ""
            self._save(c)
        return c

    def log_partner_call(self, case_id, note, staff, role, now):
        """The officer rang the other bank about a late claim. Gives it one more working day."""
        c = self._need_open(case_id)
        if role not in ("officer", "supervisor"):
            raise NotAllowed("Your role cannot chase claims.")
        if c.status != "claim_sent":
            raise NotAllowed("There is no claim waiting for a reply.")
        if not note.strip():
            raise NotAllowed("Say who you spoke to and what they said.")
        c.deadline, c.escalated = add_time(now, 1, "working days"), False
        self._note(c, now, f"{staff} ({role})", "partner_called", f"Called {c.debit.partner}: {note.strip()} Next check {c.deadline:%d %b %H:%M}.")
        self._save(c)
        return c

    def help_other_bank(self, kind, bank, ref, place, amount, raw, now) -> dict:
        """Another bank's customer failed on GCB's side. GCB holds the proof, so it sends it without being asked."""
        reason = read_by_rules("proof", raw)
        sure = REASONS[reason][0] == "failed"
        item = {"id": f"OB-{len(self.shared) + 1:03d}", "kind": kind, "bank": bank, "ref": ref, "place": place, "amount": amount, "at": now,
                "evidence": raw, "cause": REASONS[reason][1], "sent": sure and self.rules.mode != "shadow"}
        self.shared.append(item)
        self.store.log(now, SYSTEM, "evidence_shared" if item["sent"] else "evidence_held", None, reference=ref, evidence=raw,
                       text=f"{item['id']}: proof of a failed {kind} {'sent to' if item['sent'] else 'kept for a person to check before telling'} {bank}.")
        return item

    # ---------- what the customer adds ----------
    def mark_urgent(self, case_id, why, now):
        """Moves the case up the queue. It never changes whether the claim is paid."""
        c = self.cases[case_id]
        if c.open and not c.urgent:
            c.urgent = why
            self._prioritise(c, now)
            self._note(c, now, "Assistant", "urgent", f"The customer says it is urgent: {why.lower()}.")
            self._save(c)

    # ---------- customers who asked for a person ----------
    def ask_for_person(self, customer, channel, now, case_id="", verified=True):
        """Puts the customer on the staff call list, once, with their case attached."""
        old = next((b for b in self.callbacks if b["customer"] == customer and not b["done_by"]), None)
        if old:
            old["case"] = old["case"] or case_id
            old["verified"] = old["verified"] or verified
            return old
        b = {"id": len(self.callbacks) + 1, "customer": customer, "channel": channel, "at": now, "case": case_id, "verified": verified, "done_by": ""}
        self.callbacks.append(b)
        if case_id:
            self._note(self.cases[case_id], now, "Assistant", "person_asked", "The customer asked to speak to a person.")
            self._save(self.cases[case_id])
        else:
            self.store.log(now, "Assistant", "person_asked", None, text="A customer asked to speak to a person.", customer=customer)
        return b

    def called_back(self, bid, who, now, note=""):
        b = next((b for b in self.callbacks if b["id"] == bid and not b["done_by"]), None)
        if not b:
            raise NotAllowed("That call is already done.")
        b["done_by"] = who
        if b["case"]:
            c, next_up = self.cases[b["case"]], STAFF.get(self.desk(self.cases[b["case"]]), "")
            if note.strip():                    # what the customer said goes to whoever holds the case
                c.notes.append({"at": now.isoformat(), "by": who, "text": note.strip()})
            self._note(c, now, who, "called_back", "Staff called the customer." + (f" For the {next_up.lower()}:" if note.strip() and next_up else "") + (f" {note.strip()}" if note.strip() else ""))
            self._save(c)
        else:
            self.store.log(now, who, "called_back", None, text="Staff called the customer.", customer=b["customer"])

    def _note(self, c, now, actor, event, text, **data):
        c.timeline.append({"at": now.isoformat(), "actor": actor, "event": event, "text": text})
        self.store.log(now, actor, event, c.id, text=text, **data)

    def _save(self, c):
        self.store.save_case(c.id, asdict(c))
