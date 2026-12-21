import sys
import json

sys.path.insert(0, "devtools/kore")
import bots
import duel

per, until = float(sys.argv[1]), int(sys.argv[2])
bots.EXPAND_PER_YARD, bots.EXPAND_UNTIL = per, until
w = n = 0
for s in range(1, 6):
    for first in (True, False):
        r = duel.play("planner", "balanced", s, first)
        n += 1
        w += r["a_won"]
print(json.dumps({"per_yard": per, "until": until, "wins": w, "games": n}))
