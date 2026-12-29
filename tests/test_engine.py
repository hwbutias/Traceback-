import os
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from tbengine.config import BankRules
from tbengine.engine import Engine, NotAllowed
from tbengine.models import DELIVERED, HOLD, REAL_FAILURE, UNDETERMINED, Customer, Debit, Evidence
from tbengine.store import Store

T0 = datetime(2026, 12, 22, 9, 0)
URLS = ["sqlite://"] + ([os.environ["TEST_PG_URL"]] if os.getenv("TEST_PG_URL") else [])


@pytest.fixture(params=URLS, ids=lambda u: u.split(":")[0])
def w(request):
    return World(request.param)


class World:
    def __init__(self, url="sqlite://", reader=None, **rules):
        self.e = Engine([Customer("C1", "Test One", "0990000001", "1000001234"), Customer("C2", "Test Two", "0990000002", "1000005678")],
                        BankRules(**rules), Store(url), reader=reader)
        self.n = 0

    def debit(self, amount=50000, channel="atm_own", at=T0, cust="C1", terminal="ATM-1", **k):
        self.n += 1
        d = Debit(f"D{self.n}", f"GCB{self.n:06d}", cust, channel, amount, at, terminal, "Partner", 100000)
        self.e.add_debit(d)
        return d

    def ev(self, d, source, raw, mins=1, amount=None, ref=None, eid=None):
        self.n += 1
        e = Evidence(eid or f"E{self.n}", source, raw, d.ref if ref is None else ref, d.terminal, amount or d.amount, d.at, d.at + timedelta(minutes=mins))
        self.e.add_evidence(e)
        return e

    def at(self, mins):
        self.now = T0 + timedelta(minutes=mins)
        self.e.tick(self.now)

    def case(self, d):
        return self.e.cases.get(self.e.case_of.get(d.id, ""))

    def fail(self, **k):
        d = self.debit(**k)
        self.ev(d, "switch", "RC=00")
        self.ev(d, "proof", "DISP-ERR E12 NOTES JAMMED")
        self.at(10)
        return d


def test_clean_payment_opens_no_case(w):
    d = w.debit(); w.ev(d, "switch", "RC=00"); w.ev(d, "proof", "DISP-OK 25 NOTES TAKEN"); w.at(60)
    assert not w.e.cases


def test_evidenced_low_value_failure_is_refunded_once_after_the_wait(w):
    d = w.fail()
    assert w.case(d).status == "auto_pending" and not w.e.store.all_reversals()
    w.at(29); assert not w.e.store.all_reversals()
    w.at(30); w.at(35); w.at(500)
    r = w.e.store.all_reversals()
    assert [x["amount"] for x in r] == [50000] and w.case(d).resolution == "reversed_auto"
    assert w.e.store.get_audit(money_only=True)[0]["data"]["evidence"]


def test_bank_undo_during_the_wait_cancels_our_refund(w):
    d = w.fail(); w.ev(d, "core", "AUTO-UNDO POSTED", 20); w.at(20); w.at(60)
    assert w.case(d).resolution == "returned_by_bank" and not w.e.store.all_reversals()


def test_staff_cannot_refund_before_the_bank_undo_window_ends(w):
    d = w.fail(amount=60000)
    with pytest.raises(NotAllowed, match="undo"):
        w.e.approve(w.case(d).id, "Ann", "officer", w.now)
    assert not w.e.store.all_reversals()
    w.at(31); w.e.approve(w.case(d).id, "Ann", "officer", w.now)
    assert len(w.e.store.all_reversals()) == 1


def test_bank_undo_after_our_refund_raises_an_alarm(w):
    d = w.fail(); w.at(30); w.ev(d, "core", "AUTO-UNDO POSTED", 40); w.at(40)
    assert "Bank undo arrived after our refund" in w.case(d).flags


def test_delivery_record_after_refund_raises_an_alarm(w):
    d = w.fail(); w.at(30); w.ev(d, "proof", "DISP-OK 1 NOTES TAKEN", 40); w.at(40)
    assert "Delivery confirmed after refund" in w.case(d).flags and len(w.e.store.all_reversals()) == 1


@pytest.mark.parametrize("change,failing", [
    (dict(amount=50100), "Within the automatic limit"),
])
def test_limit(w, change, failing):
    d = w.fail(**change)
    assert failing in [k["name"] for k in w.case(d).checks if not k["ok"]] and w.case(d).status == "awaiting_approval"


