"""Every limit, window and deadline GCB may want to change lives here.

These defaults are the team's placeholders, NOT GCB or Bank of Ghana policy.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, fields

MODES = ("shadow", "staff_approval", "auto")


@dataclass
class BankRules:
    mode: str = "auto"                       # shadow: recommend only; staff_approval; auto
    auto_limit: int = 50_000                 # GHS 500 per transaction
    auto_daily_count: int = 2                # automatic reversals per customer per day
    auto_daily_total: int = 100_000
    supervisor_above: int = 200_000          # GHS 2,000 needs a supervisor
    auto_wait_minutes: int = 30              # leave time for the bank's own undo first
    elsewhere_minutes: int = 15              # card worked elsewhere this soon after
    repeat_days: int = 30
    repeat_count: int = 3
    match_seconds: int = 120                 # fallback match when a reference is unusable
    window_minutes: dict = field(default_factory=lambda: {
        "atm_own": 5, "atm_other": 10, "transfer_bank": 10, "transfer_wallet": 10,
        "pos": 15, "ghqr": 10, "online": 15})
    deadline_hours: dict = field(default_factory=lambda: {
        "auto_reverse": 2, "approve_refund": 8, "claim": 72, "monitor_hold": 72,
        "investigate": 24})
    owners: dict = field(default_factory=lambda: {
        "atm_own": "ATM Operations", "atm_other": "Interbank Claims",
        "transfer_bank": "Transfers Reconciliation", "transfer_wallet": "Mobile Money Desk",
        "pos": "Merchant Services", "ghqr": "Merchant Services", "online": "Merchant Services"})

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")

    @classmethod
    def load(cls, path: str) -> "BankRules":
        with open(path) as f:
            raw = json.load(f)
        known = {f.name for f in fields(cls)}
        if set(raw) - known:
            raise ValueError(f"unknown settings: {sorted(set(raw) - known)}")
        return cls(**raw)
