"""Customer assistant for WhatsApp, the app, USSD and phone, in English and draft Twi.

It can look up the verified customer's own cases, open a report and hand over to a person.
It has no route to the refund functions, so no wording can talk it into moving money.
"""
from __future__ import annotations

import re
import secrets
from datetime import timedelta

from .ai import mask
from .listen import urgency
from .messages import SHORT, T, WHAT
from .speak import clips
from .models import DELIVERED, HOLD, cedis

S = {
    "en": {
        "hello": "Hello, this is TraceBack for GCB. To protect you, enter the last 4 digits of your account number. Never share your PIN.",
        "zero": " Press 0 at any time to talk to a person.",
        "other": "For Twi, press 9.",
        "ring": "This is GCB calling. If this is your own phone, press 1. GCB will never ask for your PIN.",
        "call_keys": "Press 8 to hear this again. Press 0 to talk to a person.",
        "bad_id": "That does not match. Please try the last 4 digits of your account number again.",
        "locked": "I could not verify you, so I am passing you to a person. Nothing has changed on your account.",
        "is_this": "We see a GHS {amt} {what} at {when} that did not complete. Is this the one?",
        "this_one": "We see a GHS {amt} {what} at {when}. Is this the one?",
        "pick": "Which payment is the problem?",
        "not_found": "I cannot find that payment. Is it one of these?",
        "none": "I see no recent payments on your account. A person can help you.",
        "what_wrong": "GHS {amt} at {when}. What happened?",
        "opened": "Thank you. I have opened case {ref} and staff will check the records. Our records show this payment as completed, so a person must look at it. Ref {ref}.",
        "pin": "Please never share your PIN or password. I have not kept it. GCB will never ask for it.",
        "human_unknown": "I am passing you to a person. They will check who you are first. Never share your PIN.",
        "human": "I am passing you to a person with your case notes, so you will not have to repeat yourself.",
        "limits": "I can only check your payments and report problems. I cannot move money or change decisions.",
        "anything": "Anything else?", "bye": "Thank you. We will message you when anything changes.",
        "lang": "English selected.",
        "o_yes": "Yes", "o_no": "No, another one", "o_status": "Check a payment", "o_human": "Talk to a person", "o_lang": "Twi",
        "o_end": "Finish", "o_more": "More",
        "w_atm": "No cash came out", "w_transfer": "The money did not arrive", "w_merchant": "The shop says it failed",
        "home": "What do you need?", "no_case": "You have no open case.",
        "o_report": "Report a failed transaction", "o_check": "Check my case", "o_urgent": "It is urgent",
        "why_urgent": "What is the money for?", "u_school": "School fees", "u_hospital": "Hospital or medicine", "u_food": "Food or daily needs",
        "u_other": "Something else",
        "noted": "Thank you, I have noted it. This helps staff see who to help first. It does not change whether you are refunded.",
        "s_new": "We are still checking what happened.",
        "o_mine": "My payments", "o_times": "Refund times", "o_safe": "Stay safe", "o_home": "Main menu",
        "times": "Longest wait for a proven failure. GCB ATM: {a}. Other bank's ATM: {b}. Shop: {c}. Transfer: {d}.",
        "safe": "Never share your PIN or a code sent to you, even with someone who says they are from GCB. We never ask for it.",
        "hours": "hours", "days": "days", "working days": "working days",
        "p_back": "money returned", "p_coming": "refund coming", "p_checking": "being checked", "p_ok": "went through",
        "p_no": "not refunded", "p_wait": "not confirmed yet",
    },
    "tw": {
        "hello": "Akwaaba. Yɛyɛ TraceBack a ɛwɔ GCB. Sɛ yɛbɛbɔ wo ho ban nti, kyerɛw wo akontaa nɔma no mu nɔma 4 a etwa toɔ. Mfa wo PIN nkyerɛ obiara.",
        "zero": " Mia 0 bere biara a wopɛ sɛ wo ne obi kasa.",
        "other": "Sɛ wopɛ English a, mia 9.",
        "ring": "Yɛfrɛ wo firi GCB. Sɛ wo ara wo fon ni a, mia 1. GCB remmisa wo PIN da.",
        "call_keys": "Sɛ wopɛ sɛ wotie bio a, mia 8. Sɛ wopɛ sɛ wo ne obi kasa a, mia 0.",
        "bad_id": "Ɛne nea yɛwɔ no nhyia. Yɛsrɛ wo, san kyerɛw wo akontaa nɔma no mu nɔma 4 a etwa toɔ.",
        "locked": "Mantumi anhu sɛ ɛyɛ wo, enti mede wo rekɔma obi. Hwee nsesae wɔ wo akontaa no mu.",
        "is_this": "Yɛhu {what}, GHS {amt}, {when}, a anwie yie. Ɛyɛ eyi anaa?",
        "this_one": "Yɛhu {what}, GHS {amt}, {when}. Ɛyɛ eyi anaa?",
        "pick": "Ɛhe na ɔhaw no wɔ?",
        "not_found": "Menhu saa sika no. Ɛyɛ eyinom mu baako anaa?",
        "none": "Menhu sika biara a wode adi dwuma nnansa yi. Obi bɛtumi aboa wo.",
        "what_wrong": "GHS {amt}, {when}. Ɛdeɛn na ɛsiiɛ?",
        "opened": "Yɛda wo ase. Mabue asɛm {ref}. Yɛn nkrataa kyerɛ sɛ ɛkɔɔ yie, enti obi bɛhwɛ mu yie. Ref {ref}.",
        "pin": "Yɛsrɛ wo, mfa wo PIN nkyerɛ obiara da. Mankora. GCB remmisa da.",
        "human_unknown": "Mede wo rekɔma obi. Wɔbɛdi kan ahwɛ sɛ ɛyɛ wo. Mfa wo PIN nkyerɛ obiara.",
        "human": "Mede wo ne wo nsɛm rekɔma obi, enti ɛho nhia sɛ woka bio.",
        "limits": "Metumi ahwɛ sika a wode adi dwuma na mabɔ ɔhaw ho amanneɛ nko ara. Mentumi mfa sika nkɔ baabiara.",
        "anything": "Biribi foforɔ wɔ hɔ?", "bye": "Yɛda wo ase. Sɛ biribi sesa a, yɛbɛbɔ wo amanneɛ.",
        "lang": "Woapaw Twi.",
        "o_yes": "Aane", "o_no": "Dabi, foforɔ", "o_status": "Hwɛ sika bi ho asɛm", "o_human": "Kasa kyerɛ obi", "o_lang": "English",
        "o_end": "Wie", "o_more": "Toa so",
        "w_atm": "Sika amma", "w_transfer": "Sika no annuru hɔ", "w_merchant": "Dwadini no se anyɛ yie",
        "home": "Ɛdeɛn na wopɛ?", "no_case": "Wonni asɛm biara a abue.",
        "o_report": "Bɔ ɔhaw ho amanneɛ", "o_check": "Hwɛ m'asɛm", "o_urgent": "Ɛho hia ntɛm",
        "why_urgent": "Sika no wɔ hɔ ma deɛn?", "u_school": "Sukuu fees", "u_hospital": "Ayaresabea anaa aduro", "u_food": "Aduane anaa daa ahiadeɛ",
        "u_other": "Biribi foforɔ",
        "noted": "Yɛda wo ase, makyerɛw. Ɛboa adwumayɛfoɔ ma wɔhu nea ɛsɛ sɛ wɔdi kan boa no. Ɛnsesa sɛ wobɛnya wo sika anaa.",
        "s_new": "Yɛda so rehwɛ nea ɛsiiɛ.",
        "o_mine": "Me sika ho nsɛm", "o_times": "Bere a sika bɛba", "o_safe": "Bɔ wo ho ban", "o_home": "San kɔ ahyɛaseɛ",
        "times": "Bere tenten a ɛsɛ sɛ wotwɛn. GCB ATM: {a}. Bank foforɔ ATM: {b}. Dwadini: {c}. Sika a wode komaa obi: {d}.",
        "safe": "Mfa wo PIN anaa nɔma a yɛde brɛɛ wo nkyerɛ obiara, sɛ ɔka sɛ ofi GCB mpo a. Yɛremmisa da.",
        "hours": "nnɔnhwere", "days": "nna", "working days": "adwuma nna",
        "p_back": "sika no asan aba", "p_coming": "sika no reba", "p_checking": "yɛrehwɛ mu", "p_ok": "ɛkɔɔ yie",
        "p_no": "sika no amma", "p_wait": "yɛnhunuu mu yie",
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


KEYPAD = ("ussd", "voice")
# The whole USSD service. Report and check stay on 1 and 2.
HOME = [("o_report", ("recent",)), ("o_check", ("check",)), ("o_mine", ("mine",)), ("o_times", ("times",)), ("o_urgent", ("hurry",)),
        ("o_safe", ("safe",)), ("o_lang", ("lang",)), ("o_human", ("human",)), ("o_end", ("end",))]
SHORT_STATE = {"refunded": "p_back", "released": "p_back", "refund_coming": "p_coming", "proof": "p_ok", "rejected": "p_no"}
MAX_CHATS = 1000
HANDOFF = ("human", "human_unknown", "locked")       # replies that put the customer on the staff call list

# Amounts are recognised but not used: only 5 and 10 cedis were ever tested.
SPOKEN = {"yes": "Aane (yes)", "no": "Daabi (no)", "help": "Boa me (help me)", "balance": "Me sika no aka sɛn (how much money is left)"}


def stage_of(c):
    """Which approved message fits this case now."""
    stage = STAGE.get(c.status, "checking") if c.open else DONE.get(c.resolution, "checking")
    return "checking" if stage == "refund_coming" and (c.needs_review or c.type in (HOLD, DELIVERED)) else stage


class Assistant:
    def __init__(self, engine):
        self.e, self.sessions = engine, {}

    def start(self, customer_id, channel, now, debit="", answer=0):
        """The phone number identifies the customer; the digits then verify them."""
        cust = self.e.customers[customer_id]
        sid = secrets.token_hex(16)
        while len(self.sessions) >= MAX_CHATS:           # forget the oldest chats, so visitors cannot fill the memory
            del self.sessions[next(iter(self.sessions))]
        self.sessions[sid] = {"cust": cust, "channel": channel, "lang": cust.language, "state": "verify", "tries": 0, "choices": [],
                              "after": debit if debit in self.e.by_customer[cust.id] else ""}      # tapped in the app
        if answer:                       # we called them: they press 1 and listen. No digits, no menu.
            body = next((m for m in self.e.store.get_messages(customer=cust.id) if m["id"] == answer and m["channel"] == "voice"), None)
            if body:
                self.sessions[sid].update(state="ringing", lang=body["language"], channel="voice", message=body["body"])
                return self._out(sid, "ring")       # says nothing about a payment until they press 1
        return self._hello(sid)

    def _hello(self, sid):
        s = self.sessions[sid]
        words = S[s["lang"]]
        return self._out(sid, "hello", raw=words["hello"] + (words["zero"] if s["channel"] in KEYPAD else "")
                         + (f" {words["other"]}" if s["channel"] == "voice" else ""))

    def own_words(self, sid, text):
        """True when the message is a sentence to understand, not a menu choice, a code or a secret."""
        s, text = self.sessions.get(sid), text.strip()[:500]
        return bool(s and s["state"] == "open" and not self._secret(text) and len(text.split()) > 2
                    and self._choice(s, text) is None)

    @staticmethod
    def _secret(text):
        return re.search(r"\b(pin|password|pasewɔd)\b", text, re.I) or re.fullmatch(r"\d{4}", text)

    @staticmethod
    def _choice(s, text):
        if re.fullmatch(r"\d", text):
            return int(text) - 1
        low = text.lower()
        return next((i for i, (label, _) in enumerate(s["choices"]) if label.lower() in (low, low.translate(SHORT))
                     or label.translate(SHORT).lower() == low), None)

    def say(self, sid, text, now, meaning=None):
        s = self.sessions.get(sid)
        if not s or s["state"] == "over":
            return {"session": sid, "text": "", "options": [], "end": True}
        text = text.strip()[:500]
        if text == "0" and s["channel"] in KEYPAD:
            return self._zero(sid, s, now)
        if s["state"] == "ringing" and text == "1":
            s["state"] = "answered"
            return self._out(sid, None, raw=f"{s['message']} {S[s['lang']]['call_keys']}")
        if s["channel"] == "voice" and (text == "8" or s["state"] in ("ringing", "answered")):
            return s["last"]                            # hear it again
        if s["channel"] == "voice" and text == "9":
            s["lang"] = "en" if s["lang"] == "tw" else "tw"
            return self._hello(sid) if s["state"] == "verify" else self._out(sid, "lang", menu=True)
        if s["state"] == "verify":
            return self._verify(sid, s, text, now)
        if self._secret(text):
            return self._out(sid, "pin", menu=True)
        pick = self._choice(s, text)
        if pick is not None and 0 <= pick < len(s["choices"]):
            return self._do(sid, s, s["choices"][pick][1], now)
        if meaning and meaning["intent"] in ("problem", "status"):
            return self._find(sid, s, meaning, mask(text), now)
        if meaning and meaning["intent"] == "human":
            return self._do(sid, s, ("human",), now)
        found = next((k for k, p in WORDS.items() if re.search(p, text, re.I)), None)
        if meaning and found == "status":           # a whole sentence that was understood and is not about a payment
            found = None
        acts = {a[0]: a for _, a in s["choices"]}
        if found in ("yes", "no") and found in acts:
            return self._do(sid, s, acts[found], now)
        if found in ("human", "end", "status"):
            return self._do(sid, s, (found,), now)
        if found in ("twi", "english"):
            s["lang"] = "tw" if found == "twi" else "en"
            if s["channel"] == "ussd":
                return self._do(sid, s, ("home",), now)
            return self._out(sid, "lang", menu=True)
        return self._out(sid, "limits", menu=True)

    def _find(self, sid, s, m, words, now):
        """Links what the customer said to one of their own payments. They confirm it before anything happens."""
        ids = [i for i in self.e.by_customer[s["cust"].id] if timedelta(0) <= now - self.e.debits[i].at <= timedelta(days=14)]
        if not ids or not (m["amount"] or m["family"] or m["day"] is not None):
            return self._status(sid, s, now)
        def fits(d):
            return ((not m["amount"] or d.amount == round(m["amount"] * 100)) and (not m["family"] or d.family == m["family"])
                    and (m["day"] is None or (now.date() - d.at.date()).days == m["day"]))
        hits = [i for i in ids if fits(self.e.debits[i])][::-1]
        if not hits:
            return self._recent(sid, s, now, "not_found")
        if len(hits) > 1:
            trouble = [i for i in hits if i in self.e.case_of and self.e.cases[self.e.case_of[i]].open]
            if len(trouble) != 1:
                return self._list(sid, s, hits[:4])
            hits = trouble
        s["urgent"] = urgency(words)
        d, cid = self.e.debits[hits[0]], self.e.case_of.get(hits[0])
        then = ("case", cid) if cid else ("report", d.id, words) if m["intent"] == "problem" else ("debit", d.id)
        return self._out(sid, "this_one", self._facts(s, d), choices=[("o_yes", ("yes", *then)), ("o_no", ("no",))])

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
            if s["after"]:
                return self._do(sid, s, ("debit", s["after"]), now)
            if s["channel"] == "ussd":
                return self._do(sid, s, ("home",), now)
            return self._status(sid, s, now)
        s["tries"] += 1
        if s["tries"] >= 3:
            s["state"] = "over"
            self.e.store.log(now, "Assistant", "verification_failed", None, customer=s["cust"].id, channel=s["channel"])
            self.e.ask_for_person(s["cust"].id, s["channel"], now, verified=False)
            return self._out(sid, "locked", end=True)
        return self._out(sid, "bad_id")

    def _zero(self, sid, s, now):
        """0 always reaches a person, even before the account check. Staff are told if it was not passed."""
        if s["state"] == "open":
            return self._do(sid, s, ("human",), now)
        s["state"] = "over"
        self.e.ask_for_person(s["cust"].id, s["channel"], now, verified=False)
        return self._out(sid, "human_unknown", end=True)

    def _status(self, sid, s, now):
        mine = sorted((self.e.cases[self.e.case_of[i]] for i in self.e.by_customer[s["cust"].id] if i in self.e.case_of),
                      key=lambda c: (not c.open, -c.debit.at.timestamp()))
        mine = [c for c in mine if c.open or now - c.resolved <= timedelta(days=2)]
        if mine:
            return self._out(sid, "this_one" if mine[0].type == DELIVERED else "is_this", self._facts(s, mine[0].debit), choices=[("o_yes", ("yes", "case", mine[0].id)), ("o_no", ("no",))])
        return self._recent(sid, s, now)

    def _recent(self, sid, s, now, key="pick"):
        ids = [i for i in self.e.by_customer[s["cust"].id] if now - self.e.debits[i].at <= timedelta(days=3)][-4:][::-1]
        if not ids:
            return self._out(sid, "none", choices=[("o_human", ("human",)), ("o_end", ("end",))])
        return self._list(sid, s, ids, key)

    def _list(self, sid, s, ids, key="pick"):
        out = []
        for i in ids:
            f = self._facts(s, self.e.debits[i])
            out.append((f"GHS {f['amt']} · {f['when']}", ("debit", i)))
        return self._out(sid, key, choices=out + [("o_human", ("human",))])

    def _do(self, sid, s, act, now):
        kind = act[0]
        if kind == "more":
            return self._screen(sid, s, act[1], act[2], False)
        if kind == "yes":
            return self._do(sid, s, act[1:], now)
        if kind == "case":
            return self._case(sid, s, act[1], now)
        if kind == "check":
            live = any(i in self.e.case_of and (self.e.cases[self.e.case_of[i]].open or now - self.e.cases[self.e.case_of[i]].resolved <= timedelta(days=2))
                       for i in self.e.by_customer[s["cust"].id])
            return self._status(sid, s, now) if live else self._out(sid, "no_case", menu=True)
        if kind == "recent":
            return self._recent(sid, s, now)
        if kind == "home":
            return self._out(sid, "home", choices=HOME)
        if kind in ("safe", "times"):
            w, r = S[s["lang"]], self.e.rules.refund_within
            say = lambda ch: f"{r[ch][0]} {w[r[ch][1]]}"
            return self._out(sid, kind, {"a": say("atm_own"), "b": say("atm_other"), "c": say("pos"), "d": say("transfer_bank")}, menu=True)
        if kind == "lang":
            s["lang"] = "en" if s["lang"] == "tw" else "tw"
            return self._out(sid, "home", choices=HOME)
        if kind == "mine":
            return self._mine(sid, s)
        if kind == "hurry":
            live = [c for c in (self.e.cases[self.e.case_of[i]] for i in self.e.by_customer[s["cust"].id][::-1] if i in self.e.case_of) if c.open]
            return self._do(sid, s, ("urgent", live[0].id), now) if live else self._out(sid, "no_case", menu=True)
        if kind == "urgent":
            return self._out(sid, "why_urgent", choices=[(k, ("urgent_for", act[1], k)) for k in ("u_school", "u_hospital", "u_food", "u_other")])
        if kind == "urgent_for":
            if self.e.cases[act[1]].debit.customer == s["cust"].id:
                self.e.mark_urgent(act[1], S["en"][act[2]], now)
            return self._out(sid, "noted", menu=True)
        if kind == "no":
            return self._recent(sid, s, now)
        if kind == "debit":
            if act[1] in self.e.case_of:
                return self._case(sid, s, self.e.case_of[act[1]], now)
            d = self.e.debits[act[1]]
            return self._out(sid, "what_wrong", self._facts(s, d), choices=[("w_" + d.family, ("report", d.id)), ("o_human", ("human",))])
        if kind == "report":
            c = self.e.customer_report(act[1], act[2] if len(act) > 2 else S["en"]["w_" + self.e.debits[act[1]].family], now)
            s["case"] = c.id
            self._urgent(s, c, now)
            return self._out(sid, "opened", {"ref": c.id}, menu=True, case=c)
        if kind == "status":
            return self._status(sid, s, now)
        if kind == "human":
            s["state"] = "over"
            self.e.ask_for_person(s["cust"].id, s["channel"], now, s.get("case") or next(
                (self.e.case_of[i] for i in self.e.by_customer[s["cust"].id][::-1] if i in self.e.case_of and self.e.cases[self.e.case_of[i]].open), ""))
            return self._out(sid, "human", end=True)
        s["state"] = "over"
        return self._out(sid, "bye", end=True)

    def _mine(self, sid, s):
        """The last three payments and where each one stands."""
        w, lines = S[s["lang"]], []
        for i in self.e.by_customer[s["cust"].id][-3:][::-1]:
            d, case = self.e.debits[i], self.e.cases.get(self.e.case_of.get(i, ""))
            state = SHORT_STATE.get(stage_of(case), "p_checking") if case else "p_ok" if i in self.e.completed else "p_wait"
            lines.append(f"GHS {cedis(d.amount)}, {d.at:%d/%m %H:%M}: {w[state]}.")
        return self._out(sid, "none" if not lines else None, raw=" ".join(lines) or None, menu=True)

    def _urgent(self, s, c, now):
        why = s.pop("urgent", "")           # said in their own words, before they confirmed the payment
        if why:
            self.e.mark_urgent(c.id, why, now)

    def _case(self, sid, s, cid, now):
        c = self.e.cases[cid]
        if c.debit.customer != s["cust"].id:
            return self._out(sid, "limits", menu=True)
        s["case"], stage, d = cid, stage_of(c), c.debit
        self._urgent(s, c, now)
        text = T[s["lang"]][stage].format(amt=cedis(d.amount), due=cedis(c.refund_due or d.amount), ref=c.id,
                                          what=WHAT[s["lang"]][d.family], when=d.at.strftime("%d/%m %H:%M"))
        return self._out(sid, None, raw=text, menu=True, case=c)

    def _facts(self, s, d):
        return {"amt": cedis(d.amount), "what": WHAT[s["lang"]][d.family], "when": d.at.strftime("%d/%m %H:%M")}

    def _out(self, sid, key, facts=None, choices=None, menu=False, end=False, raw=None, case=None):
        s = self.sessions[sid]
        words = S[s["lang"]]
        text = raw or words[key].format(**(facts or {}))
        if menu:
            look = [("o_home", ("home",))] if s["channel"] == "ussd" else [("o_status", ("status",))]
            ask = [("o_urgent", ("urgent", case.id))] if case and case.open and not case.urgent and case.status != "auto_pending" else []
            choices = ask + look + [("o_human", ("human",)), ("o_end", ("end",))]
        s["choices"] = [(words.get(k, k), a) for k, a in choices or []]
        labels = [k for k, _ in s["choices"]]
        if s["channel"] == "ussd":           # basic phones: plain letters
            return {**self._screen(sid, s, text.translate(SHORT), s["choices"], end), "handoff": key in HANDOFF}
        s["last"] = {"session": sid, "text": text, "options": labels, "end": end, "language": s["lang"], "digits": 4 if s["state"] == "verify" else 1,
                     "can_speak": s["state"] == "open", "handoff": key in HANDOFF,
                     "clips": clips(text, labels) if s["lang"] == "tw" and s["channel"] == "voice" else []}
        return s["last"]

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