def test_daily_cap_stops_a_third_automatic_refund(w):
    _ = [w.fail(amount=10000 + i * 1000, terminal=f"ATM-{i}") for i in range(2)]
    w.at(31)
    assert len(w.e.store.all_reversals()) == 2
    d = w.debit(amount=9000, at=T0 + timedelta(minutes=40)); w.ev(d, "proof", "DISP-ERR E1"); w.at(50); w.at(90)
    assert w.case(d).status == "awaiting_approval" and len(w.e.store.all_reversals()) == 2


def test_supervisor_needed_above_threshold(w):
    d = w.fail(amount=250000); w.at(31); c = w.case(d)
    for role in ("agent", "officer"):
        with pytest.raises(NotAllowed, match="authority"):
            w.e.approve(c.id, "Ann", role, w.now)
    w.e.approve(c.id, "Sue", "supervisor", w.now)
    with pytest.raises(NotAllowed, match="closed"):
        w.e.approve(c.id, "Sue", "supervisor", w.now)


def test_partial_dispense_refunds_only_the_shortfall(w):
    d = w.debit(); w.ev(d, "switch", "RC=00"); w.ev(d, "proof", "DISP-PARTIAL SHORT 3", amount=20000); w.at(31)
    c = w.case(d); assert c.status == "awaiting_approval" and c.refund_due == 30000
    w.e.approve(c.id, "Ann", "officer", w.now)
    assert w.e.store.all_reversals()[0]["amount"] == 30000


def test_hold_and_delivered_never_refund(w):
    h = w.debit(channel="online", terminal="W"); w.ev(h, "proof", "AUTH HELD, NOT CAPTURED")
    p = w.debit(channel="pos", terminal="P"); w.ev(p, "switch", "RC=91"); w.ev(p, "proof", "SETTLED TO MERCHANT BATCH 4")
    w.at(40)
    assert (w.case(h).type, w.case(h).status) == (HOLD, "monitoring")
    assert (w.case(p).type, w.case(p).resolution) == (DELIVERED, "proof_sent")
    with pytest.raises(NotAllowed):
        w.e.approve(w.case(h).id, "Sue", "supervisor", w.now)
    assert not w.e.store.all_reversals()


def test_other_bank_money_is_claimed_before_refund(w):
    d = w.fail(channel="atm_other", amount=30000); w.at(60); c = w.case(d)
    assert c.status == "claim_sent" and c.claim == "sent" and not w.e.store.all_reversals()
    w.ev(d, "claim", "CLAIM ACCEPTED", 120); w.at(120); w.at(125)
    assert c.resolution == "reversed_auto"


def test_rejected_claim_is_never_refunded(w):
    d = w.fail(channel="atm_other", amount=30000); w.ev(d, "claim", "CLAIM REJECTED", 60); w.at(60)
    c = w.case(d); assert c.status == "investigating"
    with pytest.raises(NotAllowed):
        w.e.approve(c.id, "Sue", "supervisor", w.now)


def test_conflicting_records_go_to_a_person_and_their_finding_settles_it(w):
    d = w.debit(); w.ev(d, "proof", "DISP-OK 1 NOTES TAKEN"); w.ev(d, "proof", "DISP-ERR E1"); w.at(31); c = w.case(d)
    assert c.type == UNDETERMINED and c.status == "investigating"
    w.e.record_check(c.id, "failed", "cash count is over by 500", "Ann", "officer", w.now)
    w.at(35)
    assert c.status == "awaiting_approval" and not w.e.store.all_reversals()     # Ann overruled a record, so not automatic
    w.e.approve(c.id, "Bea", "officer", w.now); assert len(w.e.store.all_reversals()) == 1


def test_lost_reference_matches_but_is_not_hard_evidence(w):
    d = w.debit(); w.ev(d, "switch", "RC=00"); e = w.ev(d, "proof", "DISP-ERR E1", ref=""); w.at(60)
    c = w.case(d); assert e.match == "probable" and c.type == REAL_FAILURE and c.status == "investigating"
    w.e.confirm_reading(c.id, e.id, "Ann", "officer", w.now); w.at(65)
    assert c.status == "awaiting_approval" and not w.e.store.all_reversals()
    w.e.approve(c.id, "Bea", "officer", w.now); assert len(w.e.store.all_reversals()) == 1


