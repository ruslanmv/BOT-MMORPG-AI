"""Survival mode in the walking explorer: turns the game picture into what ``survival.py`` judges, and carries out its answer.

Without ``--fight`` it only watches: ``survival.jsonl`` in the run's folder says what it would have done. Fighting needs the
switch, the enemy-bar check and 50 reviewed encounters (docs/genshin-survival-mode.md).
An attack requires the walking screen and one small enemy on the current observation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parent / "enemy_eyes"),
    str(HERE.parent / "attack_warning"),
    str(HERE.parent / "combat"),
    str(HERE.parent / "outdoor_map"),
]
import healthbar  # noqa: E402
import survival as sv  # noqa: E402
from camera import VIEW, counts  # noqa: E402

# a bar already hit gets short: looked for only in a fight that is going on
SHORT = healthbar.Bar(short=0.008, wide=1.2)

SMALL_BAR = (
    60 / 1280
)  # a level-3 hilichurl's bar is 50 of 1280 pixels wide (measured 2026-12-27); wider: not surely small
HEAL_BELOW = 0.7  # first night, 2026-12-28: at 0.5 she walked whole runs with 54 to 60 %, one hit away from trouble
HEAL_TO_FIGHT = 0.85  # a fight needs 0.8 at least: live, 2026-12-28, she started five runs at 0.76, too weak to fight, too well to heal
HURRY_BELOW = 0.5  # above it one try a minute is enough
LEVEL_S = 6.0  # a level read longer ago than this may belong to somebody else
CHECKED = HERE.parents[1] / ".dev-data" / "enemy_eyes" / "bars_checked.json"
MOST_NOTHING = 2  # fights it wanted with nobody there; set 2026-12-27, before any real meeting was judged
REVIEWS = CHECKED.with_name("meeting_reviews.jsonl")


def bars_checked(path=CHECKED) -> bool:
    try:
        return json.loads(Path(path).read_text())["pass"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


MEETINGS, PROPOSED = (
    50,
    10,
)  # reviews needed, and how many of them must hold a proposed fight


def fought_nothing() -> int:
    """How often it wanted to fight although a person saw no enemy at all (meeting_review/review.py keeps these apart)."""
    f = REVIEWS.with_name("meeting_reviews_other.jsonl")
    rows = (
        [
            json.loads(x)
            for x in f.read_text(encoding="utf-8-sig").splitlines()
            if x.strip()
        ]
        if f.exists()
        else []
    )
    return sum(r["would_fight"] is not False and r["enemy"] == "none" for r in rows)


OWNER_OK = CHECKED.with_name("owner_fight_ok.json")


def owner_ok(path=None) -> bool:
    """The owner's own decision to fight before the checks have passed ("unblock the explorer's fighting, accept what we have
    and test on real", 2026-12-28). A file with his words and the date, written by the PC session on his word; the checks
    themselves stay as they are and their results are not changed. Delete the file to go back to the checks."""
    try:
        d = json.loads(Path(path or OWNER_OK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        d.get("by") == "owner"
        and bool(str(d.get("words", "")).strip())
        and bool(d.get("date"))
    )


def meetings_checked() -> bool:
    """Local human reviews only. A mode change alone is not evidence of an enemy, and 50 meetings without one proposed fight
    say nothing about its choice of fights."""
    seen, proposed = set(), 0
    try:
        with REVIEWS.open(encoding="utf-8-sig") as reviews:
            for line in reviews:
                row = json.loads(line)
                key = row["meeting"]
                if not isinstance(key, str) or not key.strip() or key.strip() in seen:
                    return False
                if row["only_watching"] is not True or not isinstance(
                    row["would_fight"], bool
                ):
                    return False
                if row["enemy"] not in ("single_small", "strong_or_group"):
                    return False
                if row["would_fight"] and row["enemy"] != "single_small":
                    return False
                seen.add(key.strip())
                proposed += row["would_fight"]
        if fought_nothing() > MOST_NOTHING:
            return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return len(seen) >= MEETINGS and proposed >= PROPOSED


class Live:
    def __init__(
        self,
        out,
        look_ahead,
        health,
        normal,
        fight=False,
        checked=None,
        healer=None,
        memory=None,
        reader=None,
        mine=0,
        t0=0.0,
        limits=None,
        weaker_by=10,
    ):
        """``look_ahead(crop, way) -> (road, water)``, ``health(full)``, ``normal(full) -> 0..1``."""
        self.look_ahead, self.health, self.normal = look_ahead, health, normal
        checks = (bars_checked() if checked is None else checked) and meetings_checked()
        self.owner_decided = bool(fight and not checks and owner_ok())
        self.fighting = bool(fight and (checks or self.owner_decided))
        self.heal_below = HEAL_TO_FIGHT if self.fighting else HEAL_BELOW
        self.healer, self.log = healer, Path(out) / "survival.jsonl"
        # The level read over the bar decides small or strong when there is a reader (2026-12-28: a near enemy's bar is long,
        # so judged by its length even a slime was "unknown" and no fight started). small: 10 levels or more below the fighter.
        self.reader, self.mine, self.weaker_by = reader, mine, weaker_by
        self.t0, self.bar_at, self.met_at = t0, -1e9, -1e9  # t0: what the reader's clock said when this run's time was 0
        self.mem = sv.Memory(memory)
        self.count = {
            "fights": 0,
            "won": 0,
            "left": 0,
            "no contact": 0,
            "gone": 0,
            "heals": 0,
            "clicks": 0,
            "would_fight": 0,
            "meetings": 0,
        }
        self.last_heal, self.no_help, self.walls = -1e9, 0, []
        # while only watching, the judge still sees both switches as on: the log shows what it WOULD do
        self.limits = sv.Limits(**{"most_enemies": 1} | (limits or {}) | {"fight_allowed": True, "eyes_passed": True})
        self.fresh()

    def pause(self):
        """A missing HUD breaks the sequence of clear looks, even during a fight."""
        self.good = self.mind.good_looks = 0

    def fresh(self) -> None:
        self.widest, self.tried, self.turned = 0.0, 0, 0  # of this fight: longest bar, clicks, looks round for it
        self.began = (0.0, None)
        self.mind, self.before, self.good = (
            sv.Survival(self.limits, self.mem),
            sv.EXPLORE,
            0,
        )
        self.quiet_since = self.bit_at = -1e9
        self.last_bar = 0.0

    def seen(self, full, crop, now, cam, place_known=True) -> sv.Seen:
        foes, bars = [], healthbar.find(full)
        if not bars and self.before == sv.FIGHT and self.mind.touched:
            bars = healthbar.find(full, SHORT)
        lvl, self.bars = None, bars
        if bars:  # levels of an earlier meeting say nothing about this enemy
            if now - self.bar_at > 1.0:
                self.met_at = now
            self.bar_at = now
        if self.reader is not None and self.mine and bars:
            self.reader.look(now + self.t0, full, bars)
            lvl = self.reader.level(now + self.t0, self.t0 + max(self.met_at, now - LEVEL_S))
        for x0, _, x1, _ in bars:
            if lvl is not None:
                kind = (
                    "small"
                    if lvl <= self.mine - self.weaker_by
                    else "strong"
                    if lvl > self.mine - 5
                    else "unknown"
                )
                sure = 0.9
            else:
                small = x1 - x0 <= SMALL_BAR
                kind, sure = ("small", 0.9) if small else ("unknown", 0.5)
            foes.append(sv.Enemy(((x0 + x1) / 2 - 0.5) * VIEW, 10.0, kind, sure))
        dry = {w: self.look_ahead(crop, w)[1] for w in range(0, 360, 45)}
        rel = {w: round((w - cam + 180) % 360 - 180) for w in dry}
        ways = [
            rel[w] for w, water in dry.items() if water <= 0.2 and not self._wall(w)
        ]
        ok = self.normal(full) >= 0.55
        self.good = 2 if ok else self.good - 1
        return sv.Seen(
            now,
            self.health(full),
            foes,
            ok,
            place_known,
            ways,
            sum(v > 0.2 for v in dry.values()) >= 3,
        )

    def _wall(self, way) -> bool:
        return any(abs((way - w + 180) % 360 - 180) < 23 for w in self.walls)

    def judge(self, full, crop, now, cam, place_known=True, walls=()) -> tuple:
        self.walls = list(walls)
        s = self.seen(full, crop, now, cam, place_known)
        if self.before == sv.FIGHT and s.enemies:
            bar = max(x1 - x0 for x0, _, x1, _ in self.bars)
            self.widest = max(self.widest, bar)
            # it only grows while she comes closer; shorter means it lost health
            self.mind.touched |= self.tried > 0 and bar < 0.8 * self.widest
            self.mind.nearly_empty = self.mind.touched and bar < 0.45 * self.widest
            if bar < 0.95 * self.last_bar and self.tried:
                self.bit_at = now
            self.last_bar = bar
        mode = self.mind.decide(s)
        if mode == sv.FIGHT and self.before != sv.FIGHT:
            self.widest, self.tried, self.turned = 0.0, 0, 0
            self.mind.touched = self.mind.nearly_empty = False
            self.last_bar, self.bit_at = 0.0, -1e9
            self.began = (now, s.health)
        if mode != self.before:
            self.count["meetings"] += self.before == sv.EXPLORE
            self.count["would_fight" if not self.fighting else "fights"] += (
                mode == sv.FIGHT
            )
            if self.before == sv.FIGHT:
                self.count[self.mind.last_fight] += 1
            row = {"t": round(now, 1), "from": self.before, "to": mode, "why": self.mind.why, "health": s.health, "bars": len(s.enemies),
                   "only_watching": not self.fighting}  # fmt: skip
            if self.before == sv.FIGHT:  # what fight_school/compare.py needs
                since, had = self.began
                row["fight"] = {
                    "end": self.mind.last_fight,
                    "seconds": round(now - since, 1),
                    "health_start": had,
                    "lost": None
                    if None in (had, s.health)
                    else round(max(0.0, had - s.health), 3),
                    "clicks": self.tried,
                }
            with self.log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        self.before = mode
        if s.enemies:
            self.quiet_since = now
        return mode, s

    def act(self, mode, s, cam, send, sleep, keys_for, guard) -> str:
        """One short act for look, fight and escape. Returns why the run must stop, or nothing."""
        if mode == sv.STOP:
            send("drive", keys=[], seconds=0.1)
            return f"survival mode: {self.mind.why}"
        if mode == sv.LOOK:
            send("drive", keys=[], seconds=0.1)
            sleep(0.2)
        elif mode == sv.FIGHT:
            send("drive", keys=[], seconds=0.1)
            # The decision can stay in FIGHT briefly after a target disappears.
            # A previous picture cannot authorize another click.
            if s.walking and len(s.enemies) == 1 and s.enemies[0].kind == "small":
                r = self._close_in(s, cam, send, keys_for, guard)
                if not r.get("ok"):
                    return f"the helper refused: {r.get('error')}"
                if r.get(
                    "let_go"
                ):  # no click; ending the run would leave the character standing next to the enemy
                    return ""  # the next look decides: get away, or hit from here
                r = send(
                    "click",
                    x=640,
                    y=400,
                    image_width=1280,
                    why="explore: attack the enemy (left click)",
                )
                if not r.get("ok"):
                    return f"the helper refused: {r.get('error')}"
                self.count["clicks"] += 1
                self.tried += 1
                self.turned = 0
            elif s.walking and not s.enemies and self.tried and self.turned < 3:
                # close by she runs past it, and then it hits her from behind: look round instead of standing there
                self.turned += 1
                r = send(
                    "mouse",
                    dx=counts(120),
                    dy=0,
                    why="explore: where did the enemy go?",
                )
                if not r.get("ok"):
                    return f"the helper refused: {r.get('error')}"
            sleep(0.35)
        elif mode == sv.ESCAPE:
            out = sv.way_out(s)
            if out is None:
                send("drive", keys=[], seconds=0.1)
                return "survival mode: no free way out"
            way = round((cam + out) / 45) * 45 % 360
            send(
                "hold",
                keys=keys_for(way, cam),
                seconds=1.5,
                why=f"explore: get away ({way} degrees)",
                watch=guard(way),
            )
        return ""

    def untouched(self) -> bool:
        """Nobody has lost anything in this fight so far."""
        return not self.mind.touched and self.mind.last_loss < self.mind.since

    def _close_in(self, s, cam, send, keys_for, guard) -> dict:
        """Turn towards the bar and step closer. Measured live by the PC session (2026-12-27): from afar a slime behind a rock was attacked
        7 times and never beaten; with the turn and the step 6 of 6 fights were won. One mouse count is about one of 1280 pixels."""
        if not s.enemies:
            return {"ok": True}
        side = min((e.bearing for e in s.enemies), key=abs)
        if abs(side) > 5:
            r = send(
                "mouse",
                dx=counts(side),
                dy=0,
                why="explore: turn towards the enemy",
            )
            if not r.get("ok"):
                return r
        if self.mind.last_loss > max(self.mind.since, s.t - 2.5):
            return {"ok": True}  # it just hit her, so it is within reach: a step would lead past it
        if s.t - self.bit_at < 2.5:
            return {"ok": True}  # her hits land: the same
        if not any(
            abs(w - side) <= 30 for w in s.ways_out
        ):  # water or a wall there: hit from here
            return {"ok": True}
        way = round((cam + side) / 45) * 45 % 360
        return send(
            "hold",
            keys="w",
            # two clicks and nothing was hit: still far away, so walk instead of hitting the air (live, 2026-12-28: 8 clicks, no contact)
            seconds=1.0 if self.tried >= 2 and self.untouched() else 0.5,
            why="explore: a step towards the enemy",
            watch=guard(way),
        )

    def may_heal(self, hp, now, frame=None) -> bool:
        """Only in peace: no bar for 5 seconds and nothing lost for 5 seconds."""
        calm = min(now - self.quiet_since, now - self.mind.last_loss) > 5.0
        if (
            not self.healer
            or not calm
            or now - self.last_heal
            <= (20 if hp is not None and hp < HURRY_BELOW else 60)
        ):
            return False
        if hp is None or not self.limits.stop_health <= hp < self.heal_below:
            return False
        if frame is None:
            return self.good == 2
        # A fresh loss between two sub-50% readings also breaks the peace.
        if self.mind.raw and hp < self.mind.raw[-1] - self.limits.hit:
            return False
        return self.normal(frame) >= 0.55 and not healthbar.find(frame)

    def _attacked(self, sleep, full_now, wait) -> bool:
        """Waits, and looks four times a second meanwhile. True: an enemy's bar came up, or this character lost health on two looks in a
        row. Every character has a bar of its own, so only readings of the same wait are compared."""
        best, low = None, 0
        for _ in range(max(1, round(wait / 0.25))):
            sleep(0.25)
            frame = full_now()
            if self.normal(frame) < 0.55:  # the big move hides the screen
                continue
            if healthbar.find(frame):
                return True
            h = self.health(frame)
            if h is None:
                continue
            low = low + 1 if best is not None and h < best - self.limits.hit else 0
            if low >= 2:
                return True
            best = h if best is None else max(best, h)
        return False

    def _no_bar(self, sleep, full_now, looks: int = 4) -> bool:
        for _ in range(looks):
            if self.health(full_now()) is not None:
                return False
            sleep(0.25)
        return True

    def heal(self, send, sleep, full_now, now, back: int = 1):
        """The healer's skill and burst, then back. Measured by the PC session 2026-12-27: 34% -> 75% health (one time)."""
        send("drive", keys=[], seconds=0.1)
        # Confirm with a fresh frame before switching characters. A single
        # misread under the digits must not spend a heal.
        frame = full_now()
        old = self.health(frame)
        if not self.may_heal(old, now, frame):
            self.quiet_since = now
            return None
        for name, wait in (
            (str(self.healer), 1.2),
            ("e", 1.0),
            ("q", 3.0),
            (str(back), 1.5),
        ):
            send("key", name=name, why="explore: heal with the team's healer")
            if self._attacked(
                sleep, full_now, wait
            ):  # never stand there and be hit (owner, 2026-12-27)
                if name != str(back):
                    send(
                        "key",
                        name=str(back),
                        why="explore: attacked while healing, back to the walker",
                    )
                    sleep(
                        1.1
                    )  # the game takes no second switch within about a second: once more, for nothing if she is back
                    send(
                        "key",
                        name=str(back),
                        why="explore: attacked while healing, back to the walker (again)",
                    )
                    sleep(0.5)
                self.quiet_since, self.last_heal = (
                    now,
                    now - 12.0,
                )  # once it is calm again it may try again soon
                self.count["heals_stopped"] = self.count.get("heals_stopped", 0) + 1
                self.fresh()
                self.quiet_since = now
                return None
            if name == str(self.healer) and self._no_bar(sleep, full_now):
                # No health bar after calling the healer: most likely that one has fallen and the game asks whether to use a revival item
                # (first night, 2026-12-28). Not one more key into that window, also no Escape: the run ends by itself, without a bar.
                self.healer, self.last_heal = None, now
                self.count["healer_down"] = 1
                self.fresh()
                return None
        new = self.health(full_now())
        self.last_heal = now
        self.count["heals"] += 1
        self.no_help = (
            self.no_help + 1 if new is None or old is None or new < old + 0.03 else 0
        )
        if self.no_help >= 2:  # wrong slot, or fainted: do not press on and on
            self.healer = None
        self.fresh()
        return new
