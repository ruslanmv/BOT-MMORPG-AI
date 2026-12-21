"""Our Rock Paper Scissors bot ("finder") for Kaggle's official local engine.

Plain pattern finding (no learning library, no network): several simple predictors of
the opponent's next move, each also tried "shifted" by one or two signs; every round the
bot plays the counter to the predictor that has scored best recently. Random until
there is history, so it is not trivially predictable itself.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict

SIGNS = 3
DECAY = 0.95
_st: dict = {}


def beat(x: int) -> int:
    return (x + 1) % SIGNS


def _reset():
    _st.clear()
    _st.update(
        mine=[],
        opp=[],
        scores=defaultdict(float),
        last_preds={},
        m1=defaultdict(Counter),
        m2=defaultdict(Counter),
        mp=defaultdict(Counter),
    )


def _predictions():
    opp, mine = _st["opp"], _st["mine"]
    p = {}
    if not opp:
        return p
    p["repeat"] = opp[-1]
    p["freq"] = Counter(opp).most_common(1)[0][0]
    p["freq20"] = Counter(opp[-20:]).most_common(1)[0][0]
    c = _st["m1"].get(opp[-1])
    if c:
        p["markov1"] = c.most_common(1)[0][0]
    if len(opp) >= 2:
        c = _st["m2"].get((opp[-2], opp[-1]))
        if c:
            p["markov2"] = c.most_common(1)[0][0]
    if mine:
        p["beat_my_last"] = beat(mine[-1])
        c = _st["mp"].get((mine[-1], opp[-1]))
        if c:
            p["pair"] = c.most_common(1)[0][0]
    return p


def finder(obs, config):
    step = obs.step
    if step == 0 or not _st:
        _reset()
    if step > 0:
        o = int(obs.lastOpponentAction)
        opp, mine = _st["opp"], _st["mine"]
        # score last round's predictions (and their shifted variants)
        for name, pred in _st["last_preds"].items():
            for shift in range(SIGNS):
                k = (name, shift)
                _st["scores"][k] *= DECAY
                guess = (pred + shift) % SIGNS
                if guess == o:
                    _st["scores"][k] += 1
                elif beat(guess) == o:
                    _st["scores"][k] -= 1
        # update the move tables with what the opponent did after each context
        if opp:
            _st["m1"][opp[-1]][o] += 1
        if len(opp) >= 2:
            _st["m2"][(opp[-2], opp[-1])][o] += 1
        if opp and mine:
            _st["mp"][(mine[-1], opp[-1])][o] += 1
        opp.append(o)
    preds = _predictions()
    _st["last_preds"] = preds
    move = random.randrange(SIGNS)
    if preds and step > 3:
        best = max(
            ((n, s) for n in preds for s in range(SIGNS)),
            key=lambda k: _st["scores"][k],
        )
        if _st["scores"][best] > 0.5:
            move = beat((preds[best[0]] + best[1]) % SIGNS)
    _st["mine"].append(move)
    return int(move)