def test_lookalike_payments_are_never_guessed(w):
    a, b = w.debit(), w.debit(at=T0 + timedelta(seconds=20)); w.ev(a, "proof", "DISP-ERR E1", ref="???"); w.at(60)
    assert w.e.unmatched and not w.e.evidence[a.id] and not w.e.evidence[b.id] and not w.e.store.all_reversals()


def test_duplicate_message_counts_once(w):
    d = w.debit(); w.ev(d, "proof", "DISP-ERR E1", eid="X"); w.ev(d, "proof", "DISP-ERR E1", eid="X")
    assert len(w.e.evidence[d.id]) == 1


class CertainReader:
    def read(self, source, raw):
        return ("CASH_NOT_DISPENSED", 1.0, "llm")


@pytest.mark.parametrize("url", URLS)
def test_ai_certainty_alone_never_moves_money(url):
    w = World(url, reader=CertainReader()); d = w.debit(amount=1000); w.ev(d, "proof", "strange words"); w.at(31)
    c = w.case(d); assert c.type == REAL_FAILURE and c.confidence == 1.0 and c.status == "investigating"
    with pytest.raises(NotAllowed, match="Hard evidence"):
        w.e.approve(c.id, "Sue", "supervisor", w.now)
    assert not w.e.store.all_reversals()


def test_ai_reading_of_success_does_not_silently_clear_a_payment():
    class Yes:
        def read(self, s, r): return ("DELIVERED", 1.0, "llm")
    w = World(reader=Yes()); d = w.debit(); w.ev(d, "switch", "RC=00"); w.ev(d, "proof", "strange"); w.at(10)
    assert w.case(d).status == "investigating"


def test_card_working_elsewhere_blocks_automatic_refund(w):
    d = w.fail(); o = w.debit(amount=20000, at=T0 + timedelta(minutes=8), terminal="ATM-2")
    w.ev(o, "switch", "RC=00"); w.ev(o, "proof", "DISP-OK 1 NOTES TAKEN"); w.at(25); w.at(31)
    assert w.case(d).status == "awaiting_approval" and w.case(d).flags


def _card_used_elsewhere_later(w):
    o = w.debit(amount=20000, at=T0 + timedelta(minutes=8), terminal="ATM-2")
    w.ev(o, "switch", "RC=00", mins=4); w.ev(o, "proof", "DISP-OK 1 NOTES TAKEN", mins=4)


def test_a_warning_that_comes_later_reaches_staff_who_are_deciding(w):
    d = w.fail(amount=80000); assert w.case(d).status == "awaiting_approval" and w.case(d).risk == 0
    _card_used_elsewhere_later(w); w.at(14); w.at(15); c = w.case(d)
    assert (c.risk, c.needs_review) == (40, True) and c.flags
    assert str(w.e.store.get_audit(limit=10**6)).count("new_warning") == 1       # logged once, not on every tick


def test_a_warning_nobody_has_seen_stops_the_approval_once(w):
    d = w.fail(amount=80000); w.at(31); c = w.case(d)
    o = w.debit(amount=20000, at=T0 + timedelta(minutes=8), terminal="ATM-2"); w.e.completed.add(o.id)     # arrives between two ticks
    with pytest.raises(NotAllowed, match="new warning"):
        w.e.approve(c.id, "ann", "officer", w.now)
    assert not w.e.store.all_reversals()
    w.e.approve(c.id, "ann", "officer", w.now, "Seen, still a real failure")
    assert len(w.e.store.all_reversals()) == 1


@pytest.mark.parametrize("mode", ["shadow", "staff_approval"])
def test_modes_without_automatic_refunds(mode):
    w = World(mode=mode); d = w.fail(); w.at(60); c = w.case(d)
    assert c.status == "awaiting_approval" and not w.e.store.all_reversals()
    if mode == "shadow":
        assert not w.e.store.get_messages()
        with pytest.raises(NotAllowed, match="Shadow"):
            w.e.approve(c.id, "Sue", "supervisor", w.now)


def test_switching_to_shadow_stops_a_scheduled_refund(w):
    d = w.fail(); w.e.rules.mode = "shadow"; w.at(60)
    assert not w.e.store.all_reversals() and w.case(d).status == "awaiting_approval"


