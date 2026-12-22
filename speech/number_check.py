"""Which number clips could be taken for another number? Compares what the listener wrote with every number we can say.

    python speech/number_check.py scores.json
"""
import json
import re
import sys

sys.path.insert(0, ".")
from tbengine.speak import HOURS, HUNDREDS, ONES, TEENS, TENS  # noqa: E402


def far(a, b):
    a, b = (re.sub(r"[^a-zɛɔ]", "", t.lower()) for t in (a, b))
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


GROUPS = {"number words": ONES + TEENS + TENS[2:], "hundreds and thousands": HUNDREDS[1:] + ["apem", "mpem"],
          "hours": HOURS, "keys": ["mia " + w for w in ONES[1:]]}


def margin(w, heard):
    """How much nearer the listener's words are to w than to any other number, or None if w is not a number."""
    for words in GROUPS.values():
        if w in words:
            return min(far(x, heard) for x in words if x != w) - far(w, heard)


def unclear(scores):
    """Clips where the listener's words are as close, or closer, to a different number."""
    out = {}
    for group, words in GROUPS.items():
        for w in [w for w in dict.fromkeys(words) if w in scores]:
            heard = scores[w]["heard"]
            rival = min((x for x in dict.fromkeys(words) if x != w), key=lambda x: far(x, heard))
            if far(rival, heard) <= far(w, heard):
                out[w] = (group, heard, rival)
    return out


if __name__ == "__main__":
    scores = json.load(open(sys.argv[1]))
    bad = unclear(scores)
    for w, (group, heard, rival) in bad.items():
        print(f"{group}: {w} | heard {heard} | could be {rival}")
    for g, words in GROUPS.items():
        print(f"{g}: {len(set(words) & set(scores)) - sum(b[0] == g for b in bad.values())} of {len(set(words))} clear")
