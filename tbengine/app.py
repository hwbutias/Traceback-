"""Web API and staff dashboard. Run: uvicorn tbengine.app:app

Visitors may play the stories, move the clock, use the customer phones and see headline figures. Cases,
the audit log and the report need a staff sign-in, and the role always comes from the server-side session.
"""
from __future__ import annotations

import json
import os
import random
import statistics
import threading
from functools import lru_cache
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi.concurrency import run_in_threadpool
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import hotspots, lab
from .ai import CaseClassifier, GeminiReader, LocalReader
from .assistant import Assistant, stage_of
from .speak import clips
from .voice import MAX_BYTES, BadAudio, TwiCommands
from .auth import COOKIE, SESSION_SECONDS, STAFF, Staff, TooMany
from .brief import shorten, write as write_brief
from .config import BankRules
from .engine import Engine, NotAllowed
from .listen import understand
from .generator import Factory, make_customers, make_payments
from .models import REAL_FAILURE, Customer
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
        Customer("C0007", "Efua Lartey", "0990000007", "1000009934", "tw", "whatsapp", 10000),
        Customer("C0008", "Abena Owusu", "0990000008", "1000003081", "en", "whatsapp", 20000),
        Customer("C0009", "Kojo Ansah", "0990000009", "1000006175", "en", "whatsapp", 30000),
        Customer("C0010", "Adwoa Sarpong", "0990000010", "1000002758", "en", "whatsapp", 20000, "phone-0010")]
