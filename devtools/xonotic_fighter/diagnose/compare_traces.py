"""All traces of from_seeing_to_hitting.py in a folder, added up per answer rate; and the real delay from a picture to our
turning (the smallest yaw error tells it). python devtools/xonotic_fighter/diagnose/compare_traces.py <folder>"""

import glob
import json
import sys

D = sys.argv[1]
groups = {}
for f in sorted(glob.glob(D + "/*.json")):
    groups.setdefault(
        "at" + f.split("-at")[1][:2] if "-at" in f else "at10", []
    ).append(f)
for g, fs in groups.items():
    N = V = aimed = S = hit = H = A = K = 0
    why = {}
    ks = []
    gap = []
    lat = []
    fit = {w / 100: [0, 0] for w in range(0, 16)}
    for f in fs:
        al = json.load(open(f))
        r = [x for x in al if not x["dead"]]
        for x in r:
            N += 1
            fo = [b for b in x["foes"] if b[3] - b[1] >= 0.03]
            if fo:
                V += 1
                on = any(b[0] <= 0.5 <= b[2] and b[1] <= 0.5 <= b[3] for b in fo)
                aimed += on
                hit += on and x["fire"]
                why[x["why"]] = why.get(x["why"], 0) + 1
            S += x["fire"]
        H += r[-1]["hurt"] - r[0]["hurt"]
        A += r[-1]["hurt_ally"] - r[0]["hurt_ally"]
        k = r[-1]["kills"] - r[0]["kills"]
        K += k
        ks.append(k)
        for a, b in zip(al, al[1:]):
            gap.append(b["at"][0] - a["at"][0])
            lat.append(a["at"][1] - a["at"][0])
        # command -> view: turning between two label readings against asked speeds shifted by w after the picture
        for i in range(2, len(al) - 1):
            p, q = al[i - 1], al[i]
            if (
                p["dead"]
                or q["dead"]
                or max(abs(al[j]["at"][3]) for j in (i - 2, i - 1, i)) < 40
            ):
                continue
            t0, t1 = p["at"][1], q["at"][1]
            if not 0.03 < t1 - t0 < 0.2:
                continue
            real = (p["at"][2] - q["at"][2] + 180) % 360 - 180
            for w, e in fit.items():
                tot = 0
                for j in (i - 2, i - 1, i):
                    s = al[j]["at"][0] + w
                    en = al[j + 1]["at"][0] + w
                    tot += al[j]["at"][3] * max(0, min(t1, en) - max(t0, s))
                e[0] += abs(real - tot)
                e[1] += 1
    gap.sort()
    lat.sort()
    print(
        g,
        "n",
        len(fs),
        "alive",
        N,
        "view",
        V,
        "on",
        aimed,
        round(aimed / max(1, V), 2),
        "shots",
        S,
        "on him",
        hit,
        "dmg",
        round(H),
        "ally",
        round(A),
        "kills",
        K,
        ks,
        "per 100 view dmg",
        round(100 * H / max(1, V)),
    )
    print(
        "   why",
        sorted(why.items(), key=lambda t: -t[1]),
        "gap",
        round(gap[len(gap) // 2], 3),
        round(gap[int(len(gap) * 0.95)], 3),
        "answer+labels",
        round(lat[len(lat) // 2], 3),
    )
    print(
        "   yaw error by delay",
        {w: round(e[0] / max(1, e[1]), 2) for w, e in fit.items()},
        "n",
        fit[0][1],
    )
