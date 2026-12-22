"""Web API and staff dashboard. Run: uvicorn tbengine.app:app

Anyone may look around and play the demo, because all data is synthetic. Deciding a case or
changing the mode needs a staff sign-in, and the role always comes from the server-side session.
"""
from __future__ import annotations

import json
import os
import random
import statistics
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi.concurrency import run_in_threadpool
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import hotspots
from .ai import CaseClassifier, GeminiReader, LocalReader
from .assistant import Assistant
from .voice import MAX_BYTES, BadAudio, TwiCommands
from .auth import COOKIE, SESSION_SECONDS, STAFF, Staff, TooMany
from .brief import shorten, write as write_brief
from .config import BankRules
from .engine import Engine, NotAllowed
from .listen import understand
from .generator import Factory, make_customers, make_payments
from .models import Customer
from .simulator import Simulator
from .store import Store

HERE = Path(__file__).parent
CAST = [Customer("C0000", "Ama Mensah", "0990000000", "1000004417", "en", "whatsapp", 20000),
        Customer("C0001", "Yaw Boateng", "0990000001", "1000008820", "tw", "voice", 15000),
        Customer("C0002", "Akosua Darko", "0990000002", "1000003356", "en", "whatsapp", 20000),
        Customer("C0003", "Kofi Tetteh", "0990000003", "1000007702", "en", "sms", 60000),
        Customer("C0004", "Esi Quaye", "0990000004", "1000005519", "en", "whatsapp", 80000),
        Customer("C0005", "Kwame Asante", "0990000005", "1000006641", "tw", "sms", 20000),
        Customer("C0006", "Selorm Agbeko", "0990000006", "1000002293", "en", "whatsapp", 30000),
        Customer("C0007", "Efua Lartey", "0990000007", "1000009934", "tw", "whatsapp", 10000)]
# key -> (customer, channel, engine scenario, GHS, title, what to look for, extra)
STORIES = {
    "ama": ("C0000", "atm_own", "clear_failure", 500, "Ama's cash jams in the ATM", "Hard evidence, low value: refunded automatically after a safety wait", dict(terminal="GCB-ATM-Accra-1", balance=61000, switch="RC=00")),
    "yaw": ("C0001", "atm_other", "clear_failure", 300, "Yaw's withdrawal fails at another bank", "Basic phone: a Twi voice call, and a claim to the other bank", dict(balance=31000, switch="RC=00")),
    "akosua": ("C0002", "pos", "shown_failed_but_settled", 350, "Akosua's card payment shows failed, but it settled", "Proof goes to the customer so nobody pays twice", dict(terminal="POS-Kumasi-4", balance=90000, switch="RC=91")),
    "kofi": ("C0003", "online", "hold", 1200, "Kofi's online payment is only on hold", "Money is not lost: watch it, do not refund", dict(balance=400000, switch="RC=09")),
    "esi": ("C0004", "transfer_bank", "clear_failure", 2500, "Esi's GHS 2,500 transfer is rejected", "Above the limit: an officer is refused, a supervisor may approve", dict(balance=310000, switch="RC=96")),
    "kwame": ("C0005", "transfer_wallet", "clear_failure", 200, "Kwame's wallet message is in unknown wording", "AI reads it, but a person must confirm before any money moves", dict(balance=21000, switch="RC=91")),
    "selorm": ("C0006", "atm_own", "clear_failure", 400, "Selorm's card works elsewhere six minutes later", "The scheduled refund is stopped at the last check", dict(terminal="GCB-ATM-Ho-1", balance=200000, switch="RC=00")),
    "efua": ("C0007", "atm_own", "silent_failure", 150, "Efua gets no cash, but every record says success", "Matching cannot see it. Open Efua's phone and report it", dict(terminal="GCB-ATM-Tamale-2", balance=17000)),
}


