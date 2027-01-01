"""One mind for staying alive: it looks, decides ONE short action, and looks again. Exploring, fighting, healing and getting away all ask here.

The owner's policy (2026-12-29), the only place where its numbers stand:
    more than 40 % health   face the enemy and fight
    40 % down to 10 %       heal and shield first, then go on fighting
    less than 10 %          get away and recover
    afterwards              fight on or explore on
Being attacked is no reason to run, and a mission never ends quietly while she is attacked.

    s = Supervisor()
    act = s.step(Obs(...))      # Act("explore"): the explorer may play. Anything else: do exactly this, then look again
No keys and no pictures: engine.py brings them. Safety stops (a refused key, a frozen picture, an unknown screen) stand apart from the fight
decisions, in ``_interlock``, and always come first. States and diagram: docs/unified-survival-engine.md.
"""

from __future__ import annotations

import math
import sys
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), *(str(HERE.parent / d) for d in ("combat", "outdoor_map", "attack_warning"))]  # fmt: skip
import team as tm  # noqa: E402
from camera import Turner, signed  # noqa: E402
from focus import Focus  # noqa: E402
from judge import sidestep  # noqa: E402

HEAL_AT, FLEE_BELOW = 0.40, 0.10  # the owner's policy
ENOUGH = 0.60  # healing goes on to here while something is ready; it is not waited for in a fight
IN_PEACE = 0.70  # nobody near: heal below this, as the explorer has done since 2026-12-28
URGENT = 0.25  # below this the healing comes before the shield
HIT = 0.025  # a smaller drop is only an unsteady reading

STATES = ("EXPLORE", "DETECT_THREAT", "FACE_ENEMY", "ENGAGE", "SHIELD", "HEAL", "RETREAT", "VERIFY_SAFE", "RECOVER", "RESUME", "HUMAN_TAKEOVER")  # fmt: skip
EXPLORE, DETECT, FACE, ENGAGE, SHIELD, HEAL, RETREAT, VERIFY, RECOVER, RESUME, TAKEOVER = STATES  # fmt: skip


@dataclass
class Obs:
    """One look."""

    t: float
    fresh: bool = True  # False: the same picture as before, the capture hangs
    on_foot: bool = True  # False: climbing, swimming, or another screen
    health: Optional[float] = None  # of the one in front
    screen: tm.Screen = field(default_factory=tm.Screen)
    boxes: list = field(default_factory=list)  # healthbar.find
    short: list = field(default_factory=list)  # the same with a lower limit for the length
    arrows: List[float] = field(default_factory=list)  # red_arrows.arrows: degrees from straight ahead
    heading: Optional[float] = None  # of the camera
    seen_heading: Optional[float] = None  # as this picture alone shows it, without believing that ordered turns happened
    pos: Optional[tuple] = None  # on the small map; None: not known
    ways: List[int] = field(default_factory=list)  # free ways, degrees from straight ahead
    can_teleport: bool = False
    refused: str = ""  # the helper refused the last key


@dataclass
class Act:
    do: str  # explore, wait, turn, go, dash, hit, skill, burst, switch, climb_down, teleport, takeover
    value: object = None
    why: str = ""
    turn: float = 0.0  # with "go": turn the camera meanwhile