def test_silent_failure_can_be_reported_and_needs_a_person(w):
    d = w.debit(amount=10000); w.ev(d, "switch", "RC=00"); w.ev(d, "proof", "DISP-OK 1 NOTES TAKEN"); w.at(40)
    c = w.e.customer_report(d.id, "No cash", w.now)
    assert c.status == "investigating" and w.e.customer_report(d.id, "again", w.now) is c
    w.e.record_check(c.id, "failed", "cash count over", "Ann", "officer", w.now)
    assert c.status == "awaiting_approval"
    with pytest.raises(NotAllowed, match="someone else must approve"):
        w.e.approve(c.id, "Ann", "officer", w.now)
    w.e.approve(c.id, "Bea", "officer", w.now); assert c.resolution == "reversed_staff"


def test_overdue_case_escalates(w):
    d = w.fail(amount=60000); w.at(8 * 60 + 20)
    assert w.case(d).escalated


def test_priority_favours_the_customer_left_with_least(w):
    poor = w.fail(amount=90000); rich = w.debit(amount=60000, cust="C2", terminal="Z"); rich.balance_before = 10**7
    w.ev(rich, "proof", "DISP-ERR E1"); w.at(12)
    assert w.case(poor).priority > w.case(rich).priority


def test_database_refuses_edits_and_second_refund(w):
    d = w.fail(); w.at(31)
    for sql in ("UPDATE audit_log SET actor='x'", "DELETE FROM audit_log", "DELETE FROM reversals", "UPDATE reversals SET amount=1"):
        with pytest.raises(Exception, match="append-only"):
            with w.e.store.engine.begin() as c:
                c.execute(text(sql))
    with pytest.raises(Exception):
        w.e.store.post_reversal(d.id, "TB-0001", 1, "x", T0, [])
    assert w.e.store.verify()["ok"]


def test_tampering_behind_the_lock_is_detected():
    w = World(); w.fail(); w.at(31)
    with w.e.store.engine.begin() as c:
        c.execute(text("DROP TRIGGER audit_log_update")); c.execute(text("UPDATE audit_log SET actor='x' WHERE seq=2"))
    assert w.e.store.verify()["broken_at"] == 2


def test_refund_and_audit_entry_fail_together(w, monkeypatch):
    d = w.fail(amount=60000); w.at(31); c = w.case(d); before = w.e.store.verify()["entries"]
    real = w.e.store.log
    def boom(at, actor, event, *a, **k):
        if event == "reversal_posted": raise RuntimeError("disk full")
        return real(at, actor, event, *a, **k)
    monkeypatch.setattr(w.e.store, "log", boom)
    with pytest.raises(RuntimeError):
        w.e.approve(c.id, "Ann", "officer", w.now)
    assert not w.e.store.all_reversals() and w.e.store.verify() == {"ok": True, "entries": before, "broken_at": None}


def test_unknown_settings_are_refused(tmp_path):
    p = tmp_path / "r.json"; p.write_text('{"auto_limti": 5}')
    with pytest.raises(ValueError):
        BankRules.load(str(p))


def test_refused_approval_keeps_the_reason_it_was_not_automatic(w):
    d = w.fail(amount=250000); w.at(31); c = w.case(d)
    with pytest.raises(NotAllowed, match="needs a supervisor"):
        w.e.approve(c.id, "Ann", "officer", w.now)
    assert "Within the automatic limit" in [k["name"] for k in c.checks if not k["ok"]]


def test_priority_rises_while_a_customer_waits(w):
    d = w.fail(amount=60000); before = w.case(d).priority; w.at(20 * 60)
    assert w.case(d).priority > before


def test_doubtful_claim_is_not_promised_a_refund(w):
    d = w.debit(); o = w.debit(amount=20000, at=T0 + timedelta(minutes=2), terminal="ATM-2")
    w.ev(o, "switch", "RC=00"); w.ev(o, "proof", "DISP-OK 1 NOTES TAKEN"); w.at(8); w.ev(d, "proof", "DISP-ERR E1", 9); w.at(9)
    assert w.case(d).flags and [m["stage"] for m in w.e.store.get_messages()][-1] == "checking"


