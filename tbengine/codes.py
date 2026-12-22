"""Deterministic mapping from known message formats to standard reason codes.

Anything not recognised stays UNKNOWN here. It is never guessed by a rule.
The formats are invented for the prototype; replace with GCB's real lists.
"""
import re

# reason -> (meaning, plain-language cause)
REASONS = {
    "APPROVED": ("ok", "Approved by the switch"),
    "TIMEOUT": ("unclear", "The switch got no reply in time"),
    "SYSTEM_ERROR": ("unclear", "System error at the switch"),
    "PENDING": ("pending", "Money is held while the other side finishes processing"),
    "DELIVERED": ("delivered", "The other side confirms it was completed"),
    "CASH_NOT_DISPENSED": ("failed", "The ATM did not give out the cash"),
    "PARTIAL_DISPENSE": ("failed", "The ATM gave out only part of the cash"),
    "BENEFICIARY_REJECTED": ("failed", "The receiving bank rejected the transfer"),
    "WALLET_REJECTED": ("failed", "The mobile money operator rejected the transfer"),
    "MERCHANT_DECLINED": ("failed", "The merchant's terminal did not complete the sale"),
    "MERCHANT_NOT_CREDITED": ("failed", "The acquirer took the money but never paid the merchant"),
    "REVERSED_BY_BANK": ("reversed", "The bank's own automatic undo returned the money"),
    "HOLD_RELEASED": ("reversed", "The hold was released back to the account"),
    "CLAIM_ACCEPTED": ("claim", "The other institution accepted the claim"),
    "CLAIM_REJECTED": ("claim", "The other institution rejected the claim"),
    "UNKNOWN": ("unknown", "The message format was not recognised"),
}
# The money has left GCB, so it must be claimed back before the customer is refunded.
WITH_OTHER_PARTY = {"MERCHANT_NOT_CREDITED"}

_PATTERNS = [
    ("switch", r"\bRC[=: ]?00\b|\bAPPROVED\b", "APPROVED"),
    ("switch", r"\bRC[=: ]?(68|91)\b|NO RESPONSE FROM ISSUER", "TIMEOUT"),
    ("switch", r"\bRC[=: ]?(96|06)\b", "SYSTEM_ERROR"),
    ("switch", r"\bRC[=: ]?09\b", "PENDING"),
    ("proof", r"DISP-OK|\bSTATUS=ACSC\b|WALLET_CREDITED|SETTLED TO MERCHANT", "DELIVERED"),
    ("proof", r"DISP-ERR|NOTES NOT PRESENTED", "CASH_NOT_DISPENSED"),
    ("proof", r"DISP-PARTIAL", "PARTIAL_DISPENSE"),
    ("proof", r"\bSTATUS=RJCT\b", "BENEFICIARY_REJECTED"),
    ("proof", r"WALLET_CREDIT_FAILED", "WALLET_REJECTED"),
    ("proof", r"SALE VOID|TERMINAL DECLINE", "MERCHANT_DECLINED"),
    ("proof", r"SETTLEMENT HELD, MERCHANT UNPAID", "MERCHANT_NOT_CREDITED"),
    ("proof", r"\bSTATUS=PDNG\b|AUTH HELD, NOT CAPTURED|WALLET_PENDING|DISPENSE UNDER REVIEW", "PENDING"),
    ("core", r"^AUTO-UNDO POSTED$", "REVERSED_BY_BANK"),
    ("core", r"^HOLD RELEASED$", "HOLD_RELEASED"),
    ("claim", r"^CLAIM ACCEPTED$", "CLAIM_ACCEPTED"),
    ("claim", r"^CLAIM REJECTED$", "CLAIM_REJECTED"),
]
PATTERNS = [(s, re.compile(p), r) for s, p, r in _PATTERNS]


def read_by_rules(source: str, raw: str) -> str:
    """Exactly one meaning must match; two different meanings count as unknown."""
    found = {r for s, p, r in PATTERNS if s == source and p.search(raw)}
    return found.pop() if len(found) == 1 else "UNKNOWN"


def clean_ref(ref: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", ref.upper())
