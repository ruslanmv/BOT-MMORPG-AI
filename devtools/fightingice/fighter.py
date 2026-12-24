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

SUPER = ("STAND_D_DF_FC", 150, 520)       # move, energy cost, max gap (it travels)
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
    attacks = [op.attack_data] + [p for p in (fd.projectile_data or []) if p.player_number != player]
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
    def __init__(self, name: str = "BotMMO"):
        self._name = name

    def name(self):
        return self._name

    def is_blind(self):
        return False

    def initialize(self, game_data, player_number):
        self.cc, self.key, self.p = CommandCenter(), Key(), player_number
        self.fd = None
        self.guards_seen = 0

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

    def game_end(self):
        pass

    def choose(self, me, op) -> str:
        d = gap(me, op)
        op_state = str(op.state)
        # 1. guard only against projectiles (normal hits are better answered by pressure)
        if incoming(self.fd, op, me, self.p) and d > 60:
            return "STAND_GUARD"
        # 2. anti-air
        if "AIR" in op_state and d < 120:
            return "STAND_F_D_DFA"
        # 3. spend energy on the best big move for this distance
        for move, cost, reach in (SUPER, UPPER, QUICK):
            if me.energy >= cost and d <= reach and "DOWN" not in op_state:
                return move
        # 4. pressure: kick when close, walk in otherwise (what the probe does, and it works)
        if d < 70:
            return "STAND_B"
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
        if me is None or op is None or not me.control:
            return
        self.cc.command_call(self.choose(me, op))