def test_refund_limits_follow_bank_of_ghana():
    from tbengine.config import add_time
    r, fri = BankRules(), datetime(2026, 12, 18, 15)
    assert r.refund_by("atm_own", fri) == datetime(2026, 12, 19, 15)
    assert r.refund_by("atm_other", fri) == datetime(2026, 12, 25, 15)          # five working days, over a weekend
    assert add_time(datetime(2026, 12, 19, 9), 1, "working days") == datetime(2026, 12, 21, 9)   # from a Saturday
    assert r.refund_source("atm_own") == "Bank of Ghana 1.3(g)" and r.refund_source("ghqr") == "Team target"
    assert set(r.refund_within) == set(r.window_minutes)


def test_no_step_is_due_after_the_refund_limit(w):
    d = w.fail(amount=90000); assert w.case(d).status == "awaiting_approval"
    late = w.debit(cust="C2"); w.ev(late, "switch", "RC=00"); w.at(20 * 60)
    c = w.case(late); assert c.action == "investigate" and c.deadline == w.e.rules.refund_by("atm_own", late.at)
    w.at(24 * 60 + 1); assert c.escalated


def test_claim_holds_the_required_details(w):
    d = w.fail(channel="atm_other", amount=30000); c = w.case(d); p = w.e.claim_packet(c)
    assert all(p[k] for k in ("issuer", "customer", "account", "time", "amount_pesewas", "reference", "to", "terminal"))
    assert p["account"] == "****1234" and p["file_before"] == (d.at + timedelta(days=90)).isoformat()
    assert c.deadline <= w.e.rules.refund_by("atm_other", d.at)


def test_a_rules_file_changes_one_channel_and_loses_the_official_label(tmp_path):
    p = tmp_path / "r.json"; p.write_text('{"auto_wait_minutes": 120, "refund_within": {"pos": [3, "days"]}}')
    r = BankRules.load(str(p))
    assert r.refund_within["pos"] == [3, "days"] and r.refund_within["atm_own"] == [24, "hours"] and r.auto_wait_minutes == 120
    assert r.refund_source("pos") == "Team target"
    for bad in ('{"refund_within": {"boat": [1, "days"]}}', '{"refund_within": {"pos": [0, "days"]}}', '{"refund_within": {"pos": [1, "weeks"]}}'):
        p.write_text(bad)
        with pytest.raises(ValueError): BankRules.load(str(p))


# ---------- rules from the full proposal ----------
@pytest.mark.parametrize("contact,amount,balance,hours,urgent,again,score,band", [
    ("voice", 30000, 35000, 20, "School fees", False, 64, "high"),        # Yaw
    ("whatsapp", 50000, 51200, 6, "", True, 57, "medium"),                # Abena
    ("whatsapp", 30000, 630000, 2, "", False, 3, "normal")])              # Kofi
def test_priority_matches_the_worked_examples(contact, amount, balance, hours, urgent, again, score, band):
    e = Engine([Customer("C1", "Test", "0990000001", "1000001234", contact=contact)], BankRules())
    if again:
        e.add_debit(Debit("D0", "GCB0", "C1", "atm_other", 20000, T0 - timedelta(days=2), "X", "Bank A", 90000)); e.tick(T0 - timedelta(days=2) + timedelta(minutes=30))
    e.add_debit(Debit("D1", "GCB1", "C1", "atm_other", amount, T0, "Y", "Bank A", balance)); e.tick(T0 + timedelta(minutes=30))
    c = e.cases[e.case_of["D1"]]
    if urgent:
        e.mark_urgent(c.id, urgent, T0)
    e.tick(T0 + timedelta(hours=hours))
    assert (c.priority, e.rules.band(c.priority)) == (score, band)


def pair(w, payee="****1", gap=3, first="GIP STATUS=ACSC CREDITED", amount=20000):
    out = []
    for i, raw in enumerate((first, None)):
        w.n += 1
        d = Debit(f"P{w.n}", f"GCBP{w.n}", "C1", "transfer_bank", amount, T0 + timedelta(minutes=i * gap), "GCB app", "Bank A", 90000, payee if i else "****1")
        w.e.add_debit(d); w.ev(d, "switch", "RC=00")
        if raw:
            w.ev(d, "proof", raw)
        out.append(d)
    w.at(60)
    return out


def test_double_debit_goes_to_a_person_and_can_then_be_refunded_once(w):
    a, b = pair(w); c = w.case(b)
    assert not w.case(a) and c.status == "investigating" and "double debit" in c.cause
    w.at(24 * 60); assert not w.e.store.all_reversals()
    w.e.record_check(c.id, "failed", "Bank A shows one credit only", "O", "officer", w.now)
    assert c.status == "awaiting_approval"                       # flagged, so still not automatic
    w.e.approve(c.id, "P", "officer", w.now); assert len(w.e.store.all_reversals()) == 1


