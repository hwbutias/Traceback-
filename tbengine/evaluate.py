"""Measures the engine on held-back synthetic data and writes docs/results.json."""
from __future__ import annotations

import heapq
import json
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from . import hotspots
from .ai import CaseClassifier, LocalReader
from .codes import REASONS, read_by_rules
from .engine import Engine
from .generator import FAIL_REASON, NOVEL, SCENARIOS, kind_of, make_customers, make_payments
from .models import CASE_TYPES, REAL_FAILURE
from .simulator import Simulator

START = datetime(2026, 11, 2)


def manual_baseline(payments, seed, staff=3, minutes=25):
    """Today's process, as an ASSUMPTION: nobody knows until the customer complains 2 to 48 hours later,
    then the same number of staff work first come, first served, at 25 minutes a case."""
    r, jobs = random.Random(seed), []
    for p in payments:
        if p.truth and p.scenario != "late_undo":
            jobs.append((p.debit.at + timedelta(hours=r.uniform(2, 48)), p))
    jobs.sort(key=lambda j: j[0])
    free, hours = [START] * staff, []

    def work(t, mins):
        while mins > 0:
            if t.weekday() == 6 or t.hour >= 18:
                t = (t + timedelta(days=1)).replace(hour=8, minute=0, second=0)
            elif t.hour < 8:
                t = t.replace(hour=8, minute=0, second=0)
            else:
                left = (t.replace(hour=18, minute=0, second=0) - t).total_seconds() / 60
                use = min(left, mins)
                t, mins = t + timedelta(minutes=use), mins - use
                if mins > 0:
                    t += timedelta(seconds=1)
        return t
    for came, p in jobs:
        done = work(max(came, heapq.heappop(free)), minutes)
        heapq.heappush(free, done)
        if p.debit.channel == "atm_other" or p.scenario == "merchant_unpaid":
            done += timedelta(hours=r.uniform(3, 30))         # same partner reply time as TraceBack gets
        if p.truth == REAL_FAILURE:
            hours.append((done - p.debit.at).total_seconds() / 3600)
    return statistics.median(hours)


