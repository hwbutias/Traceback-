"""Every limit, window and deadline GCB may want to change lives here.

`refund_within` follows Bank of Ghana's published guideline where one exists (see BOG).
Everything else is the team's placeholder, NOT GCB policy. Sources: docs/ghana-rules.md.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from datetime import datetime, timedelta

MODES = ("shadow", "staff_approval", "auto")
UNITS = ("hours", "days", "working days")
GUIDELINE = "Bank of Ghana, Guideline on Operations of Electronic Payment Channels"
# Channels whose default refund limit comes from Bank of Ghana, with the paragraph.
BOG = {"atm_own": ((24, "hours"), "1.3(g)"), "atm_other": ((5, "working days"), "1.3(g)"),
       "pos": ((7, "days"), "2.7(3)"), "online": ((7, "days"), "web issuer duty (h)")}


def add_time(at: datetime, amount: int, unit: str) -> datetime:
    """Working days are Monday to Friday. Public holidays are NOT skipped, so our date is never too late."""
    if unit != "working days":
        return at + timedelta(**{unit: amount})
    while amount:
        at += timedelta(days=1)
        amount -= at.weekday() < 5
    return at


@dataclass
class BankRules:
    mode: str = "auto"                       # shadow: recommend only; staff_approval; auto
    auto_limit: int = 50_000                 # GHS 500 per transaction
    auto_daily_count: int = 2                # automatic reversals per customer per day
    auto_daily_total: int = 100_000
    supervisor_above: int = 200_000          # GHS 2,000 needs a supervisor
    auto_wait_minutes: int = 30              # leave time for the bank's own undo first
    elsewhere_minutes: int = 10              # card worked elsewhere this soon after
    # Warning points. They only decide whether a person looks before a refund. They never decline a claim.
    # By default ANY warning goes to a person. If GCB turns that off, only scores from `risk_review_from` do.
    any_warning_needs_person: bool = True
    risk_points: dict = field(default_factory=lambda: {"card_elsewhere": 40, "repeat_claims": 20, "new_device": 15})
    risk_review_from: int = 40
    repeat_days: int = 90
    repeat_count: int = 3
    double_debit_minutes: int = 10           # the same transfer again this soon after
    match_seconds: int = 120                 # fallback match when a reference is unusable
    window_minutes: dict = field(default_factory=lambda: {
        "atm_own": 5, "atm_other": 10, "transfer_bank": 10, "transfer_wallet": 10,
        "pos": 15, "ghqr": 10, "online": 15})
    deadline_hours: dict = field(default_factory=lambda: {
        "auto_reverse": 2, "approve_refund": 8, "claim": 72, "monitor_hold": 72,
        "investigate": 24})
    refund_within: dict = field(default_factory=lambda: {
        **{ch: list(limit) for ch, (limit, _) in BOG.items()},
        # No published limit found for these, so they are our own target.
        "transfer_bank": [7, "days"], "transfer_wallet": [7, "days"], "ghqr": [7, "days"]})
    claim_reply_working_days: int = 2        # Bank of Ghana 6.2(1): the other bank must answer
    claim_max_age_days: int = 90             # Bank of Ghana 6.3.1: no chargeback after this
    # Points out of 100 for who is helped first. The team's starting values; GCB can change them.
    priority_points: dict = field(default_factory=lambda: {"balance": 40, "waiting": 25, "repeat": 15, "urgent": 10, "voice_only": 10})
    waiting_target_hours: int = 48
    priority_repeat_days: int = 7
    high_from: int = 60
    medium_from: int = 30
    high_pickup_minutes: int = 60            # a named person must take a high-priority case this soon
    speech_confidence: float = 0.65          # below this the caller is asked again
    speech_tries: int = 2                    # then the caller is sent to the keypad
    # Who to ring when a claim is late. PLACEHOLDER numbers, not real ones.
    dispute_desks: dict = field(default_factory=lambda: {
        "Bank A": "099 555 0101", "Bank B": "099 555 0102", "Bank C": "099 555 0103", "Bank D": "099 555 0104",
        "Acquirer X": "099 555 0201", "Acquirer Y": "099 555 0202"})
    owners: dict = field(default_factory=lambda: {
        "atm_own": "ATM Operations", "atm_other": "Interbank Claims",
        "transfer_bank": "Transfers Reconciliation", "transfer_wallet": "Mobile Money Desk",
        "pos": "Merchant Services", "ghqr": "Merchant Services", "online": "Merchant Services"})

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if not 1 <= self.risk_review_from <= self.risk_points["card_elsewhere"]:
            raise ValueError("a card used elsewhere must always reach a person: check risk_review_from and risk_points")
        if not 0 < self.speech_confidence <= 1 or self.speech_tries < 1:
            raise ValueError("speech_confidence must be above 0 and at most 1, and speech_tries at least 1")
        for ch, (amount, unit) in self.refund_within.items():
            if unit not in UNITS or type(amount) is not int or amount < 1:
                raise ValueError(f"refund_within for {ch} must be a whole number and one of {UNITS}")

    def band(self, points: int) -> str:
        return "high" if points >= self.high_from else "medium" if points >= self.medium_from else "normal"

    def refund_by(self, channel: str, at: datetime) -> datetime:
        return add_time(at, *self.refund_within[channel])

    def refund_source(self, channel: str) -> str:
        """Names Bank of Ghana only while the setting still equals the published limit."""
        limit, para = BOG.get(channel, (None, ""))
        return f"Bank of Ghana {para}" if limit == tuple(self.refund_within[channel]) else "Team target"

    @classmethod
    def load(cls, path: str) -> "BankRules":
        with open(path) as f:
            raw = json.load(f)
        known = {f.name for f in fields(cls)}
        if set(raw) - known:
            raise ValueError(f"unknown settings: {sorted(set(raw) - known)}")
        base = cls()
        for k, v in raw.items():                 # a file may change one channel and keep the rest
            if isinstance(getattr(base, k), dict):
                if not isinstance(v, dict) or set(v) - set(getattr(base, k)):
                    raise ValueError(f"unknown entries in {k}")
                raw[k] = {**getattr(base, k), **v}
        return cls(**raw)