def test_two_real_transfers_are_not_called_double(w):
    for k in (dict(payee="****2"), dict(gap=25, amount=21000), dict(first="GIP STATUS=RJCT AC04", amount=22000)):
        _, b = pair(w, **k); assert not any("double debit" in f for f in w.case(b).flags)


def test_late_claim_tells_an_officer_who_to_ring(w):
    d = w.fail(channel="atm_other"); c = w.case(d); assert not w.e.needs_person(c)
    with pytest.raises(NotAllowed):
        w.e.log_partner_call(c.id, "  ", "O", "officer", w.now)
    w.at(4 * 24 * 60); assert c.escalated and w.e.needs_person(c)
    with pytest.raises(NotAllowed):
        w.e.log_partner_call(c.id, "spoke to desk", "A", "agent", w.now)
    w.e.log_partner_call(c.id, "spoke to desk", "O", "officer", w.now)
    assert not c.escalated and c.deadline > w.now and not w.e.store.all_reversals()


def test_other_banks_get_proof_only_when_it_is_certain(w):
    a = w.e.help_other_bank("ATM withdrawal", "Bank D", "R1", "ATM", 100, "DISP-ERR E1", T0)
    b = w.e.help_other_bank("ATM withdrawal", "Bank D", "R2", "ATM", 100, "strange words", T0)
    assert a["sent"] and not b["sent"] and not w.e.store.all_reversals()


# ---------- rules from the MVP priority brief ----------
def check_of(c, name):
    return next(k["ok"] for k in c.checks if k["name"].startswith(name))


def test_risk_points_send_a_case_to_a_person_from_40(w):
    d = w.fail(amount=10000); c = w.case(d); assert c.risk == 0 and not c.needs_review
    o = w.debit(amount=20000, at=T0 + timedelta(minutes=8), terminal="ATM-2")
    w.ev(o, "switch", "RC=00"); w.ev(o, "proof", "DISP-OK 1 NOTES TAKEN"); w.at(25); w.at(31)
    assert c.risk == 40 and c.needs_review and not check_of(c, "Risk score") and not w.e.store.all_reversals()
    w.e.approve(c.id, "Ann", "officer", w.now)                    # a warning never blocks a valid claim for good
    assert c.resolution == "reversed_staff"


@pytest.mark.parametrize("strict,automatic", [(True, False), (False, True)])
def test_any_warning_needs_a_person_unless_the_bank_chooses_the_40_point_rule(strict, automatic):
    w = World(any_warning_needs_person=strict); w.e.customers["C1"].device = "old"
    d = w.debit(channel="transfer_bank", amount=20000); d.device = "new"
    w.ev(d, "proof", "GIP STATUS=RJCT AC04"); w.at(12); w.at(31); c = w.case(d)
    assert c.risk == 15 and len(w.e.store.all_reversals()) == automatic and c.needs_review != automatic


def test_warnings_add_up(w):
    w.e.customers["C1"].device = "old"
    for i in range(2):
        w.fail(amount=60000 + i * 1000, terminal=f"ATM-{i}")
    d = w.debit(channel="transfer_bank", amount=20000); d.device = "new"; w.ev(d, "proof", "GIP STATUS=RJCT AC04"); w.at(12)
    assert w.case(d).risk == 35 and w.case(d).status == "awaiting_approval"


def test_a_rules_file_cannot_let_a_card_used_elsewhere_through():
    for bad in (dict(risk_review_from=41), dict(risk_review_from=0), dict(speech_confidence=0), dict(speech_tries=0)):
        with pytest.raises(ValueError): BankRules(**bad)


def test_one_person_can_never_create_the_proof_and_release_the_money(w):
    d = w.debit(amount=10000); w.ev(d, "switch", "RC=00"); w.at(31); c = w.case(d)
    w.e.record_check(c.id, "failed", "cash count over", "Ann", "officer", w.now); w.at(24 * 60)
    assert not w.e.store.all_reversals() and c.status == "awaiting_approval"
    with pytest.raises(NotAllowed, match="someone else"):
        w.e.approve(c.id, "Ann", "officer", w.now)
    w.e.record_check(c.id, "failed", "journal agrees", "Bea", "officer", w.now)      # two people checked, so either may approve
    w.e.approve(c.id, "Ann", "officer", w.now); assert len(w.e.store.all_reversals()) == 1


