"""What happens between an enemy in view and a hit? Practice arenas only; the game's labels are read to understand, a
player with the learned eyes never gets them. `perfect` = the same moving and aiming with the labels as its eyes: how
much of the problem is the rule and not the eyes?

  XON_EYES=<weights> python devtools/xonotic_fighter/diagnose/from_seeing_to_hitting.py play <out> <arena> eyes|perfect|perfect-sharp <seed> [answers a second]
  python devtools/xonotic_fighter/diagnose/from_seeing_to_hitting.py show <out>"""

import dataclasses
import json
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc"), str(HERE.parents[1])]
import play  # noqa: E402

MARKS = {"aim": 0.5, "fire": 0.6}


def why(motor) -> str:
    """The first reason why the trigger was not pulled at the target of this picture."""
    from devtools.xonotic_fighter.temporal.motor import FIRE_TEAM_CONFIDENCE as SURE

    t = motor.target
    if t is None:
        return "no target"
    if motor.previous.fire:
        return "shot"
    if t.enemy < SURE:
        return "side not sure"
    if t.confidence < motor.fire:
        return "somebody there, not sure enough"
    if not t.covers_center(0):
        return "not on him yet"
    if any(d.enemy < SURE and d.covers_center(0.035) for d in motor.view):
        return "maybe an ally in the way"
    return "waits for a second picture"


def run(
    out: Path, arena: str, kind: str, seed: int, minutes: float = 1.5, fps: int = 10
) -> None:
    fe, fr, rows, last = play.fe, play.fr, [], None
    quick = os.environ.get("XON_QUICK") == "1"  # answers sooner, see play.New.one_call
    play.gentle.begin("Xonotic: from seeing to hitting")
    if arena in play.FINAL_MAPS:
        raise SystemExit("the final arenas are only for the final")
    if kind == "eyes":
        who = play.New(Path(os.environ["XON_EYES"]), seed, False, MARKS, quick)
    elif kind == "perfect-sharp":
        who = fr.Sharp(seed)
        who.AGE, who.WORK = 0.0, 0.015  # labels are read just now, not from a picture
    else:
        who = fr.Fighter(seed)
    rule = who.motor.walk if kind == "eyes" else who
    if (
        "XON_SCAN" in os.environ
    ):  # seconds between two looks around; a big number: never
        rule.SCAN = rule.next_look = float(os.environ["XON_SCAN"])
    if kind != "perfect":
        rule.FOLLOW = (
            os.environ.get("XON_FOLLOW") == "1"
        )  # walk after a far ally when nobody is to be fought
    out.mkdir(parents=True, exist_ok=True)
    with fe.Match(arena, out / "match", team="red" if seed % 2 == 0 else "blue", minutes=minutes + 2, fps=fps, fresh=quick) as m:  # fmt: skip
        me, others = m.labels()
        first = me.time
        while me.time - first < minutes * 60:
            pic = m.picture()
            change, last = fr.changed(last, pic), pic
            answer = None  # ms from the arrival of the picture until the keys are sent
            if kind == "eyes":
                act, _ = who.act(pic, m.stamp, change)
                m.act(**dataclasses.asdict(act))
                answer = round(1000 * (play.time.perf_counter() - m.stamp), 1)
                new, others = m.labels()
                reason = why(who.motor)
            else:
                new, others = m.labels()
                if me.dead and kind == "perfect-sharp":
                    who.new_life()
                now = play.time.perf_counter() if kind == "perfect-sharp" else m.stamp
                there = [] if me.dead else fr.from_labels(others)
                act = who.act(there, now, change)
                if kind == "perfect-sharp":
                    act.fire = bool(there) and who.shot(now)[0] and not fr.ally_in_the_way(there)  # fmt: skip
                m.act(**dataclasses.asdict(act))
                reason = "shot" if act.fire else "not"
            me = new or me
            foes = [[round(v, 3) for v in o.box] + [round(o.distance)] for o in others if o.box and o.seen and not o.dead and not o.ally]  # fmt: skip
            friends = [[round(v, 3) for v in o.box] + [round(o.distance)] for o in others if o.box and o.seen and not o.dead and o.ally]  # fmt: skip
            view = [[round(v, 3) for v in (d.x, d.y, d.w, d.h, d.confidence, d.enemy)] for d in who.motor.view] if kind == "eyes" else []  # fmt: skip
            rows.append({"t": round(me.time - first, 2), "dead": me.dead, "pitch": round(me.pitch, 1), "health": me.health, "foes": foes, "allies": friends, "view": view, "unseen": [round(o.distance) for o in others if o.seen and not o.dead and not o.ally and not o.box], "fire": act.fire,
                         "why": reason, "answer": answer, "let_go": m.expired, "at": [round(m.stamp, 3), round(play.time.perf_counter(), 3), round(me.yaw, 1), round(act.yaw), round(act.pitch)], "hurt": me.hurt_enemies, "hurt_ally": me.hurt_allies, "kills": me.kills})  # fmt: skip
    (out / f"{arena}-{kind}-{seed}{'' if fps == 10 else f'-at{fps}'}.json").write_text(
        json.dumps(rows)
    )


def show(out: Path) -> None:
    for f in sorted(out.glob("*.json")):
        r = [x for x in json.loads(f.read_text()) if not x["dead"]]
        near = lambda x: max(x["foes"], key=lambda b: b[3] - b[1], default=None)  # noqa: E731
        view = [x for x in r if near(x) and near(x)[3] - near(x)[1] >= 0.03]
        on = [x for x in view if any(b[0] <= 0.5 <= b[2] and b[1] <= 0.5 <= b[3] for b in x["foes"])]  # fmt: skip
        far = sorted(near(x)[4] for x in view)
        off = sorted(abs(x["pitch"]) for x in r if not x["foes"])
        print(json.dumps({"match": f.stem, "pictures": len(r), "enemy_in_view": len(view), "crosshair_on_enemy": len(on),
                          "shots": sum(x["fire"] for x in r), "shots_on_enemy": sum(x["fire"] for x in on), "damage": round(r[-1]["hurt"] - r[0]["hurt"]),
                          "on_allies": round(r[-1]["hurt_ally"] - r[0]["hurt_ally"]), "kills": r[-1]["kills"] - r[0]["kills"],
                          "distance_quarters": [far[len(far) * k // 4] for k in (1, 2, 3)] if far else None,
                          "tilt_while_searching_half_and_most": [off[len(off) // 2], off[len(off) * 9 // 10]] if off else None,
                          "why_not": Counter(x["why"] for x in view).most_common()}))  # fmt: skip


if __name__ == "__main__":
    if sys.argv[1] == "show":
        show(Path(sys.argv[2]))
    else:
        run(Path(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]), fps=int(sys.argv[6]) if len(sys.argv) > 6 else 10, minutes=float(os.environ.get("XON_MINUTES", 1.5)))  # fmt: skip
