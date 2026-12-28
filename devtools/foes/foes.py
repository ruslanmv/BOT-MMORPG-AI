"""One entrance to all our ways of finding enemies, for any game: pictures in, "who is where" out. No keys (dev only; README.md).

    python devtools/foes/foes.py list genshin                       # which ways this game has, and which may be believed
    python devtools/foes/foes.py look genshin a.jpg b.jpg           # what each way sees in these pictures, as numbers

    f = Foes("genshin")                                             # reads games/genshin.json
    f.look(t, picture_bgr, cam_degrees, health=0.9)                 # each look; cam: compass degrees of the camera
    f.near(t)                                                       # [Foe]: also those behind her
    f.enemies(t, cam)                                               # [(degrees from straight ahead, kind, sure)] for survival.Enemy

A new game is a new file in ``games/``; a new way of finding enemies is one small class here with ``look``. A way counts only when its
``passed`` file (made by its own check on that game's pictures) says pass; without it the way is a hint: shown, never acted on."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
DATA = DEV.parent / ".dev-data"


def tool(path: str):
    """One of our existing programs, loaded from its own place: nothing is copied."""
    name = "foes_" + path.replace("/", "_").removesuffix(".py")
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, DEV / path)
        sys.modules[name] = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(sys.modules[name])
        except BaseException:
            del sys.modules[name]
            raise
    return sys.modules[name]


def turn(a: float) -> float:
    """-180..180"""
    return (a + 180) % 360 - 180


@dataclass
class Sign:
    way: float  # degrees from straight ahead, right is positive
    box: tuple | None = None  # shares of the picture; None: not in the picture
    side: str = "enemy"  # "enemy", "friend"
    sure: float = 0.5


@dataclass
class Foe:
    way: float  # compass degrees
    t: float  # last seen
    since: float
    by: dict = field(default_factory=dict)  # way of finding -> last time
    box: tuple | None = None
    side: str = "enemy"
    sure: float = 0.5
    trusted: bool = (
        False  # at least one way that passed its check in this game has seen it
    )
    level: int | None = None
    looks: int = 0


# -- the ways -------------------------------------------------------------------------------------------------------------
class Bar:
    """The health bar over an enemy (enemy_eyes/healthbar.py)."""

    def __init__(self, view, **settings):
        self.m, self.view = tool("enemy_eyes/healthbar.py"), view
        self.bar = self.m.Bar(**settings)

    def look(self, bgr):
        return [
            Sign(((a + c) / 2 - 0.5) * self.view, (a, b, c, d), sure=0.8)
            for a, b, c, d in self.m.find(bgr, self.bar)
        ]


class Mark:
    """The game's own mark towards an enemy that noticed her, also out of sight (attack_warning/mobs.py)."""

    def __init__(self, view, **settings):
        self.m = tool("attack_warning/mobs.py")
        self.ring = self.m.Ring(**settings)

    def look(self, bgr):
        return [Sign(turn(d), sure=0.6) for d, _, _ in self.m.find(bgr, self.ring)]


class Body:
    """The whole monster, bar or not: our trained network (enemy_eyes/eyes.py)."""

    def __init__(self, view, weights, least=0.5):
        self.m, self.view, self.least = tool("enemy_eyes/eyes.py"), view, least
        self.net = self.m.load(place(weights))

    def look(self, bgr):
        return [
            Sign(
                (x - 0.5) * self.view,
                (x - 0.3 * h, y - h / 2, x + 0.3 * h, y + h / 2),
                sure=s,
            )
            for x, y, h, s in self.m.look(self.net, bgr, self.least)
        ]


class People:
    """Friend or enemy, with a closer second look (luanti_shooter/eyes.py)."""

    def __init__(self, view, weights, least=0.5):
        self.m, self.view, self.least = tool("luanti_shooter/eyes.py"), view, least
        self.net = self.m.load(place(weights))

    def look(self, bgr):
        out = []
        for x, y, h, team, s, _ in self.m.look(self.net, bgr[..., ::-1].copy())[0]:
            if s >= self.least:
                cx, cy, t = (x + 1) / 2, (1 - y) / 2, h / 2
                side = "enemy" if team == self.m.ENEMY else "friend"
                out.append(
                    Sign(
                        (cx - 0.5) * self.view,
                        (cx - 0.15 * t, cy - t * 0.3, cx + 0.15 * t, cy + t * 0.7),
                        side,
                        s,
                    )
                )
        return out


WAYS = {"bar": Bar, "mark": Mark, "body": Body, "people": People}


def place(p) -> Path:
    return Path(p) if Path(p).is_absolute() else DATA / p


def passed(p) -> bool:
    try:
        return (
            bool(p)
            and json.loads(place(p).read_text(encoding="utf-8")).get("pass") is True
        )
    except (OSError, ValueError, AttributeError):
        return False