def test_an_accepted_claim_backs_up_a_staff_check(w):
    d = w.debit(channel="atm_other", amount=10000); w.ev(d, "switch", "RC=00"); w.at(31); c = w.case(d)
    w.e.record_check(c.id, "failed", "other bank's journal", "Ann", "officer", w.now); assert c.status == "claim_sent"
    w.ev(d, "claim", "CLAIM ACCEPTED", 60); w.at(60); w.at(65); assert c.resolution == "reversed_auto"


def high(w):
    w.e.customers["C1"].contact = "voice"
    d = w.debit(amount=95000); w.ev(d, "proof", "DISP-ERR E1"); w.at(10); c = w.case(d)
    w.e.mark_urgent(c.id, "School fees", w.now); w.at(8 * 60); assert w.e.rules.band(c.priority) == "high"
    return c


def test_high_priority_must_be_taken_within_the_hour(w):
    c = high(w); assert c.pickup_by == w.now + timedelta(hours=1) and not c.pickup_missed
    w.at(9 * 60 + 5); assert c.pickup_missed
    assert [t["event"] for t in c.timeline].count("high_priority") == 1
    w.at(9 * 60 + 10); assert sum("Nobody took" in t["text"] for t in c.timeline) == 1


def test_taking_a_case_stops_the_pickup_clock_and_sets_the_owner(w):
    c = high(w)
    with pytest.raises(NotAllowed): w.e.take(c.id, "Cal", "agent", w.now)
    w.e.take(c.id, "Ann", "officer", w.now); w.at(12 * 60)
    assert c.assigned == "Ann" and not c.pickup_missed and c.pickup_by is None
    with pytest.raises(NotAllowed, match="Ann has this case"): w.e.take(c.id, "Bea", "officer", w.now)
    w.e.take(c.id, "Sue", "supervisor", w.now); assert c.assigned == "Sue"


def test_notes_are_logged_and_never_count_as_evidence(w):
    d = w.debit(amount=10000); w.ev(d, "switch", "RC=00"); w.at(31); c = w.case(d); n = len(w.e.evidence[d.id])
    w.e.add_note(c.id, "Customer says no cash came out", "Cal", "agent", w.now); w.at(60)
    assert c.notes[0]["by"] == "Cal" and len(w.e.evidence[d.id]) == n and not w.e.store.all_reversals()
    with pytest.raises(NotAllowed): w.e.add_note(c.id, "  ", "Cal", "agent", w.now)
    assert w.e.store.get_audit(c.id)[0]["event"] == "note_added"


def test_an_overruled_delivery_record_stays_visible_in_the_checks(w):
    d = w.debit(amount=10000); w.ev(d, "proof", "DISP-OK 1 NOTES TAKEN"); w.ev(d, "switch", "RC=00"); w.at(40)
    c = w.e.customer_report(d.id, "No cash", w.now); w.e.record_check(c.id, "failed", "cash over", "Ann", "officer", w.now)
    k = next(k for k in w.e.money_checks(c, w.now, False, "officer", "Bea") if k["name"].startswith("No standing record"))
    assert k["ok"] and "Overruled" in k["detail"] and "DISP-OK" in k["detail"]


# ---------- found in the December audit ----------
def test_a_second_confirmation_cannot_free_the_first_person_to_approve(w):
    d = w.debit(channel="transfer_wallet", amount=20000); e = w.ev(d, "proof", "wallet barred, value not loaded"); e.reason, e.read_by = "WALLET_REJECTED", "model"
    w.at(40); c = w.case(d)
    w.e.confirm_reading(c.id, e.id, "Ann", "officer", w.now)
    with pytest.raises(NotAllowed, match="already confirmed"):
        w.e.confirm_reading(c.id, e.id, "Ben", "supervisor", w.now)
    with pytest.raises(NotAllowed, match="Checked by one person"):
        w.e.approve(c.id, "Ann", "officer", w.now)
    assert w.e.approve(c.id, "Ben", "supervisor", w.now).resolution == "reversed_staff"


