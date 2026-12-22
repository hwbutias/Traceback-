"""Finds ATMs, partners, merchants and hours that fail far more often than their channel normally does."""
from collections import defaultdict

from scipy.stats import binom

from .models import HOLD, REAL_FAILURE


def find(engine, now, days=3, min_payments=12, alpha=0.05):
    since = now.timestamp() - days * 86400
    total, bad = defaultdict(int), defaultdict(int)
    base_t, base_b = defaultdict(int), defaultdict(int)
    groups = []
    for d in engine.debits.values():
        if not since <= d.at.timestamp() <= now.timestamp():
            continue
        c = engine.cases.get(engine.case_of.get(d.id, ""))
        fail = bool(c and c.type in (REAL_FAILURE, HOLD))
        keys = [("Partner", d.partner, d.family), ("Time of day", f"{d.at.hour:02d}:00–{d.at.hour:02d}:59", d.family)]
        if d.family == "atm":
            keys.append(("ATM", d.terminal, d.family))
        if d.family == "merchant":
            keys.append(("Merchant", d.terminal, d.family))
        base_t[d.family] += 1
        base_b[d.family] += fail
        for k in keys:
            total[k] += 1
            bad[k] += fail
    tests = sum(1 for k in total if total[k] >= min_payments) or 1
    for k, n in total.items():
        rest_n, rest_b = base_t[k[2]] - n, base_b[k[2]] - bad[k]
        if n < min_payments or rest_n < 30:
            continue
        rate = max(rest_b / rest_n, .005)
        p = float(binom.sf(bad[k] - 1, n, rate))
        if p < alpha / tests:            # stricter because many places are tested at once
            groups.append({"kind": k[0], "name": k[1], "family": k[2], "payments": n, "failures": bad[k],
                           "rate": bad[k] / n, "normal": rate, "p": p})
    return sorted(groups, key=lambda g: g["p"])
