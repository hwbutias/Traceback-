"""Customer assistant for WhatsApp, USSD and phone, in English and draft Twi.

It can look up the verified customer's own cases, open a report and hand over to a person.
It has no route to the refund functions, so no wording can talk it into moving money.
"""
from __future__ import annotations

import re
import secrets
from datetime import timedelta

from .messages import SHORT, T, WHAT
from .models import DELIVERED, HOLD, cedis

S = {
    "en": {
        "hello": "Hello, this is TraceBack for GCB. To protect you, enter the last 4 digits of your account number. Never share your PIN.",
        "bad_id": "That does not match. Please try the last 4 digits of your account number again.",
        "locked": "I could not verify you, so I am passing you to a person. Nothing has changed on your account.",
        "is_this": "We see a GHS {amt} {what} at {when} that did not complete. Is this the one?",
        "pick": "Which payment is the problem?",
        "none": "I see no recent payments on your account. A person can help you.",
        "what_wrong": "GHS {amt} at {when}. What happened?",
        "opened": "Thank you. I have opened case {ref} and staff will check the records. Our records show this payment as completed, so a person must look at it. Ref {ref}.",
        "pin": "Please never share your PIN or password. I have not kept it. GCB will never ask for it.",
        "human": "I am passing you to a person with your case notes, so you will not have to repeat yourself.",
        "limits": "I can only check your payments and report problems. I cannot move money or change decisions.",
        "anything": "Anything else?", "bye": "Thank you. We will message you when anything changes.",
        "lang": "English selected.",
        "o_yes": "Yes", "o_no": "No, another one", "o_status": "Check a payment", "o_human": "Talk to a person", "o_lang": "Twi",
        "o_end": "Finish", "o_more": "More",
        "w_atm": "No cash came out", "w_transfer": "The money did not arrive", "w_merchant": "The shop says it failed",
        "s_new": "We are still checking what happened.",
    },
    "tw": {
        "hello": "Akwaaba. Yɛyɛ TraceBack a ɛwɔ GCB. Sɛ yɛbɛbɔ wo ho ban nti, kyerɛw wo akontaa nɔma no mu nɔma 4 a etwa toɔ. Mfa wo PIN nkyerɛ obiara.",
        "bad_id": "Ɛne nea yɛwɔ no nhyia. Yɛsrɛ wo, san kyerɛw wo akontaa nɔma no mu nɔma 4 a etwa toɔ.",
        "locked": "Mantumi anhu sɛ ɛyɛ wo, enti mede wo rekɔma obi. Hwee nsesae wɔ wo akontaa no mu.",
        "is_this": "Yɛhu {what}, GHS {amt}, {when}, a anwie yie. Ɛyɛ eyi anaa?",
        "pick": "Ɛhe na ɔhaw no wɔ?",
        "none": "Menhu sika biara a wode adi dwuma nnansa yi. Obi bɛtumi aboa wo.",
        "what_wrong": "GHS {amt}, {when}. Ɛdeɛn na ɛsiiɛ?",
        "opened": "Yɛda wo ase. Mabue asɛm {ref}. Yɛn nkrataa kyerɛ sɛ ɛkɔɔ yie, enti obi bɛhwɛ mu yie. Ref {ref}.",
        "pin": "Yɛsrɛ wo, mfa wo PIN nkyerɛ obiara da. Mankora. GCB remmisa da.",
        "human": "Mede wo ne wo nsɛm rekɔma obi, enti ɛho nhia sɛ woka bio.",
        "limits": "Metumi ahwɛ sika a wode adi dwuma na mabɔ ɔhaw ho amanneɛ nko ara. Mentumi mfa sika nkɔ baabiara.",
        "anything": "Biribi foforɔ wɔ hɔ?", "bye": "Yɛda wo ase. Sɛ biribi sesa a, yɛbɛbɔ wo amanneɛ.",
        "lang": "Woapaw Twi.",
        "o_yes": "Aane", "o_no": "Dabi, foforɔ", "o_status": "Hwɛ sika bi ho asɛm", "o_human": "Kasa kyerɛ obi", "o_lang": "English",
        "o_end": "Wie", "o_more": "Toa so",
        "w_atm": "Sika amma", "w_transfer": "Sika no annuru hɔ", "w_merchant": "Dwadini no se anyɛ yie",
        "s_new": "Yɛda so rehwɛ nea ɛsiiɛ.",
    },
}
STAGE = {"auto_pending": "refund_coming", "awaiting_approval": "refund_coming", "claim_sent": "claim", "monitoring": "hold", "investigating": "checking"}
DONE = {"reversed_auto": "refunded", "reversed_staff": "refunded", "returned_by_bank": "refunded", "hold_released": "released",
        "proof_sent": "proof", "declined": "rejected"}
