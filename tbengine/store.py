"""Durable records: the audit log, simulated reversals, case snapshots and messages.

Works on SQLite (default) and PostgreSQL (set DATABASE_URL). The database itself, not
just the application, refuses to change the audit log or to refund one debit twice.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import (BigInteger, Column, Integer, MetaData, String, Table, Text,
                        create_engine, insert, select, text, update)
from sqlalchemy.pool import StaticPool

meta = MetaData()
audit = Table("audit_log", meta, Column("seq", Integer, primary_key=True, autoincrement=False),
              Column("at", String(32), nullable=False), Column("actor", String(80), nullable=False),
              Column("event", String(60), nullable=False), Column("case_id", String(20)),
              Column("data", Text, nullable=False), Column("prev", String(64), nullable=False),
              Column("hash", String(64), nullable=False))
reversals = Table("reversals", meta, Column("debit_id", String(20), primary_key=True),
                  Column("case_id", String(20), nullable=False), Column("amount", BigInteger, nullable=False),
                  Column("by", String(80), nullable=False), Column("at", String(32), nullable=False),
                  Column("evidence", Text, nullable=False))
cases = Table("cases", meta, Column("id", String(20), primary_key=True), Column("body", Text, nullable=False))
messages = Table("messages", meta, Column("id", Integer, primary_key=True, autoincrement=False),
                 Column("case_id", String(20)), Column("customer", String(20), nullable=False),
                 Column("channel", String(20), nullable=False), Column("language", String(5), nullable=False),
                 Column("stage", String(40), nullable=False), Column("body", Text, nullable=False),
                 Column("at", String(32), nullable=False))

LOCKED = ("audit_log", "reversals")


def _digest(prev, seq, at, actor, event, case_id, data):
    body = json.dumps([prev, seq, at, actor, event, case_id, data], separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


class Store:
    def __init__(self, url: str = "sqlite://"):
        kw = {}
        if url.startswith("sqlite"):
            kw = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
        self.engine = create_engine(url, **kw)
        self.conn = None
        with self.engine.begin() as c:
            # The demo rebuilds its synthetic world at start-up, so begin from clean tables.
            meta.drop_all(c)
            meta.create_all(c)
            self._lock_tables(c)
        self.seq, self.last = 0, "0" * 64
        self.msg = 0

    def _lock_tables(self, c):
        if self.engine.dialect.name == "sqlite":
            for t in LOCKED:
                for op in ("UPDATE", "DELETE"):
                    c.execute(text(f"CREATE TRIGGER {t}_{op.lower()} BEFORE {op} ON {t} "
                                   f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END"))
        else:
            c.execute(text("CREATE OR REPLACE FUNCTION tb_append_only() RETURNS trigger AS $$ "
                           "BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$ LANGUAGE plpgsql"))
            for t in LOCKED:
                c.execute(text(f"CREATE TRIGGER {t}_locked BEFORE UPDATE OR DELETE OR TRUNCATE ON {t} "
                               f"FOR EACH STATEMENT EXECUTE FUNCTION tb_append_only()"))

    @contextmanager
    def tx(self):
        """Group writes so a refund and its audit entry succeed or fail together."""
        if self.conn is not None:
            yield self.conn
            return
        state = (self.seq, self.last, self.msg)
        with self.engine.begin() as c:
            self.conn = c
            try:
                yield c
            except BaseException:
                self.seq, self.last, self.msg = state
                raise
            finally:
                self.conn = None

    def log(self, at: datetime, actor: str, event: str, case_id: str | None = None, **data):
        with self.tx() as c:
            seq, stamp = self.seq + 1, at.isoformat()
            body = json.dumps(data, sort_keys=True, default=str)
            h = _digest(self.last, seq, stamp, actor, event, case_id, body)
            c.execute(insert(audit).values(seq=seq, at=stamp, actor=actor, event=event, case_id=case_id,
                                           data=body, prev=self.last, hash=h))
            self.seq, self.last = seq, h
            return seq

    def verify(self) -> dict:
        """Recompute the whole chain. Also catches a shortened log while running."""
        prev, n = "0" * 64, 0
        with self.tx() as c:
            for r in c.execute(select(audit).order_by(audit.c.seq)):
                n += 1
                good = r.seq == n and r.prev == prev and r.hash == _digest(
                    prev, r.seq, r.at, r.actor, r.event, r.case_id, r.data)
                if not good:
                    return {"ok": False, "entries": n, "broken_at": r.seq}
                prev = r.hash
        ok = n == self.seq and prev == self.last
        return {"ok": ok, "entries": n, "broken_at": None if ok else n + 1}

    def post_reversal(self, debit_id, case_id, amount, by, at, evidence: list):
        with self.tx() as c:
            c.execute(insert(reversals).values(debit_id=debit_id, case_id=case_id, amount=amount, by=by,
                                               at=at.isoformat(), evidence=json.dumps(evidence)))

    def reversal(self, debit_id):
        with self.tx() as c:
            return c.execute(select(reversals).where(reversals.c.debit_id == debit_id)).mappings().first()

    def all_reversals(self):
        with self.tx() as c:
            return [dict(r) for r in c.execute(select(reversals)).mappings()]

    def save_case(self, case_id, body: dict):
        blob = json.dumps(body, default=str)
        with self.tx() as c:
            if not c.execute(update(cases).where(cases.c.id == case_id).values(body=blob)).rowcount:
                c.execute(insert(cases).values(id=case_id, body=blob))

    def add_message(self, case_id, customer, channel, language, stage, body, at):
        with self.tx() as c:
            self.msg += 1
            c.execute(insert(messages).values(id=self.msg, case_id=case_id, customer=customer, channel=channel,
                                              language=language, stage=stage, body=body, at=at.isoformat()))

    def get_messages(self, customer=None, case_id=None):
        q = select(messages).order_by(messages.c.id)
        if customer:
            q = q.where(messages.c.customer == customer)
        if case_id:
            q = q.where(messages.c.case_id == case_id)
        with self.tx() as c:
            return [dict(r) for r in c.execute(q).mappings()]

    def get_audit(self, case_id=None, limit=100, money_only=False):
        q = select(audit).order_by(audit.c.seq.desc()).limit(limit)
        if case_id:
            q = q.where(audit.c.case_id == case_id)
        if money_only:
            q = q.where(audit.c.event == "reversal_posted")
        with self.tx() as c:
            return [{**r, "data": json.loads(r["data"])} for r in c.execute(q).mappings()]
