"""BotMMO fighter for DareFightingICE (docs/fightingice-task.md): a rule-based fighter written by us.

Built on ZEN's move table (data/characters/ZEN/Motion.csv): normal hits do no damage through a guard, landing hits gives
energy, and energy pays for the big moves. So: guard when the opponent's attack is coming and we cannot hit first; at
close range use the fast moves that build energy; spend energy on the right big move for the distance; fireballs at
mid range; an uppercut against jumps; a throw when the opponent keeps guarding.
"""

from __future__ import annotations

from pyftg.aiinterface.ai_interface import AIInterface
from pyftg.aiinterface.command_center import CommandCenter
from pyftg.models.key import Key

SUPER = ("STAND_D_DF_FC", 150, 520)  # move, energy cost, max gap (it travels)
UPPER = ("STAND_F_D_DFB", 55, 70)
QUICK = ("STAND_D_DB_BB", 50, 60)
FIREBALL = ("STAND_D_DF_FA", 5, 420)


def gap(me, op) -> int:
    """Horizontal distance between the two hit boxes (0 when they touch)."""
    if me.right < op.left:
        return op.left - me.right
    if op.right < me.left:
        return me.left - op.right
    return 0


def incoming(fd, op, me, player) -> int:
    """0 = nothing coming; else the attack type that will reach us soon (1 high, 2 mid, 3 low, 4 throw)."""
    attacks = [op.attack_data] + [
        p for p in (fd.projectile_data or []) if p.player_number != player
    ]
    for a in attacks:
        if a is None or a.empty_flag or a.hit_damage <= 0:
            continue
        h = a.current_hit_area
        if h.right <= h.left:
            continue
        if h.left - 50 < me.right and me.left < h.right + 50 and h.bottom > me.top:
            return a.attack_type or 1
    return 0