WORDS = {
    "human": r"\b(person|human|agent|someone|staff|obi|onipa)\b",
    "yes": r"^\W*(yes|yeah|yep|ok|aane|yiw)\b", "no": r"^\W*(no|nope|dabi|daabi)\b",
    "twi": r"\btwi\b", "english": r"\benglish\b",
    "end": r"\b(bye|finish|end|thanks|thank you|wie|medaase)\b",
    "status": r"\b(money|refund|status|debit\w*|failed|atm|transfer|payment|sika|where|check|hwɛ|hwe)\b",
}


# Amounts are recognised but not used: only 5 and 10 cedis were ever tested.
SPOKEN = {"yes": "Aane (yes)", "no": "Daabi (no)", "help": "Boa me (help me)", "balance": "Me sika no aka sɛn (how much money is left)"}


class Assistant:
    def __init__(self, engine):
        self.e, self.sessions = engine, {}

    def start(self, customer_id, channel, now):
        """The phone number identifies the customer; the digits then verify them."""
        cust = self.e.customers[customer_id]
        sid = secrets.token_hex(8)
        self.sessions[sid] = {"cust": cust, "channel": channel, "lang": cust.language, "state": "verify", "tries": 0, "choices": []}
        return self._out(sid, "hello")

    def say(self, sid, text, now):
        s = self.sessions.get(sid)
        if not s or s["state"] == "over":
            return {"session": sid, "text": "", "options": [], "end": True}
        text = text.strip()[:500]
        if s["state"] == "verify":
            return self._verify(sid, s, text, now)
        if re.search(r"\b(pin|password|pasewɔd)\b", text, re.I) or re.fullmatch(r"\d{4}", text):
            return self._out(sid, "pin", menu=True)
        pick = int(text) - 1 if re.fullmatch(r"\d", text) else None
        if pick is None:
            low = text.lower()
            pick = next((i for i, (label, _) in enumerate(s["choices"]) if label.lower() in (low, low.translate(SHORT))
                         or label.translate(SHORT).lower() == low), None)
        if pick is not None and 0 <= pick < len(s["choices"]):
            return self._do(sid, s, s["choices"][pick][1], now)
        found = next((k for k, p in WORDS.items() if re.search(p, text, re.I)), None)
        acts = {a[0]: a for _, a in s["choices"]}
        if found in ("yes", "no") and found in acts:
            return self._do(sid, s, acts[found], now)
        if found in ("human", "end", "status"):
            return self._do(sid, s, (found,), now)
        if found in ("twi", "english"):
            s["lang"] = "tw" if found == "twi" else "en"
            return self._out(sid, "lang", menu=True)
        return self._out(sid, "limits", menu=True)

    def spoken(self, sid, heard):
        """What a recognised command would mean here, for the customer to confirm. Changes nothing."""
        s = self.sessions.get(sid)
        if not s or s["state"] != "open" or s["channel"] == "ussd":
            return None
        if heard in ("yes", "no") and heard not in {a[0] for _, a in s["choices"]}:
            return {"heard": "", "say": ""}         # nobody asked a yes or no question
        return {"heard": SPOKEN.get(heard, ""), "say": {"yes": "aane", "no": "daabi", "help": "obi", "balance": "balance"}.get(heard, "")}

    def _verify(self, sid, s, text, now):
        if re.sub(r"\D", "", text) == s["cust"].account[-4:]:
            s["state"] = "open"
            return self._status(sid, s, now)
        s["tries"] += 1
        if s["tries"] >= 3:
            s["state"] = "over"
            self.e.store.log(now, "Assistant", "verification_failed", None, customer=s["cust"].id, channel=s["channel"])
            return self._out(sid, "locked", end=True)
        return self._out(sid, "bad_id")

    def _status(self, sid, s, now):
        mine = sorted((self.e.cases[self.e.case_of[i]] for i in self.e.by_customer[s["cust"].id] if i in self.e.case_of),
                      key=lambda c: (not c.open, -c.debit.at.timestamp()))
        mine = [c for c in mine if c.open or now - c.resolved <= timedelta(days=2)]
        if mine:
            return self._out(sid, "is_this", self._facts(s, mine[0].debit), choices=[("o_yes", ("yes", mine[0].id)), ("o_no", ("no",))])
        return self._recent(sid, s, now)

    def _recent(self, sid, s, now):
        ids = [i for i in self.e.by_customer[s["cust"].id] if now - self.e.debits[i].at <= timedelta(days=3)][-4:][::-1]
        if not ids:
            return self._out(sid, "none", choices=[("o_human", ("human",)), ("o_end", ("end",))])
        out = []
        for i in ids:
            f = self._facts(s, self.e.debits[i])
            out.append((f"GHS {f['amt']} · {f['when']}", ("debit", i)))
        return self._out(sid, "pick", choices=out + [("o_human", ("human",))])

    def _do(self, sid, s, act, now):
        kind = act[0]
        if kind == "more":
            return self._screen(sid, s, act[1], act[2], False)
        if kind == "yes":
            return self._case(sid, s, act[1])
        if kind == "no":
            return self._recent(sid, s, now)
        if kind == "debit":
            if act[1] in self.e.case_of:
                return self._case(sid, s, self.e.case_of[act[1]])
            d = self.e.debits[act[1]]
            return self._out(sid, "what_wrong", self._facts(s, d), choices=[("w_" + d.family, ("report", d.id)), ("o_human", ("human",))])
        if kind == "report":
            c = self.e.customer_report(act[1], S["en"]["w_" + self.e.debits[act[1]].family], now)
            return self._out(sid, "opened", {"ref": c.id}, menu=True)
        if kind == "status":
            return self._status(sid, s, now)
        if kind == "human":
            s["state"] = "over"
            self.e.store.log(now, "Assistant", "handed_to_person", None, customer=s["cust"].id, channel=s["channel"])
            return self._out(sid, "human", end=True)
        s["state"] = "over"
        return self._out(sid, "bye", end=True)

    def _case(self, sid, s, cid):
        c = self.e.cases[cid]
        if c.debit.customer != s["cust"].id:
            return self._out(sid, "limits", menu=True)
        stage = STAGE.get(c.status) if c.open else DONE.get(c.resolution)
        if stage == "refund_coming" and (c.flags or c.type in (HOLD, DELIVERED)):
            stage = "checking"
        d = c.debit
        text = T[s["lang"]][stage].format(amt=cedis(d.amount), due=cedis(c.refund_due or d.amount), ref=c.id,
                                          what=WHAT[s["lang"]][d.family], when=d.at.strftime("%d/%m %H:%M"))
        return self._out(sid, None, raw=text, menu=True)

    def _facts(self, s, d):
        return {"amt": cedis(d.amount), "what": WHAT[s["lang"]][d.family], "when": d.at.strftime("%d/%m %H:%M")}

    def _out(self, sid, key, facts=None, choices=None, menu=False, end=False, raw=None):
        s = self.sessions[sid]
        words = S[s["lang"]]
        text = raw or words[key].format(**(facts or {}))
        if menu:
            choices = [("o_status", ("status",)), ("o_human", ("human",)), ("o_end", ("end",))]
        s["choices"] = [(words.get(k, k), a) for k, a in choices or []]
        labels = [k for k, _ in s["choices"]]
        if s["channel"] == "ussd":           # basic phones: plain letters
            return self._screen(sid, s, text.translate(SHORT), s["choices"], end)
        return {"session": sid, "text": text, "options": labels, "end": end, "language": s["lang"],
                "can_speak": s["state"] == "open"}

    def _screen(self, sid, s, text, choices, end):
        """A USSD screen holds 182 characters, so longer replies continue on a second screen."""
        def size(t, ch):
            return len(t) + sum(len(k) + 4 for k, _ in ch)
        rest, shown = "", choices
        if size(text, choices) > 182:
            shown = [(S[s["lang"]]["o_more"], None)]
            parts, page = text.split(" "), []
            while parts and size(" ".join(page + parts[:1]), shown) <= 182:
                page.append(parts.pop(0))
            if not parts:                       # the text alone fits, so only the menu moves on
                parts = [page.pop()]
            text, rest = " ".join(page), " ".join(parts)
            shown = [(shown[0][0], ("more", rest, choices))]
        s["choices"] = shown
        return {"session": sid, "text": text, "options": [k.translate(SHORT) for k, _ in shown], "end": end and not rest,
                "language": s["lang"]}