class World:
    def __init__(self):
        self.lock = threading.RLock()
        path = os.getenv("BANK_RULES")
        self.rules_path = path
        self.classifier = CaseClassifier().fit()
        self.reader = GeminiReader(LocalReader())
        self.store = None
        self.reset()

    def reset(self):
        with self.lock:
            if self.store:
                self.store.engine.dispose()
            rules = BankRules.load(self.rules_path) if self.rules_path else BankRules()
            cust = make_customers(random.Random(5), 400)
            cust[:len(CAST)] = [Customer(**vars(c)) for c in CAST]
            self.store = Store(os.getenv("DATABASE_URL", "sqlite://"))
            self.engine = Engine(cust, rules, self.store, self.reader.fallback, self.classifier)
            now = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
            start = now.replace(hour=0) - timedelta(days=4)
            self.sim = Simulator(self.engine, start, 5, staff_until=now - timedelta(hours=2))
            # Leave the named customers out of the background traffic so their stories stay clear.
            self.sim.load(make_payments(cust[len(CAST):], start, 7, 2400, 5, trouble_day=4))
            self.sim.run_until(now)
            self.engine.reader = self.reader      # past traffic uses the local reader; new events may use Gemini
            self.factory = Factory(77, prefix="L")
            self.assistant = Assistant(self.engine)
            self.played = {}

    def play(self, key):
        cid, channel, scenario, ghs, *_, extra = STORIES[key]
        with self.lock:
            now, cust = self.sim.now, self.engine.customers[cid]
            p = self.factory.make(cust, channel, now + timedelta(seconds=30), scenario, amount=ghs * 100, tidy=True, **extra)
            batch = [p]
            if key == "kwame":
                next(e for e in p.evidence if e.source == "proof").raw = "wallet barred, value not loaded"
            if key == "selorm":
                batch.append(self.factory.make(cust, "atm_own", now + timedelta(minutes=6), "normal", amount=30000, tidy=True,
                                               terminal="GCB-ATM-Ho-2", balance=160000))
            self.sim.load(batch)
            self.sim.run_until(now + timedelta(minutes=35 if key == "selorm" else self.engine.rules.window_minutes[channel] + 5))
            case = self.engine.case_of.get(p.debit.id)
            self.played[key] = p.debit.id
            return {"case": case, "customer": cid}


world = World()
staff = Staff()
twi = TwiCommands()
app = FastAPI(title="TraceBack")


def viewer(request: Request) -> str:
    """The signed-in role, or an empty string for a visitor."""
    return staff.who(request.cookies.get(COOKIE)) or ""


def signed_in(role: str = Depends(viewer)) -> str:
    if not role:
        raise HTTPException(401, "Please sign in as staff first.")
    return role


class SignIn(BaseModel):
    user: str = Field(max_length=40)
    password: str = Field(max_length=200)


class Decision(BaseModel):
    reason: str = Field("", max_length=300)
    evidence_id: str = ""
    outcome: Literal["", "failed", "delivered"] = ""


class Minutes(BaseModel):
    minutes: int = Field(ge=5, le=2880)


class Mode(BaseModel):
    mode: Literal["shadow", "staff_approval", "auto"]


class Chat(BaseModel):
    session: str = ""
    customer: str = ""
    channel: Literal["whatsapp", "app", "ussd", "voice"] = "whatsapp"
    text: str = Field("", max_length=500)


def brief(c):
    d = c.debit
    return {"id": c.id, "customer": world.engine.customers[d.customer].name, "channel": d.channel, "family": d.family, "amount": d.amount,
            "at": d.at, "type": c.type, "cause": c.cause, "confidence": c.confidence, "basis": c.basis, "status": c.status,
            "action": c.action, "owner": c.owner, "deadline": c.deadline, "priority": c.priority, "escalated": c.escalated,
            "flags": c.flags, "resolution": c.resolution, "resolved": c.resolved, "origin": c.origin, "opened": c.opened}


def calls():
    return [{**b, "name": world.engine.customers[b["customer"]].name} for b in world.engine.callbacks if not b["done_by"]]


@app.get("/api/me")
def me(role: str = Depends(viewer)):
    return {"role": role, "name": STAFF.get(role, "")}


@app.post("/api/signin")
def signin(s: SignIn, request: Request, response: Response):
    # On Render, Cloudflare sets this header itself, so a visitor cannot forge it there.
    source = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")
    with world.lock:
        try:
            token = staff.sign_in(s.user, s.password, source)
        except TooMany:
            raise HTTPException(429, "Too many wrong tries. Please wait five minutes.")
        name = STAFF.get(s.user, "Unknown account")
        world.store.log(world.sim.now, name, "signed_in" if token else "sign_in_failed", None)
    if not token:
        raise HTTPException(401, "That account and password do not match.")
    https = "https" in (request.url.scheme, request.headers.get("x-forwarded-proto", "").split(",")[0])
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict", secure=https)
    return {"role": s.user, "name": name}