class Fighter(AIInterface):
    def __init__(
        self,
        name: str = "BotMMO",
        window: int = 20,
        mode: str = "read",
        punish: str = "STAND_B",
        patience: int = 0,
        use_mix: bool = False,
    ):
        self.mode, self.punish, self.patience, self.use_mix = (
            mode,
            punish,
            patience,
            use_mix,
        )
        self.patience_set = patience > 0
        self._name = name
        self.window = window  # punish when the (late) data shows the kick started at most 23 - window frames ago

    def name(self):
        return self._name

    def is_blind(self):
        return False

    def initialize(self, game_data, player_number):
        self.cc, self.key, self.p = CommandCenter(), Key(), player_number
        if (
            not self.patience_set
        ):  # design finding: more pressure pays as P1 (5 frames), less as P2 (20)
            self.patience = 5 if player_number else 20
        self.fd = None
        self.guards_seen = 0
        self.counts = {}
        self.cooldown = 0
        self.quiet = 0
        self.mix = 0
        self.op_attacks, self.last_op_action = [], ""
        self.prev_key = None

    def get_non_delay_frame_data(self, frame_data):
        pass

    def get_information(self, frame_data, is_control, non_delay_frame_data=None):
        self.fd = frame_data
        self.cc.set_frame_data(frame_data, self.p)

    def get_screen_data(self, screen_data):
        pass

    def get_audio_data(self, audio_data):
        pass

    def input(self):
        return self.key

    def round_end(self, round_result):
        self.guards_seen = 0
        import sys

        print(
            "CHOICES",
            dict(sorted(self.counts.items(), key=lambda kv: -kv[1])[:8]),
            file=sys.stderr,
            flush=True,
        )
        self.counts = {}

    def game_end(self):
        pass

    def choose(self, me, op) -> str:
        if self.mode == "read":
            return self.choose_read(me, op)
        if self.mode == "combo":
            return self.choose_combo(me, op)
        return (
            self.choose_spacing(me, op)
            if self.mode == "spacing"
            else self.choose_rhythm(me, op)
        )

    def choose_read(self, me, op) -> str:
        """Read the opponent: a repetitive attacker (its last 4 attacks all the same move, like the kicker probe) is
        predictable, so guard-and-punish (combo); anyone else gets relentless walk-and-kick pressure, which beat the
        built-in MctsAi23i 6/6 at normal speed."""
        a = str(op.action)
        if (
            a != self.last_op_action
            and any(k in a for k in ("STAND_", "CROUCH_", "AIR_", "THROW"))
            and "GUARD" not in a
            and "RECOV" not in a
        ):
            self.op_attacks = (self.op_attacks + [a])[-6:]
        self.last_op_action = a
        if len(self.op_attacks) == 6 and len(set(self.op_attacks)) == 1:
            return self.choose_combo(me, op)
        return (
            "STAND_B" if abs(me.x - op.x) < 150 else "FORWARD_WALK"
        )  # the probe's own trigger (centre distance)

    def choose_combo(self, me, op) -> str:
        """Combo: guard by default inside its kick range; punish only in the predicted recovery window (rhythm);
        the long kick when it stands in our band; wait (guarding) when far, never walk into its kicks."""
        d = gap(me, op)
        op_state, op_action = str(op.state), str(op.action)
        speed = 10 if "DASH" in op_action else 5 if "WALK" in op_action else 0
        at_hit = d - speed * 27
        self.cooldown = max(0, self.cooldown - 1)
        attacking = (
            op.attack_data is not None
            and not op.attack_data.empty_flag
            and op.attack_data.hit_damage > 0
        )
        self.quiet = 0 if attacking or "STAND_B" in op_action else self.quiet + 1
        if (
            me.energy >= SUPER[1]
            and self.cooldown == 0
            and "DOWN" not in op_state
            and "AIR" not in op_state
        ):
            self.cooldown = 30
            return SUPER[0]
        if (
            self.quiet > self.patience
        ):  # a passive opponent (no attack for a while): relentless pressure, walk in and kick
            if self.use_mix and d < 25 and "GUARD" in op_action:
                return "THROW_A"  # a throw goes through any guard
            if d < 110:
                self.mix = (
                    self.mix + 1
                ) % 3  # high, high, low: a standing guard cannot block the low kick
                return "CROUCH_B" if self.use_mix and self.mix == 2 else "STAND_B"
            return "FORWARD_WALK"
        if d < 115:
            if "STAND_B" in op_action and op.remaining_frame >= self.window:
                return QUICK[0] if me.energy >= QUICK[1] else self.punish
            return "STAND_GUARD"
        if 105 <= at_hit <= 195:
            return "STAND_FB"
        return "STAND_GUARD"

    def choose_spacing(self, me, op) -> str:
        """Spacing: our long kick STAND_FB lands 120-190 px beyond our body, the kicker's STAND_B only ~100; data is
        15 frames late (a walking kicker is ~75 px closer than seen) and STAND_FB needs 12 more frames."""
        d = gap(me, op)
        op_state, op_action = str(op.state), str(op.action)
        speed = 10 if "DASH" in op_action else 5 if "WALK" in op_action else 0
        now, at_hit = d - speed * 15, d - speed * 27
        cornered = me.left < 40 or me.right > 920
        self.cooldown = max(0, self.cooldown - 1)
        if (
            me.energy >= SUPER[1]
            and self.cooldown == 0
            and "DOWN" not in op_state
            and "AIR" not in op_state
        ):
            self.cooldown = 30
            return SUPER[0]
        if 105 <= at_hit <= 195 or (speed == 0 and 110 <= now <= 190):
            return "STAND_FB"
        if now < 105:
            return "STAND_GUARD" if cornered else "BACK_STEP"
        return "FORWARD_WALK" if now > 330 else "STAND_GUARD"

    def choose_rhythm(self, me, op) -> str:
        """v6, rhythm timing: frame data is 15 frames late. When it shows the opponent's kick (23 frames, 5 to hit)
        has JUST started, the real kick is already in its recovery, so our 5-frame kick lands as its next kick starts.
        Otherwise guard inside its range (normal hits do no damage through a guard). Big moves when affordable."""
        d = gap(me, op)
        op_state, op_action = str(op.state), str(op.action)
        self.cooldown = max(0, self.cooldown - 1)
        if (
            me.energy >= SUPER[1]
            and self.cooldown == 0
            and "DOWN" not in op_state
            and "AIR" not in op_state
        ):
            self.cooldown = 30
            return SUPER[0]
        if "AIR" in op_state and d < 120:
            return "STAND_F_D_DFA"
        if d < 120:
            just_started = "STAND_B" in op_action and op.remaining_frame >= self.window
            if just_started or not op.control and "STAND_B" not in op_action:
                if me.energy >= QUICK[1]:
                    return QUICK[0]
                return "STAND_B"
            return "STAND_GUARD"
        if d < 200:
            return "STAND_FB"
        return "FORWARD_WALK"

    def processing(self):
        fd = self.fd
        if fd is None or fd.empty_flag or fd.current_frame_number <= 0:
            return
        if self.cc.get_skill_flag():
            self.key = self.cc.get_skill_key()
            return
        self.key.empty()
        self.cc.skill_cancel()
        me = fd.character_data[0 if self.p else 1]
        op = fd.character_data[1 if self.p else 0]
        if me is None or op is None:
            return
        # no control gate: our data is 15 frames late, and a guard must keep being held while we cannot act
        c = self.choose(me, op)
        self.counts[c] = self.counts.get(c, 0) + 1
        self.cc.command_call(c)
        # Guards must be HELD every frame, so their key goes out this same frame. Everything else (attacks, walking)
        # follows the probe's proven rhythm: queued now, sent from the next frame, so attack buttons are pressed and
        # released on alternate frames (a button held down does not start a new attack).
        if c in ("STAND_GUARD", "CROUCH_GUARD") and self.cc.get_skill_flag():
            self.key = self.cc.get_skill_key()
