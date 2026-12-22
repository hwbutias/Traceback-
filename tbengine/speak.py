"""Reads Twi messages aloud, for customers who cannot read or have a basic phone.

A message is cut into fixed phrases and facts (money, dates). Each piece is a short recorded clip in
web/twi, so nothing is generated while a customer waits and a clip can be replaced by a real person's voice.
Clips are made by speech/say.py. If any piece has no clip, nothing is read: a customer never hears half a message.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

FOLDER = Path(__file__).parent / "web" / "twi"
ONES = ["siro", "baako", "mmienu", "mmiɛnsa", "ɛnan", "enum", "nsia", "nson", "nwɔtwe", "nkron"]
TEENS = ["du", "dubaako", "dumienu", "dumiɛnsa", "dunan", "dunum", "dunsia", "dunson", "dunwɔtwe", "dunkron"]
TENS = ["", "", "aduonu", "aduasa", "aduanan", "aduonum", "aduosia", "aduɔson", "aduɔwɔtwe", "aduɔkron"]
HUNDREDS = ["", "ɔha", "ahanu", "ahasa", "ahanan", "ahanum", "ahansia", "ahanson", "ahanwɔtwe", "ahankron"]
HOURS = ["nnɔn dumienu", "dɔnko", "nnɔn mmienu", "nnɔn mmiɛnsa", "nnɔn nnan", "nnɔn nnum", "nnɔn nsia", "nnɔn nson", "nnɔn nwɔtwe", "nnɔn nkron", "nnɔn du", "nnɔn dubaako"]
# The voice has no c, j, q, x or z (so zero is "siro"), and English names need spelling the way they sound.
SOUNDS = [("traceback", "tresi bak"), ("gcb", "gyii sii bii"), ("atm", "ee tii ɛm"), ("ghs", "sidi"), ("fees", "fiis"), ("english", "inglis"), ("bank", "baanki")]
# 50, 90 and 4 o'clock could be mistaken for other numbers in this voice, so an amount or time that needs one is
# left out of the speech. It stays on screen. Take a word off this list once a person has recorded it.
UNSURE = {"aduonum", "aduɔkron", "nnɔn nnan"}
MONEY, WHEN, REF = r"GHS ([\d,]+)(?:\.(\d\d))?", r"(\d\d)/(\d\d) (\d\d):(\d\d)", r"(?:Ref |Adanse: )?TB-\d+"
FACT = re.compile(f"{MONEY}|{WHEN}|{REF}")


def number(n: int) -> str:
    """0 to 99 in words."""
    return ONES[n] if n < 10 else TEENS[n - 10] if n < 20 else " ".join(w for w in (TENS[n // 10], ONES[n % 10] if n % 10 else "") if w)


def amount(n: int) -> list[str]:
    """Up to 99,999, one clip for each word, largest first."""
    out = []
    if n >= 1000:
        out += ["apem"] if n < 2000 else ["mpem", *number(n // 1000).split()]
    if n % 1000 >= 100:
        out.append(HUNDREDS[n % 1000 // 100])
    return out + (number(n % 100).split() if n % 100 or not n else [])


def clock(hour: int) -> list[str]:
    part = "anadwo" if hour < 4 or hour >= 20 else "anɔpa" if hour < 12 else "awia" if hour < 16 else "anwummerɛ"
    return [part, HOURS[hour % 12]]


def sure(words: list[str]) -> list[str]:
    """The fact, or nothing if any word in it could be misheard."""
    return [] if UNSURE & set(words) else words


def spell(text: str) -> str:
    text = text.lower()
    for a, b in SOUNDS:
        text = re.sub(rf"\b{a}\b", b, text)
    text = re.sub(r"\d+", lambda m: number(int(m[0])), text)
    return re.sub(r"\s+", " ", text).strip(" .,:;?!·")


def sentences(text: str) -> list[str]:
    return [spell(t) for t in re.split(r"(?<=[.?!])\s+", text)]


def pieces(text: str) -> list[str] | None:
    """The words to say, in order. The case number is left out: staff find a caller by phone number."""
    out, at = [], 0
    for m in FACT.finditer(text):
        out += sentences(text[at:m.start()])
        at = m.end()
        if m[1]:
            cedis, pesewas = int(m[1].replace(",", "")), int(m[2] or 0)
            if cedis > 99_999:
                return None
            out += sure(["sidi", *amount(cedis)] + (["ne pɛsewa", *number(pesewas).split()] if pesewas else []))
        elif m[3]:
            out += ["ɛda a ɛtɔ so", *number(int(m[3])).split()] + sure(clock(int(m[5])) + (["apa ho simma", *number(int(m[6])).split()] if int(m[6]) else []))
    out += sentences(text[at:])
    return [w for w in out if w]


def menu(labels: list[str]) -> list[str]:
    """Each choice, then the key for it."""
    out = []
    for i, label in enumerate(labels, 1):
        out += [*pieces(label), f"mia {number(i)}"]
    return out + (["sɛ wopɛ sɛ wotie bio a, mia nwɔtwe"] if labels else [])


def name(words: str) -> str:
    return hashlib.sha1(words.encode()).hexdigest()[:12] + ".mp3"


# Shown on the USSD menu and never said on a call.
SCREEN_ONLY = {"home", "no_case", "o_report", "o_check", "o_mine", "o_times", "o_safe", "o_home", "o_lang", "o_more", "times", "safe", "p_back", "p_coming", "p_checking", "p_ok", "p_no", "p_wait", "hours", "days", "working days"}
CLIPS = {f.name for f in FOLDER.glob("*.mp3")}


def clips(text: str, labels: list[str] = ()) -> list[str]:
    said = pieces(text)
    files = [name(w) for w in (said or []) + menu(list(labels))]
    return files if said and all(f in CLIPS for f in files) else []


def everything() -> list[str]:
    """Every phrase a Twi customer can hear. speech/say.py records these and a test checks none is missing."""
    from .assistant import S
    from .messages import T, WHAT
    facts = dict(amt="1", due="1", when="01/01 01:00", ref="TB-0001")
    out = {"sidi", "ne pɛsewa", "apa ho simma", "apem", "mpem", "ɛda a ɛtɔ so", *HUNDREDS[1:], *ONES, *TEENS, *TENS[2:], *HOURS, *(clock(h)[0] for h in range(24)), *menu(list("123456789"))}
    for template in [*T["tw"].values(), *(v for k, v in S["tw"].items() if k not in SCREEN_ONLY)]:
        for what in WHAT["tw"].values():
            out |= set(pieces(template.format(what=what, **facts)))
    return sorted(out - UNSURE)
