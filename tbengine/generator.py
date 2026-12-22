"""Synthetic customers, payments and system messages with planted failures.

Nothing here comes from GCB. Rates, message formats and the links between switch codes
and outcomes are assumptions. Truth labels are returned separately and never reach the engine.
"""
from __future__ import annotations

import random
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from .models import DELIVERED, HOLD, REAL_FAILURE, Customer, Debit, Evidence

FIRST = "Akosua Yaw Ama Kofi Esi Kwame Abena Kojo Efua Kwesi Adwoa Kwabena Akua Yaa Kweku Afia Selorm Edem Dzifa Naa Nii Fatima Ibrahim Amina Alhassan Mawuli".split()
LAST = "Mensah Owusu Boateng Asante Addo Agyeman Tetteh Quaye Darko Ansah Amoah Sarpong Gyasi Lartey Abdulai Yakubu Agbeko Dogbe Appiah Badu".split()
TOWNS = "Accra Kumasi Tamale Takoradi Ho Sunyani Koforidua CapeCoast Wa Bolgatanga".split()
OTHER_BANKS = ["Bank A", "Bank B", "Bank C", "Bank D"]
WALLETS = ["Wallet operator 1", "Wallet operator 2", "Wallet operator 3"]
ACQUIRERS = ["Acquirer X", "Acquirer Y"]
MIX = {"atm_own": .24, "atm_other": .14, "transfer_bank": .18, "transfer_wallet": .18, "pos": .12, "ghqr": .08, "online": .06}

# scenario -> (share of traffic, true case type or None when nothing needs doing)
SCENARIOS = {
    "normal": (.800, None),
    "undone_in_time": (.035, None),
    "clear_failure": (.055, REAL_FAILURE),
    "late_undo": (.008, REAL_FAILURE),
    "missing_proof": (.012, REAL_FAILURE),
    "partial": (.006, REAL_FAILURE),
    "merchant_unpaid": (.006, REAL_FAILURE),
    "conflict": (.004, REAL_FAILURE),
    "silent_failure": (.004, REAL_FAILURE),
    "hold": (.028, HOLD),
    "shown_failed_but_settled": (.022, DELIVERED),
    "late_confirmation": (.020, DELIVERED),
}
# Formats the rules know. "novel" wording is what the evidence reader has to handle.
DELIVERED_RAW = {"atm": "DISP-OK {n} NOTES TAKEN", "transfer_bank": "GIP STATUS=ACSC CREDITED", "transfer_wallet": "WALLET_CREDITED",
                 "merchant": "SETTLED TO MERCHANT BATCH {n}"}
FAILED_RAW = {"atm": ["DISP-ERR E{n} NOTES JAMMED", "DISP-ERR E{n} CASSETTE FAULT", "NOTES NOT PRESENTED CODE {n}"],
              "transfer_bank": ["GIP STATUS=RJCT AC{n} ACCOUNT CLOSED", "GIP STATUS=RJCT AM{n}"],
              "transfer_wallet": ["WALLET_CREDIT_FAILED LIMIT", "WALLET_CREDIT_FAILED ERR{n}"],
              "merchant": ["SALE VOID {n}", "TERMINAL DECLINE {n}"]}
PENDING_RAW = {"atm": "DISPENSE UNDER REVIEW {n}", "transfer_bank": "GIP STATUS=PDNG", "transfer_wallet": "WALLET_PENDING {n}",
               "merchant": "AUTH HELD, NOT CAPTURED"}
NOVEL = {
    "CASH_NOT_DISPENSED": (["cassette pick failure, zero notes delivered to customer", "dispenser motor stalled; no cash out",
                            "bill transport jam before shutter, cash not given", "shutter did not open, notes kept in machine"],
                           ["pick fail cassette two, no notes out to cardholder", "transport jam, cash kept inside machine, shutter closed"]),
    "BENEFICIARY_REJECTED": (["credit refused by receiving bank, account not found", "beneficiary account dormant, funds not applied",
                              "receiving bank could not apply credit", "transfer returned, name mismatch at beneficiary bank"],
                             ["receiving bank refused, dormant account", "could not apply funds, beneficiary account not found"]),
    "WALLET_REJECTED": (["wallet number not registered, value not loaded", "wallet over balance limit, top up refused",
                         "subscriber barred, wallet not topped up", "wallet inactive, no value loaded"],
                        ["wallet barred, value not loaded", "top up refused, wallet number inactive"]),
    "MERCHANT_DECLINED": (["till printed declined, sale cancelled by terminal", "terminal lost power, sale not completed",
                           "sale aborted at till, goods not released", "checkout abandoned after error, order cancelled"],
                          ["terminal aborted, sale cancelled at till", "till error, order not completed"]),
    "DELIVERED": (["customer collected all notes", "funds applied to beneficiary account successfully", "wallet topped up, value loaded ok",
                   "merchant paid in full, sale complete", "notes taken by cardholder, count agrees"],
                  ["all notes collected by cardholder, count agrees", "value applied successfully to account", "merchant paid, sale complete ok"]),
    "PENDING": (["awaiting confirmation from counterparty, funds reserved", "in queue for processing, not final", "under review, amount reserved",
                 "waiting for batch close, not final"],
                ["funds reserved, waiting for counterparty", "still in queue, not final yet"]),
}
FAIL_REASON = {"atm": "CASH_NOT_DISPENSED", "transfer_bank": "BENEFICIARY_REJECTED", "transfer_wallet": "WALLET_REJECTED", "merchant": "MERCHANT_DECLINED"}