@app.post("/api/signout")
def signout(request: Request, response: Response, role: str = Depends(viewer)):
    staff.sign_out(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    if role:
        with world.lock:
            world.store.log(world.sim.now, STAFF[role], "signed_out", None)
    return {"ok": True}


@app.get("/api/overview")
def overview():
    with world.lock:
        e, now = world.engine, world.sim.now
        cs = list(e.cases.values())
        opened = [c for c in cs if c.open]
        revs = world.store.all_reversals()
        first = {}
        for m in world.store.get_messages():
            first.setdefault(m["case_id"], datetime.fromisoformat(m["at"]))
        told = [(first[c.id] - c.debit.at).total_seconds() / 60 for c in cs if c.id in first and c.origin == "detected"]
        flow = {}
        for d in e.debits.values():
            k = f"{d.at:%m-%d}"
            row = flow.setdefault(k, {"day": f"{d.at:%d %b}", "payments": 0, "real_failure": 0, "temporary_hold": 0, "delivered_unconfirmed": 0, "undetermined": 0})
            row["payments"] += 1
            if d.id in e.case_of:
                row[e.cases[e.case_of[d.id]].type] += 1
        spots = {(s["kind"], s["name"]): s for days in (4, 1) for s in hotspots.find(e, now, days=days)}
        needs = [c for c in opened if c.status in ("awaiting_approval", "investigating")]
        return {"now": now, "mode": e.rules.mode, "payments": len(e.debits), "cases": len(cs), "open": len(opened), "needs_person": len(needs),
                "overdue": sum(1 for c in opened if c.escalated), "waiting_partner": sum(1 for c in opened if c.status == "claim_sent"),
                "holds": sum(1 for c in opened if c.status == "monitoring"), "returned": sum(r["amount"] for r in revs),
                "auto": sum(1 for r in revs if r["by"] == "TraceBack rules"), "staff": sum(1 for r in revs if r["by"] != "TraceBack rules"),
                "minutes_to_tell": round(statistics.median(told), 1) if told else None,
                "found_first": sum(1 for c in cs if c.origin == "detected"), "reported": sum(1 for c in cs if c.origin != "detected"),
                "callbacks": calls(),
                "alarms": sum(1 for c in cs if any("refund" in f for f in c.flags)),
                "flow": [flow[k] for k in sorted(flow)], "hotspots": list(spots.values()),
                "queue": [brief(c) for c in sorted(needs, key=lambda c: (-c.priority, c.opened))[:5]],
                "stories": [{"key": k, "title": v[4], "look": v[5], "customer": v[0], "case": e.case_of.get(world.played.get(k, "")),
                             "played": k in world.played} for k, v in STORIES.items()],
                "reader": "gemini" if world.reader.on else "local"}


@app.get("/api/cases")
def cases(view: str = "person", q: str = ""):
    with world.lock:
        e = world.engine
        keep = {"person": lambda c: c.status in ("awaiting_approval", "investigating"), "auto": lambda c: c.status == "auto_pending",
                "waiting": lambda c: c.status in ("claim_sent", "monitoring"), "closed": lambda c: not c.open, "all": lambda c: True}.get(view)
        if not keep:
            raise HTTPException(400, "Unknown view")
        q = q.strip().lower()
        out = [c for c in e.cases.values() if (keep(c) if not q else q in c.id.lower() or q in e.customers[c.debit.customer].name.lower()
                                               or q == e.customers[c.debit.customer].phone or q == c.debit.ref.lower())]
        out.sort(key=(lambda c: -c.resolved.timestamp()) if view == "closed" and not q else (lambda c: (not c.open, -c.priority, c.opened)))
        return {"total": len(out), "cases": [brief(c) for c in out[:100]]}


@app.get("/api/cases/{cid}")
def case(cid: str, role: str = Depends(viewer)):
    with world.lock:
        e = world.engine
        c = e.cases.get(cid)
        if not c:
            raise HTTPException(404, "No such case")
        cust = e.customers[c.debit.customer]
        checks = c.checks
        if c.status == "awaiting_approval":
            checks = e.money_checks(c, world.sim.now, automatic=False, role=role)
        blocked = [k["name"] + ": " + k["detail"] for k in c.checks if not k["ok"]] if c.status == "awaiting_approval" else []
        return {**brief(c), "debit": vars(c.debit), "customer_info": {"name": cust.name, "phone": cust.phone, "account": "••••••" + cust.account[-4:],
                "language": cust.language, "contact": cust.contact}, "refund_due": c.refund_due, "execute_at": c.execute_at, "claim": c.claim,
                "brief": write_brief(c, e), "ai_brief": world.reader.on, "callback": next((b for b in calls() if b["case"] == cid), None),
                "report": c.report, "checks": checks, "why_not_auto": blocked, "priority_why": c.priority_why, "timeline": c.timeline,
                "evidence": [{**vars(x), "hard": x.hard} for x in e.evidence[c.debit.id]], "messages": world.store.get_messages(case_id=cid),
                "claim_packet": e.claim_packet(c) if c.claim else None,
                "refund_by": e.rules.refund_by(c.debit.channel, c.debit.at), "refund_source": e.rules.refund_source(c.debit.channel)}


@app.post("/api/cases/{cid}/summary")
def summary(cid: str, role: str = Depends(signed_in)):
    """Gemini's short version of the brief. Staff only, so visitors cannot use up the key."""
    with world.lock:
        c = world.engine.cases.get(cid)
        if not c:
            raise HTTPException(404, "No such case")
        lines = write_brief(c, world.engine)
    text = shorten(c, world.engine, lines, world.reader if world.reader.on else None)
    if not text:
        raise HTTPException(503, "The AI summary is not available right now. The brief below comes straight from the case record.")
    return {"text": text}


@app.post("/api/callbacks/{bid}/done")
def called(bid: int, role: str = Depends(signed_in)):
    with world.lock:
        try:
            world.engine.called_back(bid, STAFF[role], world.sim.now)
        except NotAllowed as err:
            raise HTTPException(409, str(err))
        return {"ok": True}


@app.post("/api/cases/{cid}/{action}")
def act(cid: str, action: Literal["approve", "decline", "confirm", "check"], a: Decision, role: str = Depends(signed_in)):
    with world.lock:
        e, now, name = world.engine, world.sim.now, STAFF[role]
        try:
            if action == "approve":
                e.approve(cid, name, role, now, a.reason)
            elif action == "decline":
                e.reject(cid, name, role, now, a.reason)
            elif action == "confirm":
                e.confirm_reading(cid, a.evidence_id, name, role, now)
            else:
                e.record_check(cid, a.outcome, a.reason, name, role, now)
        except NotAllowed as err:
            raise HTTPException(409, str(err))
        return {"ok": True}


@app.post("/api/clock")
def clock(m: Minutes):
    with world.lock:
        world.sim.run_until(world.sim.now + timedelta(minutes=m.minutes))
        return {"now": world.sim.now}


@app.post("/api/stories/{key}")
def story(key: str):
    if key not in STORIES:
        raise HTTPException(404, "No such story")
    return world.play(key)


@app.post("/api/mode")
def mode(m: Mode, role: str = Depends(signed_in)):
    if role != "supervisor":
        raise HTTPException(409, "Only a supervisor can change the operating mode.")
    with world.lock:
        world.store.log(world.sim.now, STAFF[role], "mode_changed", None, before=world.engine.rules.mode, after=m.mode)
        world.engine.rules.mode = m.mode
        return {"mode": m.mode}


@app.post("/api/reset")
def reset():
    world.reset()
    return {"ok": True}


@app.get("/api/customers")
def customers():
    with world.lock:
        return [{"id": c.id, "name": c.name, "language": c.language, "contact": c.contact, "last4": c.account[-4:],
                 "messages": world.store.get_messages(customer=c.id)} for c in (world.engine.customers[x.id] for x in CAST)]


@app.post("/api/voice/{session}")
async def voice(session: str, request: Request):
    """Says what it thinks it heard. It never acts: the customer confirms, then uses /api/chat."""
    with world.lock:
        if not world.assistant.spoken(session, "help"):
            raise HTTPException(409, "Start the chat and enter the last 4 digits first.")
    blob = bytearray()
    async for part in request.stream():
        blob += part
        if len(blob) > MAX_BYTES:
            raise HTTPException(413, "That recording is too long.")
    try:
        heard, sure = await run_in_threadpool(twi.hear, bytes(blob))
    except BadAudio as err:
        raise HTTPException(400, str(err))
    with world.lock:
        out = world.assistant.spoken(session, heard)
    return {"heard": "", "say": "", **(out or {}), "silent": heard == "silence", "confidence": round(sure, 2)}


@app.post("/api/chat")
def chat(c: Chat):
    with world.lock:
        if not c.session:
            if c.customer not in world.engine.customers:
                raise HTTPException(404, "No such customer")
            return world.assistant.start(c.customer, c.channel, world.sim.now)
        own = world.assistant.own_words(c.session, c.text)
    # Asked outside the lock, so a slow reply from Gemini never holds up the case engine.
    meaning = understand(c.text, world.reader if world.reader.on else None) if own else None
    with world.lock:
        return world.assistant.say(c.session, c.text, world.sim.now, meaning)


@app.get("/api/audit")
def audit(money: bool = False):
    with world.lock:
        return {"check": world.store.verify(), "rows": world.store.get_audit(limit=80, money_only=money)}


@app.get("/api/rules")
def rules():
    r = world.engine.rules
    return [{"channel": ch, "limit": f"{n} {unit}", "source": r.refund_source(ch)} for ch, (n, unit) in r.refund_within.items()]


@app.get("/api/results")
def results():
    p = HERE.parent / "docs/results.json"
    return json.loads(p.read_text()) if p.exists() else {}


@app.get("/")
def home():
    return FileResponse(HERE / "web/index.html")


app.mount("/web", StaticFiles(directory=HERE / "web"))