def run(seed=2027, n=3000, days=5):
    cust = make_customers(random.Random(seed))
    pays = make_payments(cust, START, days, n, seed, held_out_wording=True)
    clf, reader = CaseClassifier().fit(), LocalReader()
    e = Engine(cust, reader=reader, classifier=clf)
    end = START + timedelta(days=days + 5)
    sim = Simulator(e, START, seed, staff_until=end)
    sim.load(pays)
    sim.run_until(START + timedelta(days=days))
    spots = hotspots.find(e, sim.now, days=days) + hotspots.find(e, sim.now, days=1)
    sim.run_until(end)

    # Diagnosis is scored on a second run with NO staff, because simulated staff know the truth.
    alone = Engine(cust, reader=reader, classifier=clf)
    solo = Simulator(alone, START, seed)
    solo.load(pays)
    solo.run_until(end)

    planted = [p for p in pays if p.truth]
    clean = [p for p in pays if not p.truth]
    case = lambda p: e.cases.get(e.case_of.get(p.debit.id, ""))
    det, typ, first, cause = defaultdict(list), defaultdict(list), [], []
    for p in planted:
        c = case(p)
        det[p.debit.family].append(bool(c))
        if c:
            own = alone.cases[alone.case_of[p.debit.id]]
            first.append(own.first_type == p.truth)
            typ[p.debit.family].append(own.type == p.truth)
            if p.truth == REAL_FAILURE:
                why = {"partial": "PARTIAL_DISPENSE", "merchant_unpaid": "MERCHANT_NOT_CREDITED"}.get(p.scenario, FAIL_REASON[kind_of(p.debit.channel)])
                cause.append((own.cause == REASONS[why][1], p.scenario not in ("missing_proof", "conflict")))
    told = [min((datetime.fromisoformat(m["at"]) for m in e.store.get_messages(case_id=case(p).id)), default=None)
            for p in planted if case(p)]
    told_h = [(t - p.debit.at).total_seconds() / 3600 for t, p in zip(told, [p for p in planted if case(p)]) if t]
    fixed = [(case(p).resolved - p.debit.at).total_seconds() / 3600 for p in planted
             if case(p) and p.truth == REAL_FAILURE and p.scenario != "late_undo" and case(p).resolved]
    base = manual_baseline(pays, seed)
    revs = e.store.all_reversals()
    truth = {p.debit.id: p for p in pays}
    # Every ATM refund owed counts, including failures we missed and claims the other bank refused.
    paid = {x["debit_id"]: datetime.fromisoformat(str(x["at"])) for x in revs}
    on_time, detected_late = defaultdict(list), 0
    for p in planted:
        if p.debit.family == "atm" and p.truth == REAL_FAILURE and p.scenario != "late_undo":
            d = p.debit
            ok = d.id in paid and paid[d.id] <= e.rules.refund_by(d.channel, d.at)
            on_time[d.channel].append(ok)
            detected_late += bool(case(p)) and not ok
    auto = [r for r in revs if r["by"] == "TraceBack rules"]
    logs = {a["data"]["debit"]: a["data"] for a in e.store.get_audit(limit=10**6, money_only=True)}
    backed = [r for r in revs if r["debit_id"] in logs and logs[r["debit_id"]]["evidence"]
              and all(k["ok"] for k in logs[r["debit_id"]]["checks"])]

    # Classifier alone, where proof was missing when the window closed: accuracy against stated confidence.
    held, bins = [], defaultdict(list)
    for p in make_payments(cust, START, 30, 12000, seed + 1):
        if p.scenario in ("missing_proof", "late_confirmation"):
            for x in p.evidence:
                x.reason = read_by_rules(x.source, x.raw)
            k, conf = clf.predict(p.debit, p.evidence)
            held.append(k == p.truth)
            bins[int(conf * 5) / 5].append((conf, k == p.truth))
    words = [(w, r) for r, (_, h) in NOVEL.items() for w in h]
    read = [(reader.read("proof", w) or ("",))[0] == r for w, r in words]

    pct = lambda xs: round(100 * sum(xs) / len(xs), 1) if xs else None
    return {
        "seed": seed, "payments": n, "planted_problems": len(planted), "cases": len(e.cases),
        "detection_pct": {k: pct(v) for k, v in sorted(det.items())}, "detection_n": {k: len(v) for k, v in sorted(det.items())},
        "case_type_pct": {k: pct(v) for k, v in sorted(typ.items())}, "case_type_all_pct": pct([x for v in typ.values() for x in v]),
        "first_diagnosis_pct": pct(first), "cause_pct": pct([k for k, _ in cause]), "cause_n": len(cause),
        "cause_with_proof_pct": pct([k for k, proof in cause if proof]),
        "missed_by_scenario": {s: sum(1 for p in planted if p.scenario == s and not case(p)) for s in SCENARIOS
                               if any(p.scenario == s and not case(p) for p in planted)},
        "false_alarm_pct": pct([bool(case(p)) for p in clean]),
        "told_within_1h_pct": pct([h <= 1 for h in told_h]), "median_minutes_to_tell": round(60 * statistics.median(told_h), 1),
        "median_hours_to_refund": round(statistics.median(fixed), 1), "assumed_manual_hours": round(base, 1),
        "faster_pct": round(100 * (1 - statistics.median(fixed) / base), 1),
        "atm_on_time_pct": {k: pct(v) for k, v in sorted(on_time.items())}, "atm_on_time_n": {k: len(v) for k, v in sorted(on_time.items())},
        "atm_detected_but_late": detected_late,
        "refunds": len(revs), "automatic_refunds": len(auto),
        "wrong_automatic_refunds": sum(1 for r in auto if truth[r["debit_id"]].truth != REAL_FAILURE),
        "double_refunds": sum(1 for c in e.cases.values() if "Bank undo arrived after our refund" in c.flags),
        "refunds_backed_and_logged_pct": pct([True] * len(backed) + [False] * (len(revs) - len(backed))),
        "refunds_on_ai_confidence_alone": sum(
            1 for r in revs if not any(x.hard for x in e.evidence[r["debit_id"]] if x.id in r["evidence"])),
        "audit": e.store.verify(),
        "hotspots": [{k: s[k] for k in ("kind", "name", "payments", "failures")} for s in spots],
        "classifier_no_proof_pct": pct(held), "classifier_n": len(held),
        "classifier_calibration": [{"said": round(100 * statistics.mean(c for c, _ in v)), "right": pct([k for _, k in v]), "n": len(v)}
                                   for _, v in sorted(bins.items())],
        "reader_unseen_wording": f"{sum(read)}/{len(read)}",
        "case_types": list(CASE_TYPES),
    }


if __name__ == "__main__":
    out = run()
    text = json.dumps(out, indent=2)
    print(text)
    if "--save" in sys.argv:
        Path(__file__).parent.parent.joinpath("docs/results.json").write_text(text + "\n")