def kind_of(channel):
    return "atm" if channel.startswith("atm") else channel if channel.startswith("transfer") else "merchant"


@dataclass
class Payment:
    debit: Debit
    evidence: list
    scenario: str
    truth: str | None


def make_customers(rng: random.Random, n=600) -> list[Customer]:
    out = []
    for i in range(n):
        # The 099 prefix is a placeholder so no message can ever point at a real phone.
        out.append(Customer(f"C{i:04d}", f"{rng.choice(FIRST)} {rng.choice(LAST)}", f"0990{i:06d}", f"10{rng.randrange(10**8):08d}",
                            rng.choices(["en", "tw"], [55, 45])[0], rng.choices(["whatsapp", "sms", "voice"], [50, 30, 20])[0],
                            rng.choice([5000, 10000, 20000, 30000, 50000]), f"phone-{i:04d}"))
    return out


class Factory:
    """Builds one payment and everything the outside systems will say about it."""

    def __init__(self, seed: int, held_out_wording=False, prefix="D"):
        self.rng = random.Random(seed)
        self.n = 0
        self.prefix = prefix
        self.wording = 1 if held_out_wording else 0

    def place(self, channel):
        r = self.rng
        if channel == "atm_own":
            return f"GCB-ATM-{r.choice(TOWNS)}-{r.randint(1, 3)}", "GCB ATM Operations"
        if channel == "atm_other":
            b = r.choice(OTHER_BANKS)
            return f"{b} ATM {r.choice(TOWNS)}", b
        if channel == "transfer_bank":
            return r.choice(["GCB app", "USSD", "Internet banking"]), r.choice(OTHER_BANKS)
        if channel == "transfer_wallet":
            return r.choice(["GCB app", "USSD"]), r.choice(WALLETS)
        a = r.choice(ACQUIRERS)
        return f"{ {'pos': 'POS', 'ghqr': 'QR', 'online': 'WEB'}[channel]}-{r.choice(TOWNS)}-{r.randint(1, 12)}", a

    def make(self, cust: Customer, channel: str, at: datetime, scenario: str, amount=None, terminal=None,
             partner=None, balance=None, switch=None, tidy=False, payee="", device="") -> Payment:
        r, k = self.rng, kind_of(channel)
        self.n += 1
        t, p = self.place(channel)
        amount = amount or max(1000, int(r.lognormvariate(0, .8) * cust.typical) // 1000 * 1000)
        if k == "atm":
            amount = max(2000, min(amount, 200_000) // 1000 * 1000)
        did = f"{self.prefix}{self.n:06d}"
        d = Debit(did, f"GCB{at:%m%d}{r.randrange(10**8):08d}", cust.id, channel, amount, at, terminal or t, partner or p,
                  balance or int(amount * r.choice([1.05, 1.3, 2, 4, 8, 15])),
                  (payee or f"****{zlib.crc32(did.encode()) % 10000:04d}") if k.startswith("transfer") else "",
                  # About 3 in 100 transfers come from a phone the customer has not used before.
                  (device or (f"phone-new-{did}" if not tidy and zlib.crc32(b"dev" + did.encode()) % 100 < 3 else cust.device)) if k.startswith("transfer") else "")
        ev, say = [], lambda src, raw, mins, amt=amount: ev.append(self._ev(d, src, raw, mins, amt, tidy))
        n = r.randint(10, 99)
        ok, bad, wait = (DELIVERED_RAW[k].format(n=n), r.choice(FAILED_RAW[k]).format(n=n), PENDING_RAW[k].format(n=n))
        quick = lambda: r.uniform(.1, 3)
        sw = lambda codes, w: say("switch", switch or "RC=" + r.choices(codes, w)[0], r.uniform(.02, .5))
        if not tidy and r.random() < .04:            # wording no rule has seen
            pick = lambda reason: r.choice(NOVEL[reason][self.wording])
            bad = pick(FAIL_REASON[k])
            if r.random() < .4:
                ok, wait = pick("DELIVERED"), pick("PENDING")
        truth = SCENARIOS[scenario][1]
        if scenario == "normal":
            sw(["00"], [1]); say("proof", ok, quick())
        elif scenario == "undone_in_time":
            sw(["91", "96", "06"], [4, 4, 2]); say("proof", bad, quick()); say("core", "AUTO-UNDO POSTED", r.uniform(1, 4.5))
        elif scenario in ("clear_failure", "late_undo"):
            sw(["00", "91", "96", "06"], [35, 20, 30, 15]); say("proof", bad, r.uniform(.5, 9))
            if scenario == "late_undo":
                say("core", "AUTO-UNDO POSTED", r.uniform(16, 28))
        elif scenario == "missing_proof":
            sw(["91", "96", "06"], [25, 45, 30])
        elif scenario == "partial":
            if k == "atm":
                got = max(1000, amount // 2 // 1000 * 1000)
                sw(["00"], [1]); say("proof", f"DISP-PARTIAL SHORT {n}", quick(), got)
            else:
                scenario = "clear_failure"; sw(["96"], [1]); say("proof", bad, quick())
        elif scenario == "merchant_unpaid":
            if k == "merchant":
                sw(["00"], [1]); say("proof", "SETTLEMENT HELD, MERCHANT UNPAID", quick())
            else:
                scenario = "clear_failure"; sw(["96"], [1]); say("proof", bad, quick())
        elif scenario == "conflict":
            sw(["00", "91"], [1, 1]); say("proof", ok, quick()); say("proof", bad, quick())
        elif scenario == "silent_failure":           # every record says success; only the customer knows
            sw(["00"], [1]); say("proof", ok, quick())
        elif scenario == "hold":
            sw(["09", "91", "00"], [60, 20, 20]); say("proof", wait, quick())
            if r.random() < .7:
                say("core", "HOLD RELEASED", r.uniform(6 * 60, 60 * 60))
        elif scenario == "shown_failed_but_settled":
            sw(["91", "96"], [85, 15]); say("proof", ok, r.uniform(1, 14))
        elif scenario == "late_confirmation":
            sw(["91", "00"], [70, 30]); say("proof", ok, r.uniform(20, 240))
        return Payment(d, ev, scenario, truth)

    def _ev(self, d, src, raw, mins, amt, tidy):
        r, ref = self.rng, d.ref
        if src == "proof" and not tidy:
            x = r.random()
            if x < .03:
                ref = d.ref[:3].lower() + "-" + d.ref[3:]            # odd format, still the same reference
            elif x < .05:
                ref = ""                                              # lost reference
        self.n += 1
        return Evidence(f"{self.prefix}E{self.n:06d}", src, raw, ref, d.terminal, amt,
                        d.at + timedelta(seconds=r.randint(0, 40)) if src != "core" else d.at,
                        d.at + timedelta(minutes=mins))


def make_payments(customers, start: datetime, days: float, n: int, seed: int, held_out_wording=False,
                  trouble_day: int | None = None) -> list[Payment]:
    f = Factory(seed, held_out_wording)
    r, out = f.rng, []
    trouble_day = int(days) - 1 if trouble_day is None else trouble_day
    names, weights = list(SCENARIOS), [v[0] for v in SCENARIOS.values()]
    hours = [1, 1, 1, 1, 1, 2, 4, 7, 9, 10, 10, 10, 11, 10, 9, 9, 10, 11, 11, 9, 6, 4, 2, 1]
    sick_atm, sick_partner = "GCB-ATM-Kumasi-2", "Wallet operator 2"
    busy_shop = "POS-Accra-1", "Acquirer X"
    for _ in range(n):
        day = r.randrange(max(1, int(days)))
        at = start + timedelta(days=day, hours=r.choices(range(24), hours)[0], seconds=r.randrange(3600))
        ch = r.choices(list(MIX), list(MIX.values()))[0]
        term, partner = f.place(ch)
        if ch == "pos" and r.random() < .2:            # one large shop takes a fifth of card payments
            term, partner = busy_shop
        sc = r.choices(names, weights)[0]
        # Three planted trouble spots for the hotspot detector to find.
        if (term in (sick_atm, busy_shop[0]) and r.random() < .45) or (partner == sick_partner and day == trouble_day and r.random() < .30):
            sc = "clear_failure"
        out.append(f.make(r.choice(customers), ch, at, sc, terminal=term, partner=partner))
    return sorted(out, key=lambda p: p.debit.at)