class Supervisor:
    NEAR_BAR = 0.045  # a bar this long (share of the picture) is an enemy close by
    THREAT_S, CALM_S, LOOK_ROUND = 4.0, 5.0, 5
    USELESS = 8  # hits that took nothing: another way
    IGNORE_S = 45.0

    def __init__(self, team=None, teleport_s=6.0, focus=None):
        self.team, self.teleport_s = tm.Team(team), teleport_s
        self.new_focus = focus or (lambda: Focus(50 / 1280))
        self.turner = Turner()
        self.state, self.why, self.since = EXPLORE, "nothing seen", 0.0
        self.log: List[dict] = []
        self.count = {"threats": 0, "won": 0, "gone_unconfirmed": 0, "unreachable": 0, "retreats": 0, "teleports": 0, "takeovers": 0, "walls": 0, "look_rounds": 0}  # fmt: skip
        self.hp, self.lowest = None, 1.0
        self.tracking = dict(corrected=0, short=0, approach=0, strikes=0, lost=0)
        self.health_samples = 0
        self.team_up = dict.fromkeys(self.team.roles)
        self.patient_blind = None
        self.patient = None  # keep the intended recipient through helper switches
        self.raw = deque(maxlen=2)
        self.hurt_at = self.sign_at = self.seen_at = self.ignore_until = -math.inf  # fmt: skip
        self.frozen = self.blank = self.blind = self.hanging = None
        self.looks = {"arrow": deque(maxlen=3), "bar": deque(maxlen=3)}
        self.failed: List[tuple] = []  # (place, compass way, when) of steps that led nowhere
        self.step_from, self.going = None, None
        self.safe_place, self.was_fall = None, False
        self.reset_fight()

    # --- bookkeeping --------------------------------------------------------------------------------------------------------------
    @property
    def active(self) -> bool:
        """Something is going on: the mission must not end now."""
        return self.state not in (EXPLORE, TAKEOVER)

    def reset_fight(self) -> None:
        self.search_since = self.leaving_since = None
        self.exit_bar = None
        self.focus = self.new_focus()
        self.struck = {}  # target ID -> last strike while it was visible
        self.useless = self.rounds = self.turned = self.jumps = 0
        self.life, self.beaten, self.fled_at, self.swapped = None, False, None, False
        self.side_until, self.flank = -math.inf, 90
        self.instead, self.instead_until = None, -math.inf
        self.met = False  # an enemy or its arrow was really seen, so a loss of health was no fall
        self.hits, self.hardest = 0, 0.0  # the biggest loss at once in this fight

    def go_to(self, state, why, t) -> None:
        if state != self.state:
            self.log.append({"t": round(t, 1), "from": self.state, "to": state, "why": why, "health": self.hp, "front": self.team.active})  # fmt: skip
            self.since = t
        self.state, self.why = state, why

    def _see(self, o: Obs) -> None:
        self.team.see(o.t, o.screen, o.health)
        if o.screen.active is not None:
            for slot, member in o.screen.members.items():
                if slot != o.screen.active:
                    # An isolated grey portrait is inconclusive until confirmed.
                    if member.up is True or self.team.up.get(slot) is False:
                        self.team_up[slot] = member.up
            if o.health is not None:
                self.team_up[o.screen.active] = o.health > 0
        if self.patient is not None and self.team.observed_health(self.patient) is None:
            if self.patient_blind is None:
                self.patient_blind = o.t
        else:
            self.patient_blind = None
        if self.raw and self.raw[-1][1] != self.team.active:
            self.raw.clear()  # another character: the readings do not compare
        if o.health is not None:
            self.health_samples += 1
            self.raw.append((o.health, self.team.active))
            # two looks must agree before health counts as lower; more health is believed at once
            steady = max(h for h, _ in self.raw)
            if self.hp is not None and self.hp_of == self.team.active and steady < self.hp - HIT:  # fmt: skip
                self.hurt_at = o.t
                self.hardest = max(self.hardest, min(0.35, self.hp - steady))
            self.hp, self.hp_of = steady, self.team.active
            self.lowest = min(self.lowest, steady)
            self.blind = None
        elif o.on_foot:
            self.blind = o.t if self.blind is None else self.blind
        self.met = self.met or (self.active and bool(o.boxes or o.arrows))
        ignoring = o.t < self.ignore_until
        # A distant bar cannot both block quiet healing and fail the threat test.
        protect = self._weak(HEAL_AT) or bool(self.team.grey) or self.team.count["fell"]
        least = 0.0 if protect or self.state in (VERIFY, RECOVER) else self.NEAR_BAR
        near = [b for b in o.boxes if b[2] - b[0] >= least]
        self.looks["arrow"].append(bool(o.arrows))
        self.looks["bar"].append(bool(near) and (not ignoring or bool(protect)))
        if any(sum(q) >= 2 for q in self.looks.values()):
            self.sign_at = o.t
        # who is seen: also far bars, once something is going on
        known = set(self.focus.foes)
        life = {k: (f.life, f.seen) for k, f in self.focus.foes.items()}
        if self.active and not self.focus.foes and o.t - self.hurt_at < 1.0:
            self.focus.weak_until = o.t + 12.0  # somebody hits her and no bar is long enough: believe the short ones too
        self.focus.now = o.t
        # Focus already subtracted the ordered turn. Undo the part the
        # independent minimap reading says did not happen, before matching.
        heading = o.heading if o.seen_heading is None else o.seen_heading
        requested = self.turner.asked
        missing = self.turner.check(heading)
        self.missing = missing if missing is not None and abs(missing) > 15 else None
        if (
            self.active
            and o.seen_heading is not None
            and requested
            and missing is not None
        ):
            want, before = requested
            actual = signed(o.seen_heading - before)
            error = want - actual
            target = self.focus.foes.get(self.focus.target)
            if (
                target
                and 0 < o.t - target.seen <= 1
                and abs(error) >= 8
                and -5 <= actual * math.copysign(1, want) <= abs(want) + 25
            ):
                self.focus.turned(-error)
                self.tracking["corrected"] += 1
        bars = o.boxes or self.focus.near(o.short)
        if self.active and o.boxes and o.short:
            extra = self.focus.continue_target(o.t, o.boxes, o.short)
            if extra is not None:
                bars = [*o.boxes, extra]
                self.tracking["short"] += 1
        if not bars and not self.focus.foes and self.leaving_since is not None:
            bars = self._pursuer(o)
        prior_target = self.focus.target
        self.focus.see(o.t, bars)
        if (
            self.active
            and prior_target is not None
            and prior_target not in self.focus.foes
        ):
            self.tracking["lost"] += 1
        for k in known - set(self.focus.foes):
            # its bar had run nearly empty under our hits, then it went: only this counts as beaten
            last = self.struck.pop(k, -math.inf)
            if life[k][0] <= 0.35 and 0 <= life[k][1] - last < 3.0:
                self.beaten = True
        if self.focus.foes:
            self.seen_at = o.t
        t = self.focus.foes.get(self.focus.target)
        now_life = None if t is None else (t.id, round(t.life, 1))
        if now_life is not None and now_life != self.life:
            self.useless = self.rounds = 0
        self.life = now_life or self.life
        self._did_it_move(o)

    def _pursuer(self, o):
        """Only trust a short bar twice in the direction we just checked."""
        if self.last_exit_look <= self.leaving_since or o.t - self.last_exit_look > 1.5:
            return []
        if o.arrows or not o.short:
            return []
        bar = min(o.short, key=lambda b: abs(b[0] + b[2] - 1))
        if abs((bar[0] + bar[2]) / 2 - 0.5) > 0.1:
            return []
        prior = self.exit_bar
        self.exit_bar = o.t, bar
        if prior is None:
            return []
        when, prev = prior
        if (
            0 < o.t - when <= 0.6
            and abs(bar[0] - prev[0]) < 0.04
            and abs(bar[1] - prev[1]) < 0.04
        ):
            # Give Focus both real sightings so near() can follow this bar
            # without accepting unrelated red spots elsewhere in the image.
            self.focus.see(when, [prev])
            return [bar]
        return []

    def _did_it_move(self, o) -> None:
        if self.step_from is None:
            return
        at, way, since = self.step_from
        if o.t - since < 1.0:
            return
        self.step_from = None
        if o.pos is not None and math.dist(o.pos, at) < 0.4:  # walking is 2 a second
            self.failed = self.failed[-40:] + [(at, way, o.t)]
            self.count["walls"] += 1
            self.going = None

    def ways(self, o) -> List[int]:
        """Free ways, without those that led nowhere from here."""
        if o.heading is None or o.pos is None:
            return list(o.ways)
        shut = [w for p, w, _ in self.failed if math.dist(p, o.pos) < 5.0]
        return [w for w in o.ways if all(abs(signed(o.heading + w - s)) > 30 for s in shut)]  # fmt: skip

    def threatened(self, t, seconds=None) -> bool:
        return t - max(self.hurt_at, self.sign_at) < (seconds or self.THREAT_S)

    # --- actions ------------------------------------------------------------------------------------------------------------------
    def _go(self, o, way, why, dash=False, turn=0.0, sprint=False) -> Act:
        if o.pos is not None and o.heading is not None:
            compass = (o.heading + way) % 360
            if self.step_from is None or abs(signed(compass - self.step_from[1])) > 25:
                self.step_from = (tuple(o.pos), compass, o.t)
            self.going = compass
        return Act("dash" if dash else "sprint" if sprint else "go", way, why, turn)

    def _past(self, o, why, turn=0.0) -> Act:
        """Keep moving past the enemy while something else is waited for: standing there is being hit."""
        side = min((f.bearing for f in self.focus.foes.values()), key=abs, default=None)
        side = min(o.arrows, key=abs) if side is None and o.arrows else side
        free = self.ways(o)
        now = None if self.going is None or o.heading is None else signed(self.going - o.heading)  # fmt: skip
        way = sidestep(side, free, now=now)
        if way is None:
            return Act("turn", turn, why) if turn else Act("wait", None, why + "; no free way")  # fmt: skip
        return self._go(o, way, why, turn=turn)

    def _turn(self, degrees, why) -> Act:
        self.focus.turned(degrees)
        return Act("turn", degrees, why)

    def _switch(self, o, slot, why) -> Act:
        self.team.switch(slot, o.t)
        return Act("switch", slot, why)

    def _press(self, o, key, why, target=None, *, attack=False) -> Act:
        self.team.use(key, o.t, target=target, attack=attack)
        return Act("skill" if key == "e" else "burst", None, why)

    def _takeover(self, o, why) -> Act:
        if self.state != TAKEOVER:
            self.count["takeovers"] += 1
        self.go_to(TAKEOVER, why, o.t)
        return Act("takeover", None, why)

    # --- safety stops: apart from every fight decision --------------------------------------------------------------------------------
    def _interlock(self, o) -> Optional[Act]:
        t = o.t
        if self.state == TAKEOVER:
            return Act("takeover", None, self.why)
        if o.refused:
            return self._takeover(o, f"the helper refused: {o.refused}")
        if not o.fresh:
            self.frozen = t if self.frozen is None else self.frozen
            if t - self.frozen > 5.0:
                return self._takeover(o, "the picture is frozen: nothing can be seen")
            return Act("wait", None, "the picture is frozen: keys let go")
        self.frozen = None
        if not o.on_foot and o.health is None and o.screen.active is None:
            # a menu, a revival question, a cut-scene, or the own big move, which hides everything for 2 to 3 seconds: press nothing
            self.blank = t if self.blank is None else self.blank
            if t - self.blank > 6.0:
                return self._takeover(o, "an unknown screen (a menu, a question, a cut-scene): nothing is pressed there")  # fmt: skip
            return Act("wait", None, "an unknown screen")
        self.blank = None
        return None

    # --- the policy -----------------------------------------------------------------------------------------------------------------
    def step(self, o: Obs) -> Act:
        self.team_up = dict.fromkeys(self.team.roles)
        stop = self._interlock(o) if (o.refused or not o.fresh) else None
        if stop:
            return stop
        self._see(o)
        stop = self._interlock(o)
        if stop:
            return stop
        t, danger = o.t, self.threatened(o.t)
        if self.blind is not None and t - self.blind > 1.0:
            if t - self.blind > 6.0:
                return self._takeover(o, "her health cannot be read")
            if danger or self.active:
                self.go_to(DETECT if self.state == EXPLORE else self.state, "her health cannot be read", t)  # fmt: skip
                return self._past(o, "her health cannot be read: keep moving, attack nobody")  # fmt: skip
            return Act("wait", None, "her health cannot be read")
        if self.hp is None:
            return Act("wait", None, "no health read yet")
        if not o.on_foot:
            return self._hanging(o, danger)
        self.hanging = None

        # The filter still requires two low readings. Do not start another attack
        # or walk forward while the first one is being checked.
        if o.health is not None and o.health <= HEAL_AT < self.hp:
            return self._past(o, "check the health drop") if danger else Act("wait", None, "check the health drop")

        if self.hp <= HEAL_AT and self.state == ENGAGE:
            self.team.interrupt_attack()

        if self.state in (EXPLORE, RESUME) and not danger:
            if self._weak(HEAL_AT) or self.team.count["fell"]:
                if o.boxes or o.arrows:
                    # Resolve a possible threat before starting a quiet recovery.
                    return Act("wait", None, "check the enemy before recovery")
                self.go_to(RECOVER, "health first", t)
            elif self.team.grey:
                return Act("wait", None, "verify a grey portrait")

        if self.state == EXPLORE and danger:
            self.count["threats"] += 1
            self.reset_fight()
            self.focus.see(t, o.boxes)
            self.met = bool(o.boxes or o.arrows)
            self.safe_place = o.pos
            self.go_to(DETECT, "hurt" if self.hurt_at >= self.sign_at else "an enemy has noticed her or is close", t)  # fmt: skip

        # A low reading in a quiet place needs recovery, not an endless
        # RETREAT -> VERIFY -> RETREAT loop.
        exposed = danger or self.state in (DETECT, FACE, ENGAGE, HEAL, SHIELD)
        if self.hp < FLEE_BELOW and self.state != RETREAT and exposed and not self.team.switching:
            self.count["retreats"] += 1
            self.fled_at, self.swapped, self.jumps = t, False, 0
            self.go_to(RETREAT, f"health below 10 % ({self.hp})", t)
        if self.state == RETREAT:
            return self._retreat(o)
        if self.state == EXPLORE:
            if self._weak(IN_PEACE) and not o.boxes and not o.arrows and self.team.heals(t):
                self.go_to(RECOVER, "nobody near and not healthy", t)
            else:
                if o.pos is not None:
                    self.safe_place = o.pos
                return Act("explore", None, "nothing near")
        if self.state in (VERIFY, RECOVER, RESUME):
            if danger:
                self.turned = 0
                self.go_to(DETECT, "attacked again", t)
            elif self.state == VERIFY:
                return self._verify(o)
            elif self.state == RECOVER:
                return self._recover(o)
            else:
                self.go_to(EXPLORE, "the mission goes on", t)
                return Act("explore", "resume", "the mission goes on")
        return self._fight(o)

    def _who(self, t) -> Optional[int]:
        """The one who fights: Keqing, unless she is not well enough or her hits do nothing."""
        # A heal that is under way reaches whoever is in front: the injured one it was cast for stays or comes there,
        # unless one more hit like the hardest so far could make her fall.
        hurt = self.team.heal_target if self.team.healing else None
        if hurt is not None and self.team.usable(hurt, t, FLEE_BELOW):
            hp = self.hp if hurt == self.team.active else self.team.health.get(hurt)
            if hp is not None and hp >= max(FLEE_BELOW, 1.2 * self.hardest):
                return hurt
        if self.instead is not None and t < self.instead_until and self.team.usable(self.instead, t, FLEE_BELOW):  # fmt: skip
            return self.instead
        # who could fall from one more hit like the hardest so far does not stay in front while a healthier one can fight
        enough = max(HEAL_AT if self._weak(HEAL_AT) else FLEE_BELOW, 1.2 * self.hardest)
        return self.team.fighter(t, least=enough) or self.team.fighter(t, least=FLEE_BELOW)

    def _wounded(self, limit) -> Optional[int]:
        """Protect the fighter and remember an injured helper after switching."""
        team = self.team
        fighter = next((s for s, r in team.roles.items() if "fight" in r.does and team.up.get(s)), None)
        wounded = {}
        for slot in (self.patient, team.active, fighter):
            if slot is None or team.up.get(slot) is False:
                continue
            hp = self.hp if slot == team.active else team.health.get(slot)
            if hp is not None and 0 < hp <= limit:
                wounded[slot] = hp
        return min(wounded, key=wounded.get, default=None)

    def _weak(self, limit) -> bool:
        return (self.hp is not None and self.hp <= limit) or self._wounded(limit) is not None

    def _fight(self, o) -> Act:
        t = o.t
        if self.team.busy():
            return self._past(o, "waits until the change or the skill shows")
        if self._weak(HEAL_AT) or (self.state in (HEAL, SHIELD) and self._weak(ENOUGH)):
            act = self._mend(o, shield=True)
            if act:
                return act
        who = self._who(t)
        if who is not None and who != self.team.active:
            return self._switch(o, who, f"{self.team.roles[who].name} fights")
        if "fight" not in self.team.roles.get(self.team.active, tm.TEAM[1]).does and self.hp < tm.Team.SICK:  # fmt: skip
            best = self._healthiest(t)
            if best is not None:
                return self._switch(o, best, "a weak helper goes back out")
        return self._engage(o)

    def _healthiest(self, t) -> Optional[int]:
        able = [s for s in self.team.roles if s != self.team.active and self.team.usable(s, t, HEAL_AT)]  # fmt: skip
        return max(able, key=lambda s: ("shield" in self.team.roles[s].does, self.team.health[s]), default=None)  # fmt: skip

    def _mend(self, o, shield, state=HEAL) -> Optional[Act]:
        """Shield, then heal, with whatever is ready. None: nothing is ready now, so fight on."""
        t, tm_ = o.t, self.team
        if tm_.healing or self.patient_blind is not None:
            return None
        self.patient = self._wounded(IN_PEACE)
        ready = tm_.heals(t)
        # When a switch to the shielder failed, use the next opportunity
        # for healing instead of spending two switch timeouts on the same slot.
        shielder = tm_.shielder(t)
        urgent = ready and (self.hp < URGENT or tm_.fails.get(shielder, 0))
        if (shield and shielder is not None and not urgent
                and self.threatened(t) and t > tm_.shield_until):
            self.go_to(SHIELD, f"health {self.hp}: the shield first", t)
            if shielder != tm_.active:
                return self._switch(o, shielder, f"{tm_.roles[shielder].name} comes in for the shield")
            return self._press(o, "e", "the shield")
        if ready:
            s, key = ready[0]
            self.go_to(state, f"health {self.hp}: heal", t)
            if s != tm_.active:
                return self._switch(o, s, f"{tm_.roles[s].name} comes in to heal")
            return self._press(o, key, "heal", target=self.patient)
        return None

    def _engage(self, o) -> Act:
        t, f = o.t, self.focus
        if f.foes or o.boxes:
            self.search_since = self.leaving_since = None
        elif self.search_since is not None and (
            self.leaving_since is not None or t - self.search_since >= 12
        ):
            return self._search(o)
        if self.missing and self.turner.fails < 3 and not f.foes and not o.arrows:
            return self._turn(self.missing, "the turn did not happen: again")
        if t < self.side_until:
            free = self.ways(o)
            way = min(free, key=lambda w: abs(signed(w - self.flank)), default=None)
            if way is not None:
                return self._go(o, way, "round it: hits from the front do nothing")
        if self.useless >= self.USELESS:
            self.useless, self.rounds = 0, self.rounds + 1
            quiet = t - self.hurt_at > 8.0 and not o.arrows
            if self.rounds >= 3 and quiet:
                self.count["unreachable"] += 1
                self.ignore_until = t + self.IGNORE_S
                self.sign_at = -math.inf
                self.looks["bar"].clear()
                self.go_to(VERIFY, "it cannot be reached and does not hurt her: left alone", t)  # fmt: skip
                return self._verify(o)
            if self.rounds % 2 == 1:
                self.flank, self.side_until = -self.flank, t + 1.2
            else:  # somebody else: Noelle's heavy sword breaks what Keqing's cannot
                self.instead = next((s for s, r in self.team.roles.items() if "fight" in r.does and s != self.team.active and self.team.usable(s, t, HEAL_AT)), None)  # fmt: skip
                self.instead_until = t + 12.0
        if not f.foes and t > f.weak_until and f.blind <= 0:
            return self._search(o)
        self.turned = 0 if f.foes else self.turned
        if f.foes and t < self.ignore_until and not self.threatened(t):
            f.foes.clear()
        free = self.ways(o)
        hurt = t - self.hurt_at < 1.0
        current = f.foes.get(f.target)
        # When a centered foe is already hitting us, moving past it for
        # several frames loses the target. Dodge first, then strike back.
        # Alternate one approach with strikes. Five consecutive advances
        # after a missed combo could carry us straight past a stationary foe.
        close = self.useless not in (3, 6) or (
            hurt
            and current is not None
            and current.seen == t
            and abs(current.bearing) <= f.AIM
            and not o.arrows
        )
        do, v = f.act(t, hurt, free, self.team.ready(self.team.active, "e", t), self.team.ready(self.team.active, "q", t), close)  # fmt: skip
        if do == "search":
            return self._search(o)
        if do == "turn" and self.turner.fails < 3:
            self.go_to(FACE, "turn to the enemy", t)
            return self._turn(v, "face the enemy")
        self.go_to(ENGAGE, "fight", t)
        target = f.foes.get(f.target)
        if do in ("walk", "dash"):
            if do == "walk" and v == 0:
                self.useless += 1
                # The nearest free compass direction is rarely exactly 0.
                forward = min(free, key=abs, default=None)
                if (
                    target is None
                    or target.seen != t
                    or target.looks < 2
                    or abs(target.bearing) > f.AIM
                    or forward is None
                    or abs(forward) > 23
                    or o.health is None
                    or o.health <= HEAL_AT
                    or t - self.hurt_at < 1
                    or o.arrows
                ):
                    side = min((w for w in free if abs(w) >= 60), key=abs, default=None)
                    if side is None:
                        return Act("wait", None, "no verified approach to target")
                    return self._go(o, side, "move sideways to reacquire the target")
                v = forward
                self.tracking["approach"] += 1
            return self._go(o, v, "back away" if do == "dash" else "a step", dash=do == "dash")  # fmt: skip
        if target is not None and target.seen == t and do in ("hit", "skill", "burst"):
            self.struck[target.id] = t
            self.tracking["strikes"] += 1
        if do in ("skill", "burst"):
            return self._press(o, "e" if do == "skill" else "q", "use it", attack=True)
        self.useless, self.hits = self.useless + 1, self.hits + 1
        return Act("hit", None, "hit")

    def _search(self, o) -> Act:
        """Nobody in the picture: where the red arrow points, else round. Never on the spot while she is being hit, never for ever."""
        t = o.t
        if not self.threatened(t) and t - self.seen_at > 1.5:
            self.go_to(VERIFY, "nobody in sight any more", t)
            self.turned = 0
            return self._verify(o)
        self.go_to(DETECT, "where is the enemy?", t)
        if self.search_since is None:
            self.search_since = t
        if not self.focus.foes and not o.boxes and t - self.search_since >= 12:
            # Keep moving away between frames. A new target cancels this
            # choice; actual calm still requires the normal verification.
            if self.leaving_since is None:
                self.leaving_since = t
                self.last_exit_look = t
                self.log.append({"t": round(t, 1), "search_exit": True})
            if t - self.leaving_since >= 30:
                return self._takeover(o, "cannot clear an unseen threat")
            # Face the source once per six-second leg. Otherwise an enemy
            # following directly behind stays invisible indefinitely.
            if o.arrows and t - self.last_exit_look >= 6.0:
                self.last_exit_look = t
                self.exit_bar = None
                return self._turn(min(o.arrows, key=abs), "check behind while leaving")
            if self.ways(o):
                move = self._run(o, "leave unseen threat")
                if o.heading is not None:
                    self.going = (o.heading + move.value) % 360
                return move
            return Act("wait", None, "no verified exit")
        by = min(o.arrows, key=abs) if o.arrows else 70.0
        self.turned += 1
        # Repeated arrows can keep the search alive while each individual
        # loss is smaller than HIT. Break the turn cycle on a verified way.
        if self.turned % 6 == 0 and self.ways(o):
            if t - self.hurt_at < 3.0:
                return self._past(o, "hit by somebody out of sight: off this spot")
            if (
                self.turned >= 12
                and t - self.seen_at >= 6.0
                and o.arrows
                and self.threatened(t)
                and not self.focus.foes
            ):
                return self._past(o, "still searching: change the viewing angle")
        self.focus.turned(by)
        return self._past(o, "look for the enemy on the move", turn=by) if t - self.hurt_at < 3.0 else Act("turn", by, "look for the enemy")  # fmt: skip

    def _retreat(self, o) -> Act:
        t = o.t
        fled = t - self.fled_at
        if self.team.busy():
            return self._run(o, "get away")
        if not self.threatened(t) and fled > 1.0:
            self.go_to(VERIFY, "nobody follows", t)
            self.turned = 0
            return self._verify(o)
        if self.hp < FLEE_BELOW or not self.swapped:
            best = self._healthiest(t)
            self.swapped = True
            if best is not None:  # she who has hardly any health leaves the field
                return self._switch(o, best, "the weak one goes back, a healthy one runs")
        if self.team.active == self.team.shielder(t) and t > self.team.shield_until:
            return self._press(o, "e", "the shield while running")
        if not self.ways(o):  # rocks all round: standing there is the worst; heal or fight, whatever can be done
            act = self._mend(o, shield=True)
            if act or self.focus.foes or o.arrows:
                self.go_to(RETREAT, "no way out: heal or fight on the spot", t)
                act = act or self._engage(o)
                if self.state != TAKEOVER:
                    self.state = RETREAT
                return act
        alone = self.hp < FLEE_BELOW and self._healthiest(t) is None and t - self.team.changed > 1.5  # nobody can take her place
        if o.can_teleport and self.jumps < 2 and fled > (1.0 if alone else self.teleport_s) * (1 + self.jumps):
            self.jumps += 1
            self.count["teleports"] += 1
            return Act("teleport", None, "running does not help")
        if fled > 15.0 + 6.0 * self.jumps:
            if self.hp >= FLEE_BELOW:
                self.go_to(ENGAGE, "cannot get away: fight on", t)
                return self._fight(o)
            act = self._mend(o, shield=False, state=RETREAT)  # cannot get away: heal while running
            if act:
                return act
            if fled > 40.0:
                return self._takeover(o, "below 10 %, cannot get away and nothing heals: please take over")  # fmt: skip
        return self._run(o, "get away")

    def _run(self, o, why) -> Act:
        foes = [f.bearing for f in self.focus.foes.values()] + list(o.arrows)
        free = self.ways(o)
        now = None if self.going is None or o.heading is None else signed(self.going - o.heading)  # fmt: skip

        def room(w):
            r = min((abs(signed(w - b)) for b in foes), default=120.0)
            return min(r, 135.0) + (25.0 if now is not None and abs(signed(w - now)) < 23 else 0.0)  # fmt: skip

        way = max(free, key=room, default=None)
        if way is None:
            self.failed.clear()  # every way failed once: try them again rather than stand
            return Act("wait", None, why + ": no free way")
        return self._go(o, way, why, sprint=True)

    def _verify(self, o) -> Act:
        """Look all the way round; only then is it over."""
        t = o.t
        near = [f for f in self.focus.foes.values() if f.full >= self.NEAR_BAR] if t >= self.ignore_until else []  # fmt: skip
        if near:
            self.go_to(DETECT, "it is still there", t)
            return self._engage(o)
        if self.turned < self.LOOK_ROUND:
            self.turned += 1
            self.count["look_rounds"] += self.turned == self.LOOK_ROUND
            return self._turn(72.0, "is anybody still there?")
        if t - max(self.hurt_at, self.sign_at) < self.CALM_S:
            return Act("wait", None, "watch a moment")
        if self.hits:  # a health bar that is gone proves nothing by itself
            self.count["won" if self.beaten else "gone_unconfirmed"] += 1
            self.log.append({"t": round(t, 1), "fight": "won" if self.beaten else "gone, not confirmed", "hits": self.hits})  # fmt: skip
            self.hits = 0
        self.go_to(RECOVER, "nobody near", t)
        return self._recover(o)

    def _recover(self, o) -> Act:
        t = o.t
        # A confirmed loss fails this trial permanently. Fight off immediate
        # danger first, then hand over even if a different healer is still up.
        if self.team.count["fell"] or any(up is False for up in self.team.up.values()):
            return self._takeover(o, "safe, but a team member fell: check the whole team")
        if self.team.grey:
            return Act("wait", None, "verify a grey portrait")
        if self.team.busy() or self.team.healing:
            recipient = self.team.heal_target
            if (self.team.healing and not self.team.busy() and recipient != self.team.active
                    and self.team.usable(recipient, t, least=FLEE_BELOW)):
                return self._switch(o, recipient, "let the injured member receive the heal")
            return Act("wait", None, "waits for the healing to show")
        if self.patient_blind is not None:
            if t - self.patient_blind >= 6.0:
                return self._takeover(o, "cannot verify the injured member's health")
            return Act("wait", None, "check the injured member after the switch")
        if self._weak(IN_PEACE):
            act = self._mend(o, shield=False, state=RECOVER)
            if act:
                return act
            if self._weak(HEAL_AT):  # at 40 % or less she does not walk on: something will be ready again
                if t - self.since > 60.0:
                    return self._takeover(o, "safe, but nothing heals her: a statue is needed")  # fmt: skip
                return Act("wait", None, "safe: waits until healing is ready again")
        who = self._who(t)
        if who is not None and who != self.team.active:
            return self._switch(o, who, f"{self.team.roles[who].name} in front again")
        self.patient = None
        self.was_fall = not self.met  # health went and nobody was ever seen
        self.reset_fight()
        self.go_to(RESUME, "healthy enough and nobody near", t)
        return Act("wait", None, "back to the mission")

    def _hanging(self, o, danger) -> Act:
        """Climbing or swimming. She is never simply let go: with enemies there she climbs down step by step, else the explorer's own careful way."""
        if self.team.count["fell"] and not danger:
            return self._takeover(o, "a team member fell while climbing or swimming")
        if not danger and not self.active and not self._weak(HEAL_AT):
            return Act("explore", None, "climbing or swimming: the explorer's own way off")
        self.hanging = o.t if self.hanging is None else self.hanging
        if o.t - self.hanging < 5.0:
            return Act("climb_down", None, "down, step by step")
        if self.team.count["fell"] or self._weak(HEAL_AT):
            return self._takeover(o, "cannot safely return to walking")
        self.hanging = None  # after the explorer's try she climbs down again
        self.go_to(EXPLORE, "still on the rock: the explorer's own way off", o.t)
        return Act("explore", None, "still on the rock: the explorer's own way off")