def test_only_a_supervisor_declines_above_the_officer_limit(w):
    d = w.fail(amount=250000); w.at(40); c = w.case(d)
    with pytest.raises(NotAllowed, match="only a supervisor can decline"):
        w.e.reject(c.id, "Ann", "officer", w.now, "no")
    assert w.e.reject(c.id, "Ben", "supervisor", w.now, "Customer withdrew the claim").resolution == "declined"


@pytest.mark.parametrize("source,raw", [("core", "AUTO-UNDO POSTED"), ("proof", "DISP-OK 25 NOTES TAKEN")])
def test_an_alarm_after_a_refund_waits_for_a_supervisor(w, source, raw):
    d = w.fail(); w.at(30); c = w.case(d); assert c.resolution == "reversed_auto" and not w.e.needs_person(c)
    w.ev(d, source, raw, 60); w.at(60)
    assert c.alarm and w.e.needs_person(c) and len(w.e.store.all_reversals()) == 1
    for role, note in (("officer", "checked"), ("supervisor", " ")):
        with pytest.raises(NotAllowed):
            w.e.review_alarm(c.id, note, "X", role, w.now)
    w.e.review_alarm(c.id, "Core banking shows one credit only", "Ben", "supervisor", w.now)
    assert not w.e.needs_person(c) and c.flags and w.e.store.get_audit()[0]["event"] == "alarm_reviewed"


def test_an_overdue_hold_reaches_a_person(w):
    d = w.debit(channel="online"); w.ev(d, "switch", "RC=09"); w.at(20); c = w.case(d)
    assert c.status == "monitoring" and not w.e.needs_person(c)
    w.at(60 * 24 * 4); assert c.escalated and w.e.needs_person(c)


def test_late_work_goes_up_and_stays_up_once_the_supervisor_takes_it():
    from types import SimpleNamespace as N
    from tbengine.engine import Engine
    e = Engine([]); case = lambda **k: N(**{**dict(alarm="", open=True, status="investigating", passed_to="", pickup_missed=False, escalated=False), **k})
    assert e.desk(case()) == "officer" and e.desk(case(pickup_missed=True)) == e.desk(case(escalated=True)) == "supervisor"
    assert e.desk(case(status="claim_sent", escalated=True)) == "officer"            # a late partner is the officer's call to make
    assert e.desk(case(passed_to="officer", escalated=True)) == "officer" and e.desk(case(passed_to="supervisor")) == "supervisor"
    assert e.desk(case(open=False)) == "" and e.desk(case(open=False, alarm="x")) == "supervisor"


@pytest.mark.parametrize("how", ["proof_sent", "declined"])
def test_money_the_bank_returns_on_a_closed_case_reaches_a_supervisor(w, how):
    if how == "declined":
        d = w.fail(amount=80000); w.at(31); w.e.reject(w.case(d).id, "ann", "officer", w.now, "No failure found")
    else:
        d = w.debit(); w.ev(d, "switch", "RC=91"); w.ev(d, "proof", "DISP-OK 5 NOTES TAKEN"); w.at(10)
    c = w.case(d); assert c.resolution == how and not c.alarm
    w.ev(d, "core", "AUTO-UNDO POSTED", mins=60); w.at(60)
    assert c.alarm and w.e.desk(c) == "supervisor" and not w.e.store.all_reversals()
    w.e.review_alarm(c.id, "Told core banking", "sam", "supervisor", w.now)
    w.ev(d, "core", "AUTO-UNDO POSTED", mins=61); w.at(70)
    assert not c.alarm                                    # the same thing is not raised twice


def test_nobody_can_make_the_lab_pay_wrongly():
    """Runs every way a visitor can set up a payment and compares it with the written rules, worked out here separately."""
    from tbengine import lab
    rules, n = BankRules(), 0
    for x in lab.every_combination():
        r = lab.run(rules, **x); n += 1
        automatic = x["proof"] == "system" and x["amount"] <= 500 and x["warning"] == "no"
        by_staff = (x["proof"] == "system" and (x["who"] == "supervisor" or (x["who"] == "officer" and x["amount"] <= 2000))
                    or x["proof"] == "officer" and x["who"] == "supervisor")
        assert r["refunds"] == int(x["bank"] != "before" and (automatic or by_staff)), x
        assert r["paid"] in (0, x["amount"] * 100), x
        assert r["alarm"] == bool(r["refunds"] and x["bank"] == "after"), x         # paid twice is never hidden
        assert not (r["refunds"] and not all(k["ok"] for k in r["checks"])), x
    assert n == 1080
