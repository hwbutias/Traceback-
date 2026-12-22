"""Staff sign-in. Passwords come from the server's settings, never from the code.

STAFF_OFFICER_PASSWORD, STAFF_SUPERVISOR_PASSWORD, STAFF_AGENT_PASSWORD. An account with no
password, or one shorter than 12 characters, is switched off, so a missing setting fails closed.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time

COOKIE = "tb_staff"
STAFF = {"officer": "Operations officer", "supervisor": "Operations supervisor", "agent": "Call-centre agent"}
MIN_LENGTH = 12
SESSION_SECONDS = 8 * 3600
TRIES, WINDOW = 8, 300


class TooMany(Exception):
    pass


def _h(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Staff:
    def __init__(self, env=os.environ, clock=time.monotonic):
        self.clock = clock
        found = {u: env.get(f"STAFF_{u.upper()}_PASSWORD", "") for u in STAFF}
        self.passwords = {u: _h(p) for u, p in found.items() if len(p) >= MIN_LENGTH}
        self.sessions: dict[str, tuple[str, float]] = {}     # hash of token -> (user, expiry)
        self.misses: dict[str, list[float]] = {}

    def sign_in(self, user: str, password: str, source: str) -> str | None:
        now = self.clock()
        self.misses = {k: t for k, v in self.misses.items() if (t := [x for x in v if now - x < WINDOW])}
        if len(self.misses.get(source, [])) >= TRIES:
            raise TooMany
        good = hmac.compare_digest(self.passwords.get(user, _h(secrets.token_hex())), _h(password))
        if not good:
            self.misses.setdefault(source, []).append(now)
            return None
        self.misses.pop(source, None)
        self.sessions = {k: v for k, v in self.sessions.items() if v[1] > now}
        token = secrets.token_urlsafe(32)
        self.sessions[_h(token)] = (user, now + SESSION_SECONDS)
        return token

    def who(self, token: str | None) -> str | None:
        user, until = self.sessions.get(_h(token or ""), (None, 0))
        return user if until > self.clock() else None

    def sign_out(self, token: str | None):
        self.sessions.pop(_h(token or ""), None)