# -- putting them together --------------------------------------------------------------------------------------------------
class Group:
    """Joins the signs of all ways into enemies that stay known when the camera turns. No pictures here, so it is easy to test.

    Believed: seen in the picture on two looks within a second, or by two different ways. A mark on the ground alone must stay longer
    (fire looks like it) and is forgotten sooner: the game shows it all the time while the enemy is there."""

    NEAR = 14.0  # two things in the picture closer than this are one
    ROUGH = 30.0  # a mark on the ground only says roughly where
    AGAIN_S, BEHIND_S, GONE_S, MARK_S, MARK_LOOKS = 1.0, 6.0, 1.5, 1.0, 4

    def __init__(self, view=80.0):
        self.view, self.known, self.maybe = view, [], []

    def _same(self, foe: Foe, way, s: Sign) -> bool:
        return foe.side == s.side and abs(turn(foe.way - way)) <= (
            self.NEAR if s.box and foe.box else self.ROUGH
        )

    def look(self, t: float, cam: float, signs: dict, trusted=()) -> list:
        """``signs``: way of finding -> [Sign]."""
        used = {}
        rows = [(by, s) for by, some in signs.items() for s in some]
        rows.sort(
            key=lambda r: (r[1].box is None, -r[1].sure)
        )  # those in the picture first: they are exact
        for by, s in rows:
            way = (cam + s.way) % 360
            pool = [
                f
                for f in self.known + self.maybe
                if by not in used.get(id(f), ()) and self._same(f, way, s)
            ]
            foe = min(
                pool,
                key=lambda f: (f not in self.known, abs(turn(f.way - way))),
                default=None,
            )
            if foe is None:
                foe = Foe(way, t, t, side=s.side)
                self.maybe.append(foe)
            foe.looks += foe.t < t or foe.since == t
            twice = len(set(foe.by) | {by}) > 1 or (
                foe.t < t
                if s.box
                else foe.looks >= self.MARK_LOOKS and t - foe.since >= self.MARK_S
            )
            exact = s.box is not None or foe.box is None
            if exact:
                foe.way, foe.box = way, s.box or foe.box
            foe.t, foe.by[by], foe.sure = (
                t,
                t,
                max(s.sure, foe.sure if foe.t == t else 0),
            )
            foe.trusted |= by in trusted
            used.setdefault(id(foe), set()).add(by)
            if twice and foe in self.maybe:
                self.maybe.remove(foe)
                self.known.append(foe)
        for f in self.known:  # it left the picture, or the camera turned away: it is no longer at that place in the picture
            if f.t < t:
                f.box = None
        self.maybe = [f for f in self.maybe if t - f.t <= self.AGAIN_S]
        short = lambda f: self._in_view(f, cam) or set(f.by) == {"mark"}  # noqa: E731
        self.known = [
            f
            for f in self.known
            if t - f.t <= (self.GONE_S if short(f) else self.BEHIND_S)
        ]
        return self.known

    def _in_view(self, f, cam) -> bool:
        return abs(turn(f.way - cam)) < self.view / 2 - 5


class Foes:
    def __init__(self, game: str, ways=None, trust=None):
        """``trust``: only for tests; otherwise the passed files decide."""
        f = (
            Path(game)
            if str(game).endswith(".json")
            else HERE / "games" / f"{game}.json"
        )
        self.game = json.loads(f.read_text(encoding="utf-8"))
        self.view = self.game["view"]
        self.group, self.ways, self.why_not, self.ms = Group(self.view), {}, {}, {}
        self.every, self.n = {}, 0
        for name, d in self.game["ways"].items():
            if ways is not None and name not in ways:
                continue
            try:
                self.ways[name] = WAYS[d["kind"]](self.view, **d.get("settings", {}))
                self.every[name] = max(1, d.get("every", 1))
            except (
                Exception
            ) as e:  # weights not there, no torch: the others go on without it
                self.why_not[name] = f"{type(e).__name__}: {str(e)[:90]}"
        self.trusted = {n for n in self.ways if (n in trust if trust is not None else passed(self.game["ways"][n].get("passed")))}  # fmt: skip
        self.judge = tool("attack_warning/judge.py").Judge()
        self.alarm = None

    def signs(self, bgr) -> dict:
        out = {}
        for name, w in self.ways.items():
            if self.n % self.every[name]:
                continue
            a = time.perf_counter()
            try:
                out[name] = w.look(bgr)
            except Exception as e:
                self.why_not[name] = f"{type(e).__name__}: {str(e)[:90]}"
            self.ms[name] = round(1000 * (time.perf_counter() - a), 1)
        self.n += 1
        return out

    def look(self, t, bgr, cam, health=None, walking=True) -> list:
        s = self.signs(bgr)
        known = self.group.look(t, cam, s, self.trusted)
        sure = {n: v for n, v in s.items() if n in self.trusted}
        seen = [q.way for v in sure.values() for q in v if q.box and q.side == "enemy"]
        away = [q.way for v in sure.values() for q in v if not q.box]
        S = tool("attack_warning/judge.py").Signs
        self.alarm = self.judge.look(
            S(t, health, seen, min(away, key=abs, default=None), walking=walking)
        )
        return known

    def near(self, t, hints=False) -> list:
        """Enemies that may be acted on; with ``hints`` also those only seen by ways that have not passed in this game."""
        return [
            f for f in self.group.known if f.side == "enemy" and (hints or f.trusted)
        ]

    def friends(self) -> list:
        return [f for f in self.group.known if f.side == "friend"]

    def enemies(self, t, cam) -> list:
        """As survival.Enemy wants it: (degrees from straight ahead, kind, sure). The kind needs the level reader: unknown until then."""
        return [(turn(f.way - cam), "unknown", f.sure) for f in self.near(t)]


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    if len(a) < 2 or a[0] not in ("list", "look"):
        print(__doc__)
        return 2
    f = Foes(a[1])
    if a[0] == "list":
        for n, d in f.game["ways"].items():
            state = (
                "not ready: " + f.why_not[n]
                if n in f.why_not
                else "counts"
                if n in f.trusted
                else "hint only, no pass in this game"
            )
            print(json.dumps({"way": n, "from": d["from"], "state": state}))
        return 0
    import cv2

    for p in a[2:]:
        im = cv2.imread(p)
        if im is None:
            print(json.dumps({"picture": p, "error": "cannot be read"}))
            continue
        f.n = 0
        print(json.dumps({"picture": Path(p).name, **{n: [[round(s.way), s.side, round(s.sure, 2)] for s in v] for n, v in f.signs(im).items()}, "ms": f.ms}))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
