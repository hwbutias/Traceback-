"""Shared data types. Money is always an integer number of pesewas."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

REAL_FAILURE = "real_failure"
HOLD = "temporary_hold"
DELIVERED = "delivered_unconfirmed"
UNDETERMINED = "undetermined"
CASE_TYPES = (REAL_FAILURE, HOLD, DELIVERED)

# channel -> channel family used for targets and reporting
FAMILY = {
    "atm_own": "atm", "atm_other": "atm",
    "transfer_bank": "transfer", "transfer_wallet": "transfer",
    "pos": "merchant", "ghqr": "merchant", "online": "merchant",
}


def cedis(pesewas: int) -> str:
    s = f"{pesewas / 100:,.2f}"
    return s[:-3] if s.endswith(".00") else s


@dataclass
class Customer:
    id: str
    name: str
    phone: str
    account: str
    language: str = "en"          # en | tw
    contact: str = "whatsapp"     # whatsapp | sms | voice
    typical: int = 20000
    device: str = ""              # phone registered for the app, if known


@dataclass
class Debit:
    id: str
    ref: str
    customer: str
    channel: str
    amount: int
    at: datetime
    terminal: str        # ATM, merchant till or sending app
    partner: str         # who holds the proof of delivery
    balance_before: int
    payee: str = ""       # masked receiver of a transfer
    device: str = ""      # phone that sent it, if known

    @property
    def family(self) -> str:
        return FAMILY[self.channel]


@dataclass
class Evidence:
    """One message from another system. `raw` is what arrived; the engine fills the rest."""
    id: str
    source: str          # switch | proof | core | claim
    raw: str
    ref: str
    terminal: str
    amount: int          # amount the message says was delivered or attempted
    at: datetime
    arrives: datetime
    reason: str = "UNKNOWN"
    match: str = ""      # exact | probable
    read_by: str = ""    # rules | model | llm | staff
    read_confidence: float = 0.0
    confirmed_by: str = ""

    @property
    def hard(self) -> bool:
        """Hard evidence may support moving money. A model's reading never qualifies
        until a named person has confirmed it."""
        if self.confirmed_by:
            return True
        return self.from_system

    @property
    def from_system(self) -> bool:
        """Proof that no person had to supply or interpret."""
        return self.read_by == "rules" and self.match == "exact"


@dataclass
class Case:
    id: str
    debit: Debit
    opened: datetime
    origin: str = "detected"            # detected | customer_report
    type: str = UNDETERMINED
    first_type: str = ""
    cause: str = ""
    confidence: float = 0.0
    basis: str = ""                     # evidence | model | none
    status: str = "new"
    action: str = ""
    owner: str = ""
    deadline: datetime | None = None
    escalated: bool = False
    priority: int = 0
    priority_why: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    risk: int = 0                       # warning points, 0-100
    risk_why: list = field(default_factory=list)
    needs_review: bool = False          # a person must look before any refund
    assigned: str = ""                  # who has taken the case
    passed_to: str = ""                 # the role a person handed it to; the fixed rules in Engine.desk come first
    left: str = ""                      # the note from someone who had to leave it unfinished
    pickup_by: datetime | None = None   # a high-priority case must be taken by then
    pickup_missed: bool = False
    notes: list = field(default_factory=list)
    alarm: str = ""                     # something went wrong after a refund; stays until a supervisor reviews it
    checks: list = field(default_factory=list)
    refund_due: int = 0
    execute_at: datetime | None = None
    claim: str = ""                     # "" | sent | accepted | rejected
    resolution: str = ""
    resolved: datetime | None = None
    report: str = ""
    urgent: str = ""         # why the customer says it cannot wait
    timeline: list = field(default_factory=list)

    @property
    def open(self) -> bool:
        return self.status != "resolved"