# key -> (customer, channel, engine scenario, GHS, title, what to look for, extra)
STORIES = {
    "ama": ("C0000", "atm_own", "clear_failure", 500, "Ama's cash jams in the ATM", "Hard evidence, low value: refunded automatically after a safety wait", dict(terminal="GCB-ATM-Accra-1", balance=61000, switch="RC=00")),
    "yaw": ("C0001", "atm_other", "clear_failure", 300, "Yaw's withdrawal fails at another bank", "Basic phone: a Twi voice call, and a claim to the other bank", dict(balance=31000, switch="RC=00")),
    "akosua": ("C0002", "pos", "shown_failed_but_settled", 350, "Akosua's card payment shows failed, but it settled", "Proof goes to the customer so nobody pays twice", dict(terminal="POS-Kumasi-4", balance=90000, switch="RC=91")),
    "kofi": ("C0003", "online", "hold", 1200, "Kofi's online payment is only on hold", "Money is not lost: watch it, do not refund", dict(balance=400000, switch="RC=09")),
    "esi": ("C0004", "transfer_bank", "clear_failure", 2500, "Esi's GHS 2,500 transfer is rejected", "Above the limit: an officer is refused, a supervisor may approve", dict(balance=310000, switch="RC=96")),
    "kwame": ("C0005", "transfer_wallet", "clear_failure", 200, "Kwame's wallet message is in unknown wording", "AI reads it, one person confirms it, and a different person must approve", dict(partner="G-Money", balance=21000, switch="RC=91")),
    "selorm": ("C0006", "atm_own", "clear_failure", 400, "Selorm's card works elsewhere six minutes later", "The scheduled refund is stopped at the last check", dict(terminal="GCB-ATM-Ho-1", balance=200000, switch="RC=00")),
    "efua": ("C0007", "atm_own", "silent_failure", 150, "Efua gets no cash, but every record says success", "Matching cannot see it. Open Efua's phone and report it", dict(terminal="GCB-ATM-Tamale-2", balance=17000)),
    "abena": ("C0008", "atm_other", "clear_failure", 250, "Abena's claim gets no reply from the other bank", "Move the clock on two working days: an officer is told who to call", dict(terminal="Bank B ATM Kumasi", partner="Bank B", balance=60000, switch="RC=00")),
    "kojo": ("C0009", "transfer_bank", "missing_proof", 400, "Kojo is charged twice for one transfer", "The second charge is spotted and sent to a person, never refunded automatically", dict(terminal="GCB app", partner="Bank A", payee="****4410", balance=160000, switch="RC=91")),
    "adwoa": ("C0010", "transfer_wallet", "clear_failure", 180, "Adwoa's transfer fails on a new phone", "One warning, 15 of 100 points. The claim is not refused, but a person looks before any money moves", dict(terminal="GCB app", partner="G-Money", balance=52000, switch="RC=91", device="phone-new")),
    "visitor": ("", "", "", 0, "Another bank's customers fail on GCB's side", "GCB holds the proof, so it sends it to their bank without being asked"),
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
        if key == "visitor":
            with self.lock:
                self.played[key] = ""
                now = self.sim.now
                self.engine.help_other_bank("ATM withdrawal", "Bank D", f"GHL{now:%m%d%H%M}1", "GCB-ATM-Takoradi-1", 30000, "DISP-ERR E21 NOTES JAMMED", now)
                self.engine.help_other_bank("transfer to a GCB account", "Bank A", f"GIP{now:%m%d%H%M}2", "GCB account ****7731", 45000, "GIP STATUS=RJCT AC04 ACCOUNT CLOSED", now)
            return {"case": None, "customer": None}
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
            if key == "kojo":
                p = self.factory.make(cust, channel, now + timedelta(minutes=2), scenario, amount=ghs * 100, tidy=True, **extra)
                batch = [self.factory.make(cust, channel, now + timedelta(seconds=20), "normal", amount=ghs * 100, tidy=True, **{**extra, "switch": "RC=00"}), p]
            if key == "abena":
                self.sim.silent.add(p.debit.id)
            self.sim.load(batch)
            self.sim.run_until(now + timedelta(minutes=35 if key == "selorm" else self.engine.rules.window_minutes[channel] + 5))
            case = self.engine.case_of.get(p.debit.id)
            self.played[key] = p.debit.id
            return {"case": case, "customer": cid}


world = World()
staff = Staff()
twi = TwiCommands()
app = FastAPI(title="TraceBack", docs_url=None, redoc_url=None, openapi_url=None)      # those pages load scripts from another site

HEADERS = {
    # Only our own files may run or load, and no other site may show TraceBack inside its page.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; media-src 'self' blob: data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()"}


def over_https(request: Request) -> bool:
    return "https" in (request.url.scheme, request.headers.get("x-forwarded-proto", "").split(",")[0].strip())


@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "http" and request.url.path != "/healthz":
        response = RedirectResponse(str(request.url.replace(scheme="https")), 308)
    elif request.method not in ("GET", "HEAD", "OPTIONS") and (
            request.headers.get("sec-fetch-site") in ("cross-site", "same-site") or (origin and urlsplit(origin).netloc != request.headers.get("host"))):
        response = JSONResponse({"detail": "Requests from other websites are not accepted."}, 403)
    else:
        response = await call_next(request)
    response.headers.update(HEADERS)
    # Answers are never stored. Pages and scripts are checked each time, so a new release shows at once.
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    if over_https(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/healthz")
def healthz():
    return {"ok": True}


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


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class Called(BaseModel):
    note: str = Field("", max_length=500)


class Leave(BaseModel):
    note: str = Field("", max_length=500)


class Pass(BaseModel):
    to: Literal["officer", "supervisor"]
    note: str = Field("", max_length=500)


class Minutes(BaseModel):
    minutes: int = Field(ge=5, le=2880)


class Mode(BaseModel):
    mode: Literal["shadow", "staff_approval", "auto"]


class Chat(BaseModel):
    session: str = ""
    customer: str = ""
    channel: Literal["whatsapp", "app", "ussd", "voice"] = "whatsapp"
    text: str = Field("", max_length=500)
    debit: str = Field("", max_length=20)
    answer: int = 0                # the voice message a customer picks up


def worked_on(c, role):
    return any(t["actor"].split(" (")[0] == STAFF[role] for t in c.timeline)


def call_for(c):
    return next((b for b in world.engine.callbacks if b["case"] == c.id and not b["done_by"]), None)


def todo(c, role):
    """Is this waiting for this role now? The manager oversees everybody's."""
    e = world.engine
    if role == "agent":
        return bool(call_for(c))
    return e.needs_person(c) and role in (e.desk(c), "manager")


def can_see(c, role):
    """Staff see the work that is with them, and what they have already worked on. Only the manager sees it all."""
    return role == "manager" or bool(role) and (world.engine.desk(c) == role or todo(c, role) or worked_on(c, role))


def visible(cid, role):
    c = world.engine.cases.get(cid)
    if not c:
        raise HTTPException(404, "No such case")
    if not can_see(c, role):
        at = world.engine.desk(c)
        raise HTTPException(403, f"This case is with the {STAFF[at].lower()}." if at else "This case is not part of your work.")
    return c


def only(*roles):
    def check(role: str = Depends(signed_in)) -> str:
        if role not in roles:
            raise HTTPException(403, f"Only the {STAFF[roles[0]].lower()} can see this.")
        return role
    return check


def brief(c):
    d = c.debit
    return {"id": c.id, "customer": world.engine.customers[d.customer].name, "channel": d.channel, "family": d.family, "amount": d.amount,
            "at": d.at, "type": c.type, "cause": c.cause, "confidence": c.confidence, "basis": c.basis, "status": c.status,
            "action": c.action, "with": STAFF.get(world.engine.desk(c), ""), "owner": c.owner, "deadline": c.deadline, "priority": c.priority, "band": world.engine.rules.band(c.priority), "urgent": c.urgent, "escalated": c.escalated,
            "assigned": c.assigned, "left": c.left, "pickup_by": c.pickup_by, "pickup_missed": c.pickup_missed, "risk": c.risk, "needs_review": c.needs_review,
            "flags": c.flags, "alarm": c.alarm, "resolution": c.resolution, "resolved": c.resolved, "origin": c.origin, "opened": c.opened}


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
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict", secure=over_https(request))
    return {"role": s.user, "name": name}


@app.post("/api/signout")
def signout(request: Request, response: Response, role: str = Depends(viewer)):
    staff.sign_out(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    if role:
        with world.lock:
            world.store.log(world.sim.now, STAFF[role], "signed_out", None)
    return {"ok": True}


def live_scores(e, now):
    """Detection and speed so far. Only possible because the synthetic traffic carries its own answers."""
    truth = world.sim.truth.values()
    due = [p for p in truth if p.truth and p.debit.at + timedelta(minutes=e.rules.window_minutes[p.debit.channel] + 5) <= now]
    found = [p for p in due if p.debit.id in e.case_of]
    hours = [(c.resolved - c.debit.at).total_seconds() / 3600 for c in e.cases.values()
             if c.type == REAL_FAILURE and c.resolution in ("reversed_auto", "reversed_staff", "returned_by_bank")]
    saved = results()
    return {"problems": len(due), "found": len(found), "detection": round(100 * len(found) / len(due), 1) if due else None,
            "hours": round(statistics.median(hours), 1) if hours else None, "manual_hours": saved.get("assumed_manual_hours")}


def where(debit, role):
    """The story's case if this role may open it, otherwise only who has it. Visitors get the link, which asks them to sign in."""
    c = world.engine.cases.get(world.engine.case_of.get(debit, ""))
    if not c:
        return None, ""
    return (c.id if not role or can_see(c, role) else None), STAFF.get(world.engine.desk(c), "Closed")


@app.get("/api/team")
def team(role: str = Depends(only("manager"))):
    """Who has what, what has not been started and what is late."""
    with world.lock:
        e, now, out = world.engine, world.sim.now, []
        for r in ("agent", "officer", "supervisor"):
            if r == "agent":
                items = [{"case": b["case"] or None, "customer": b["name"], "amount": None, "what": "Call the customer", "since": b["at"], "band": "",
                          "state": "Late" if now - b["at"] > timedelta(hours=1) else "Not started"} for b in calls()]
                done = sum(1 for b in e.callbacks if b["done_by"])
            else:
                mine = sorted((c for c in e.cases.values() if todo(c, r)), key=lambda c: (not c.alarm, not (e.ran_late(c) or c.escalated), -c.priority, c.opened))
                items = [{"case": c.id, "customer": e.customers[c.debit.customer].name, "amount": c.debit.amount, "band": e.rules.band(c.priority), "since": c.opened,
                          "what": "Review an alarm" if c.alarm else {"awaiting_approval": "Approve or decline", "investigating": "Check the records", "claim_sent": "Call the other bank"}.get(c.status, "Check the hold"),
                          "state": "Late" if e.ran_late(c) or c.escalated else "Working on it" if c.assigned else "Left unfinished" if c.left else "Not started"} for c in mine]
                done = sum(1 for c in e.cases.values() if worked_on(c, r) and not todo(c, r))
            acts = [t["at"] for c in e.cases.values() for t in c.timeline if t["actor"].split(" (")[0] == STAFF[r]]
            out.append({"role": r, "name": STAFF[r], "todo": len(items), "new": sum(1 for i in items if i["state"] == "Not started"), "left": sum(1 for i in items if i["state"] == "Left unfinished"), "working": sum(1 for i in items if i["state"] == "Working on it"),
                        "late": sum(1 for i in items if i["state"] == "Late"), "done": done, "last": max(acts, default=None), "items": items[:30],
                        "sent_up": sum(1 for c in e.cases.values() if c.open and e.ran_late(c) and e.desk(c) == "supervisor") if r == "officer" else 0})
        return out


@app.get("/api/overview")
def overview(role: str = Depends(viewer)):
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
        needs = [c for c in cs if e.needs_person(c)]
        yours = [c for c in cs if role and todo(c, role)]
        high = [c for c in needs if e.rules.band(c.priority) == "high"]
        return {"now": now, "mode": e.rules.mode, "payments": len(e.debits), "cases": len(cs), "open": len(opened), "needs_person": len(needs),
                "overdue": sum(1 for c in opened if c.escalated), "waiting_partner": sum(1 for c in opened if c.status == "claim_sent"),
                "holds": sum(1 for c in opened if c.status == "monitoring"), "returned": sum(r["amount"] for r in revs),
                "auto": sum(1 for r in revs if r["by"] == "TraceBack rules"), "staff": sum(1 for r in revs if r["by"] != "TraceBack rules"),
                "minutes_to_tell": round(statistics.median(told), 1) if told else None,
                "found_first": sum(1 for c in cs if c.origin == "detected"), "reported": sum(1 for c in cs if c.origin != "detected"),
                "scores": live_scores(e, now), "high": len(high), "high_untaken": sum(1 for c in high if not c.assigned),
                "high_late": sum(1 for c in high if c.pickup_missed),
                "callbacks": calls() if role in ("agent", "manager") else [], "shared": e.shared[::-1][:6] if role in ("officer", "manager") else [],
                "yours": len(yours), "yours_new": sum(1 for c in yours if not c.assigned and not c.left), "yours_left": sum(1 for c in yours if c.left), "yours_late": sum(1 for c in yours if e.ran_late(c) or c.escalated),
                "alarms": sum(1 for c in cs if c.alarm) if role in ("supervisor", "manager") else 0,
                "flow": [flow[k] for k in sorted(flow)], "hotspots": list(spots.values()) if role and role != "agent" else [],
                "queue": [brief(c) for c in sorted(yours, key=lambda c: (not c.alarm, -c.priority, c.opened))[:5]],
                "stories": [{"key": k, "title": v[4], "look": v[5], "customer": v[0], "case": where(world.played.get(k, ""), role)[0], "with": where(world.played.get(k, ""), role)[1],
                             "played": k in world.played} for k, v in STORIES.items()],
                "reader": "gemini" if world.reader.on else "local"}


@app.get("/api/cases")
def cases(view: str = "person", q: str = "", role: str = Depends(signed_in)):
    with world.lock:
        e = world.engine
        keep = {"person": lambda c: todo(c, role), "auto": lambda c: c.status == "auto_pending",
                "done": lambda c: worked_on(c, role) and not todo(c, role),
                "waiting": lambda c: c.status in ("claim_sent", "monitoring"), "closed": lambda c: not c.open, "all": lambda c: True}.get(view)
        if not keep:
            raise HTTPException(400, "Unknown view")
        q = q.strip().lower()
        out = [c for c in e.cases.values() if can_see(c, role) and (keep(c) if not q else q in c.id.lower() or q in e.customers[c.debit.customer].name.lower()
                                               or q == e.customers[c.debit.customer].phone or q == c.debit.ref.lower())]
        out.sort(key=(lambda c: -c.resolved.timestamp()) if view == "closed" and not q else (lambda c: (not c.alarm, not c.open, -c.priority, c.opened)))
        return {"total": len(out), "cases": [brief(c) for c in out[:100]]}


@app.get("/api/cases/{cid}")
def case(cid: str, role: str = Depends(signed_in)):
    with world.lock:
        e = world.engine
        c = visible(cid, role)
        cust = e.customers[c.debit.customer]
        checks = c.checks
        if c.status == "awaiting_approval":
            checks = e.money_checks(c, world.sim.now, automatic=False, role=role, who=STAFF.get(role, ""))
        blocked = [k["name"] + ": " + k["detail"] for k in c.checks if not k["ok"]] if c.status == "awaiting_approval" else []
        return {**brief(c), "yours": e.desk(c) == role and (c.open or bool(c.alarm)), "can_leave": e.can_leave(c, role), "pass_to": [{"role": r, "name": STAFF[r]} for r in e.can_pass(c, role)], "debit": vars(c.debit), "customer_info": {"name": cust.name, "phone": cust.phone, "account": "••••••" + cust.account[-4:],
                "language": cust.language, "contact": cust.contact}, "refund_due": c.refund_due, "execute_at": c.execute_at, "claim": c.claim,
                "brief": write_brief(c, e), "ai_brief": world.reader.on, "callback": next((b for b in calls() if b["case"] == cid), None),
                "report": c.report, "checks": checks, "why_not_auto": blocked, "risk_why": c.risk_why, "risk_limit": e.rules.risk_review_from, "supervisor_above": e.rules.supervisor_above, "notes": c.notes, 
                "supplied_by": sorted(e.second_person_needed(c)), "priority_why": c.priority_why, "timeline": c.timeline,
                "evidence": [{**vars(x), "hard": x.hard} for x in e.evidence[c.debit.id]], "messages": world.store.get_messages(case_id=cid),
                "desk": e.rules.dispute_desks.get(c.debit.partner, ""), "claim_packet": e.claim_packet(c) if c.claim else None,
                "refund_by": e.rules.refund_by(c.debit.channel, c.debit.at), "refund_source": e.rules.refund_source(c.debit.channel)}


@app.post("/api/cases/{cid}/summary")
def summary(cid: str, role: str = Depends(signed_in)):
    """Gemini's short version of the brief. Staff only, so visitors cannot use up the key."""
    with world.lock:
        c = visible(cid, role)
        lines = write_brief(c, world.engine)
    text = shorten(c, world.engine, lines, world.reader if world.reader.on else None)
    if not text:
        raise HTTPException(503, "The AI summary is not available right now. The brief below comes straight from the case record.")
    return {"text": text}


@app.post("/api/callbacks/{bid}/done")
def called(bid: int, n: Called = Called(), role: str = Depends(only("agent"))):
    with world.lock:
        try:
            world.engine.called_back(bid, STAFF[role], world.sim.now, n.note)
        except NotAllowed as err:
            raise HTTPException(409, str(err))
        return {"ok": True}


@app.post("/api/cases/{cid}/note")
def note(cid: str, n: Note, role: str = Depends(signed_in)):
    with world.lock:
        visible(cid, role)
        try:
            world.engine.add_note(cid, n.text, STAFF[role], role, world.sim.now)
        except NotAllowed as err:
            raise HTTPException(409, str(err))
        return {"ok": True}


@app.post("/api/cases/{cid}/leave")
def leave(cid: str, p: Leave, role: str = Depends(signed_in)):
    with world.lock:
        visible(cid, role)
        try:
            world.engine.leave(cid, p.note, STAFF[role], role, world.sim.now)
        except NotAllowed as err:
            raise HTTPException(409, str(err))
        return {"ok": True}


@app.post("/api/cases/{cid}/pass")
def pass_on(cid: str, p: Pass, role: str = Depends(signed_in)):
    with world.lock:
        visible(cid, role)
        try:
            world.engine.pass_on(cid, p.to, p.note, STAFF[role], role, world.sim.now)
        except NotAllowed as err:
            raise HTTPException(409, str(err))
        return {"ok": True, "to": STAFF[p.to]}


@app.post("/api/cases/{cid}/{action}")
def act(cid: str, action: Literal["approve", "decline", "confirm", "check", "chase", "take", "review"], a: Decision, role: str = Depends(signed_in)):
    with world.lock:
        e, now, name = world.engine, world.sim.now, STAFF[role]
        at = e.desk(visible(cid, role))
        if at and at != role:
            raise HTTPException(409, f"This case is with the {STAFF[at].lower()} now.")
        try:
            if action == "approve":
                e.approve(cid, name, role, now, a.reason)
            elif action == "decline":
                e.reject(cid, name, role, now, a.reason)
            elif action == "chase":
                done = e.log_partner_call(cid, a.reason, name, role, now)
                world.sim.silent.discard(done.debit.id)          # the simulated bank answers once somebody rings
            elif action == "review":
                e.review_alarm(cid, a.reason, name, role, now)
            elif action == "take":
                e.take(cid, name, role, now)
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
def story(key: str, role: str = Depends(viewer)):
    if key not in STORIES:
        raise HTTPException(404, "No such story")
    out = world.play(key)
    with world.lock:
        c = world.engine.cases.get(out["case"] or "")
        return {**out, "yours": bool(c and can_see(c, role)), "with": STAFF.get(world.engine.desk(c), "") if c else ""}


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


LABEL = {"refunded": ("Money returned", "ok"), "refund_coming": ("Refund on the way", "ok"), "released": ("Hold ended, money back", "ok"),
         "proof": ("Went through", "ok"), "claim": ("We are claiming it back", "warn"), "hold": ("On hold, not lost", "warn"),
         "checking": ("We are checking it", "warn"), "rejected": ("Not refunded", "plain")}


def payments(cid):
    """What the bank app would show beside each recent payment."""
    e, out = world.engine, []
    for i in e.by_customer[cid][-4:][::-1]:
        d, case = e.debits[i], e.cases.get(e.case_of.get(i, ""))
        label = LABEL[stage_of(case)] if case else ("Completed", "plain") if i in e.completed else ("Not confirmed yet", "warn")
        out.append({"id": i, "amount": d.amount, "channel": d.channel, "at": d.at, "place": d.terminal, "label": label[0], "tone": label[1]})
    return out


@app.get("/api/report")
def report(role: str = Depends(only("manager"))):
    """The last 30 days by ATM and partner: what to fix, and what to raise with each partner."""
    with world.lock:
        e, now = world.engine, world.sim.now
        since, rows, shops = now - timedelta(days=30), {}, {}
        mine = [d for d in e.debits.values() if since <= d.at <= now]
        for d in mine:
            case = e.cases.get(e.case_of.get(d.id, ""))
            keys = [("Partner", d.partner)] if d.channel != "atm_own" else [("ATM", d.terminal)]
            # Shops get their own table, so a failed card payment is not counted twice in the first one.
            for table, k in [(rows, k) for k in keys] + ([(shops, ("Merchant", d.terminal))] if d.family == "merchant" else []):
                r = table.setdefault(k, {"kind": k[0], "name": k[1], "payments": 0, "failures": 0, "amount": 0, "open": 0, "hours": []})
                r["payments"] += 1
                if case and case.type == REAL_FAILURE:
                    r["failures"] += 1
                    r["amount"] += d.amount
                    r["open"] += case.open
                    if not case.open:
                        r["hours"].append((case.resolved - d.at).total_seconds() / 3600)
        tidy = lambda table: [{**r, "rate": round(100 * r["failures"] / r["payments"], 1), "hours": round(statistics.median(r["hours"]), 1) if r["hours"] else None}
               for r in table.values() if r["failures"]]
        out = tidy(rows)
        return {"from": min((d.at for d in mine), default=now), "to": now, "payments": len(mine), "failures": sum(r["failures"] for r in out),
                "rows": sorted(out, key=lambda r: (-r["failures"], r["name"])),
                "merchants": sorted(tidy(shops), key=lambda r: (-r["failures"], r["name"]))[:10]}


@app.get("/api/customers")
def customers():
    with world.lock:
        return [{"id": c.id, "name": c.name, "language": c.language, "contact": c.contact, "last4": c.account[-4:],
                 "messages": [{**m, "clips": clips(m["body"]) if m["language"] == "tw" else []} for m in world.store.get_messages(customer=c.id)], "payments": payments(c.id)} for c in (world.engine.customers[x.id] for x in CAST)]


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
        heard, sure = await run_in_threadpool(twi.hear, bytes(blob), world.engine.rules.speech_confidence)
    except BadAudio as err:
        raise HTTPException(400, str(err))
    with world.lock:
        out = world.assistant.spoken(session, heard)
    return {"heard": "", "say": "", **(out or {}), "silent": heard == "silence", "confidence": round(sure, 2),
            "tries": world.engine.rules.speech_tries}


@app.post("/api/chat")
def chat(c: Chat):
    with world.lock:
        if not c.session:
            if c.customer not in world.engine.customers:
                raise HTTPException(404, "No such customer")
            return world.assistant.start(c.customer, c.channel, world.sim.now, c.debit, c.answer)
        own = world.assistant.own_words(c.session, c.text)
    # Asked outside the lock, so a slow reply from Gemini never holds up the case engine.
    meaning = understand(c.text, world.reader if world.reader.on else None) if own else None
    with world.lock:
        return world.assistant.say(c.session, c.text, world.sim.now, meaning)


@app.get("/api/audit")
def audit(money: bool = False, role: str = Depends(only("manager"))):
    with world.lock:
        return {"check": world.store.verify(), "rows": world.store.get_audit(limit=80, money_only=money)}


@app.get("/api/rules")
def rules():
    r = world.engine.rules
    return [{"channel": ch, "limit": f"{n} {unit}", "source": r.refund_source(ch)} for ch, (n, unit) in r.refund_within.items()]


@lru_cache(maxsize=2048)
def lab_run(kind, amount, proof, warning, bank, who):
    return lab.run(world.engine.rules, kind, amount, proof, warning, bank, who)


@app.get("/api/lab")
def try_to_break_it(kind: Literal["transfer", "shop", "atm"], amount: Literal["200", "500", "800", "2500"],
                    proof: Literal["system", "ai", "officer", "none", "delivered"], warning: Literal["no", "yes"],
                    bank: Literal["no", "before", "after"], who: Literal["nobody", "officer", "supervisor"]):
    """Open to visitors. It runs the real engine in a private copy, so nothing in the demo changes."""
    return lab_run(kind, int(amount), proof, warning, bank, who)


@app.get("/api/results")
def results():
    p = HERE.parent / "docs/results.json"
    return json.loads(p.read_text()) if p.exists() else {}


@app.get("/")
def home():
    return FileResponse(HERE / "web/index.html")


app.mount("/web", StaticFiles(directory=HERE / "web"))
