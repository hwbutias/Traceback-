"""Plays synthetic payments through the engine on a simulated clock, with simulated partners and staff."""
from __future__ import annotations

import heapq
import random
from datetime import datetime, timedelta

from .codes import REASONS
from .models import REAL_FAILURE, Evidence
from .engine import Engine

STEP = timedelta(minutes=5)


class Simulator:
    def __init__(self, engine: Engine, start: datetime, seed=0, staff_until: datetime | None = None,
                 staff=3, minutes_per_case=6):
        self.e, self.now = engine, start
        self.rng = random.Random(seed)
        self.queue, self.n = [], 0
        self.truth: dict[str, object] = {}
        self.staff_until = staff_until
        self.capacity = staff * 5 / minutes_per_case      # cases per five-minute step
        self.credit = 0.0
        self.claimed: set[str] = set()
        self.silent: set[str] = set()         # debits whose partner does not answer until somebody rings

    def _push(self, at, kind, item):
        self.n += 1
        heapq.heappush(self.queue, (at, self.n, kind, item))

    def load(self, payments):
        for p in payments:
            self.truth[p.debit.id] = p
            self._push(p.debit.at, "debit", p.debit)
            for ev in p.evidence:
                self._push(ev.arrives, "evidence", ev)

    def run_until(self, end: datetime):
        with self.e.store.tx():
            while self.now < end:
                self.now = min(self.now + STEP, end)
                while self.queue and self.queue[0][0] <= self.now:
                    _, _, kind, item = heapq.heappop(self.queue)
                    self.e.add_debit(item) if kind == "debit" else self.e.add_evidence(item)
                self.e.tick(self.now)
                self._partners()
                if self.staff_until and self.now <= self.staff_until and self.now.weekday() < 6 and 8 <= self.now.hour < 18:
                    self._staff()

    def _partners(self):
        for c in self.e.cases.values():
            if c.claim == "sent" and c.id not in self.claimed and c.debit.id not in self.silent:
                self.claimed.add(c.id)
                p = self.truth.get(c.debit.id)
                ok = p is None or p.truth == REAL_FAILURE
                at = self.now + timedelta(hours=self.rng.uniform(3, 30))
                self._push(at, "evidence", Evidence(f"CL-{c.id}", "claim", "CLAIM ACCEPTED" if ok else "CLAIM REJECTED",
                                                    c.debit.ref, c.debit.terminal, c.refund_due, at, at))

    def _staff(self):
        """Simulated staff take the highest-priority exception first and check the source records."""
        self.credit = min(self.credit + self.capacity, 6)
        todo = sorted((c for c in self.e.cases.values() if c.status in ("awaiting_approval", "investigating") and
                       c.claim != "rejected"), key=lambda c: (-c.priority, c.opened))
        for c in todo:
            if self.credit < 1:
                return
            if self.now < c.debit.at + timedelta(minutes=self.e.rules.auto_wait_minutes):
                continue
            self.credit -= 1
            p = self.truth[c.debit.id]
            # The one who checks the records is never the one who approves.
            who, role = ("Simulated supervisor", "supervisor") if c.debit.amount > self.e.rules.supervisor_above \
                else ("Simulated officer 2", "officer")
            if c.status == "investigating":
                if p.truth == REAL_FAILURE:
                    self.e.record_check(c.id, "failed", "source records checked", "Simulated officer 1", "officer", self.now)
                elif any(REASONS[x.reason][0] == "delivered" for x in self.e.evidence[c.debit.id]):
                    self.e.record_check(c.id, "delivered", "source records checked", "Simulated officer 1", "officer", self.now)
                else:
                    self.credit += 1         # nothing to go on yet; wait for the other side
            elif c.status == "awaiting_approval":
                self.e.approve(c.id, who, role, self.now, "Evidence checked")
