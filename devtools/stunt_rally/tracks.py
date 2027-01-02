"""Read the game's own track list and split it into practice and final tracks (dev only)."""

import hashlib
import re

LINE = re.compile(r"^\s*(\d+),(\S+)\s+v\S+.*?:(\S+)\s*\|(.*?)\|?\s*!\s*(\d+)\s*\*\s*(\d+)\s+T=\s*([\d.]+)")


# loaded once for a first picture before the split existed (nobody drove): used for nothing, not practice, not final
SEEN = {"Isl12-Beach"}


def is_final(name):
    return int(hashlib.sha256(("stunt-final:" + name).encode()).hexdigest(), 16) % 5 == 0


def load(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        m = LINE.match(line)
        if not m or m[2].startswith("Test") or m[2] in SEEN:
            continue
        r = {k: int(v) for k, v in re.findall(r"([ocwJLPsunl~/])(\d)", m[4])}
        out[m[2]] = {"scenery": m[3], "hard": int(m[5]), "stars": int(m[6]), "human": float(m[7]), "final": is_final(m[2]), **r}
    return out


if __name__ == "__main__":
    import collections
    import sys

    t = load(sys.argv[1])
    print(len(t), "tracks,", sum(v["final"] for v in t.values()), "final")
    for name, rule in (
        ("no loops, no pipes", lambda v: v["L"] == 0 and v["P"] == 0),
        ("no loops", lambda v: v["L"] == 0),
        ("no loops, hard <= 3", lambda v: v["L"] == 0 and v["hard"] <= 3),
    ):
        s = [v for v in t.values() if rule(v)]
        print(name, len(s), "final", sum(v["final"] for v in s), sorted(collections.Counter(v["hard"] for v in s).items()))
    print("jumps", sorted(collections.Counter(v["J"] for v in t.values()).items()), "human time", sorted(v["human"] for v in t.values())[:: max(1, len(t) // 8)])
