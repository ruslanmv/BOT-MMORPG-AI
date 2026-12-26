"""CommanderBot: a decision every 4 game-seconds (from the scripted teacher or the learned Commander), carried out by
skills taken from Skyfleet (devtools/sc2/bots.py, which stays frozen and untouched).

    decide()  -> Decision(macro, army, stance, target)   (teacher.py variant, or the model)
    economy() -> workers / expand / pylons / gas          (Skyfleet's economy, steered by `macro`)
    production() -> tech buildings + units for `army`     (void rays as Skyfleet; carriers, stalkers, immortals, colossi)
    army()    -> defend / harass / attack / retreat at `target`

Every decision is logged with its state snapshot (imitation data, docs/sc2-commander-design.md S0).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from sc2.bot_ai import BotAI  # noqa: E402
from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.ids.buff_id import BuffId  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.position import Point2  # noqa: E402

import decisions as D  # noqa: E402
import features as F  # noqa: E402

# army choice -> (production building, extra tech building or None, unit)
ARMY_PLAN = {
    "voidray": (U.STARGATE, None, U.VOIDRAY),
    "carrier": (U.STARGATE, U.FLEETBEACON, U.CARRIER),
    "stalker": (U.GATEWAY, None, U.STALKER),
    "immortal": (U.ROBOTICSFACILITY, None, U.IMMORTAL),
    "colossus": (U.ROBOTICSFACILITY, U.ROBOTICSBAY, U.COLOSSUS),
}
ARMY_UNITS = (U.VOIDRAY, U.CARRIER, U.STALKER, U.IMMORTAL, U.COLOSSUS, U.ZEALOT)


class CommanderBot(BotAI):
    def __init__(self, policy, log: list | None = None):
        """policy(snapshot) -> Decision. log: list that receives {"t", "snap", "decision"} rows."""
        super().__init__()
        self.policy, self.log = policy, log
        self.decision = D.Decision("workers", "voidray", "defend", 0)
        self._next = 0.0
        self._memory: dict = {}

    async def on_step(self, iteration: int):
        if self.time >= self._next:
            self._next = self.time + D.DECIDE_EVERY
            snap = F.snapshot(self, self._memory)
            self.decision = self.policy(snap)
            if self.log is not None:
                self.log.append(
                    {
                        "t": round(self.time, 1),
                        "snap": snap,
                        "decision": self.decision.to_dict(),
                    }
                )
        await self.distribute_workers()
        await self.economy()
        await self.production()
        await self.army()

    # ------------------------------------------------------------------ economy
    async def economy(self):
        if not self.townhalls:
            return
        d = self.decision
        workers_cap = min(22 * self.townhalls.amount, 66)
        for nexus in self.townhalls.ready:
            if (
                d.macro in ("workers", "expand", "tech")
                and self.supply_workers + self.already_pending(U.PROBE) < workers_cap
                and nexus.is_idle
                and self.can_afford(U.PROBE)
            ):
                nexus.train(U.PROBE)
            if nexus.energy >= 50:
                busy = self.structures.filter(
                    lambda s: (
                        s.type_id in (U.STARGATE, U.ROBOTICSFACILITY) and not s.is_idle
                    )
                )
                target = busy.first if busy else nexus
                if not target.has_buff(BuffId.CHRONOBOOSTENERGYCOST):
                    nexus(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, target)
        if (
            self.supply_left < 4 + 2 * self.structures(U.STARGATE).amount
            and self.supply_cap < 200
            and self.already_pending(U.PYLON) < 1 + self.townhalls.amount // 2
            and self.can_afford(U.PYLON)
        ):
            await self.build(
                U.PYLON,
                near=self.townhalls.random.position.towards(
                    self.game_info.map_center, 6
                ),
            )
        if self.structures(U.GATEWAY):
            for nexus in self.townhalls.ready:
                for geyser in self.vespene_geyser.closer_than(10, nexus):
                    if self.can_afford(
                        U.ASSIMILATOR
                    ) and not self.gas_buildings.closer_than(1, geyser):
                        worker = self.select_build_worker(geyser.position)
                        if worker:
                            worker.build_gas(geyser)
                        break
        if (
            d.macro == "expand"
            and self.already_pending(U.NEXUS) == 0
            and self.can_afford(U.NEXUS)
        ):
            await self.expand_now()

    # --------------------------------------------------------------- production
    async def production(self):
        pylons = self.structures(U.PYLON).ready
        if not pylons or not self.townhalls:
            return
        d = self.decision
        if d.macro == "save":
            return
        near = pylons.closest_to(self.townhalls.first)
        if (
            not self.structures(U.GATEWAY)
            and self.can_afford(U.GATEWAY)
            and not self.already_pending(U.GATEWAY)
        ):
            await self.build(U.GATEWAY, near=near)
            return
        if (self.structures(U.GATEWAY).ready and not self.structures(U.CYBERNETICSCORE)
                and not self.already_pending(U.CYBERNETICSCORE) and self.can_afford(U.CYBERNETICSCORE)):  # fmt: skip
            await self.build(U.CYBERNETICSCORE, near=near)
            return
        if not self.structures(U.CYBERNETICSCORE).ready:
            return
        kinds = ["voidray", "stalker"] if d.army == "mix" else [d.army]
        for kind in kinds:
            building, tech, unit = ARMY_PLAN[kind]
            have = self.structures(building).amount + self.already_pending(building)
            wanted = (
                min(1 + self.townhalls.amount, 4) if d.macro in ("tech", "army") else 1
            )
            if have < wanted and self.can_afford(building):
                await self.build(building, near=pylons.random)
            if (
                tech
                and self.structures(building).ready
                and not self.structures(tech)
                and not self.already_pending(tech)
            ):
                if self.can_afford(tech):
                    await self.build(tech, near=pylons.random)
            for b in self.structures(building).ready.idle:
                if (
                    self.can_afford(unit)
                    and self.supply_left >= 4
                    and (tech is None or self.structures(tech).ready)
                ):
                    b.train(unit)
        # a few stalkers for early defence, as Skyfleet does
        stalkers = self.units(U.STALKER).amount + self.already_pending(U.STALKER)
        for gw in self.structures(U.GATEWAY).ready.idle:
            if stalkers < 4 and self.can_afford(U.STALKER):
                gw.train(U.STALKER)
                stalkers += 1

    # --------------------------------------------------------------------- army
    async def army(self):
        everyone = self.units.filter(lambda u: u.type_id in ARMY_UNITS)
        if not everyone:
            return
        d = self.decision
        threats = self.enemy_units.filter(
            lambda e: (
                self.townhalls
                and self.townhalls.closest_distance_to(e) < 25
                and not e.is_snapshot
            )
        )
        if threats:  # defending the bases always comes first
            for u in everyone:
                u.attack(threats.closest_to(u))
            return
        w, h = self.game_info.map_size
        # with every base lost the game is not over yet: rally at the start location so it ends with a real result
        # (a crash here left no result line, so lost games went missing from the checks; PC 2026-12-24)
        home = (
            self.townhalls.closest_to(self.game_info.map_center).position
            if self.townhalls
            else self.start_location
        )
        rally = home.towards(self.game_info.map_center, 8)
        if d.stance in ("defend", "retreat"):
            for u in everyone:
                if u.distance_to(rally) > 6:
                    u.move(rally)
            return
        if d.stance == "harass":
            spot = Point2(D.region_center(d.target, w, h))
            for u in everyone.filter(lambda u: u.is_flying)[:4]:
                if u.is_idle:
                    u.attack(spot)
            return
        target = self._attack_target(d.stance == "attack_army")
        if target is None:
            spots = self._sweep_spots()
            for i, u in enumerate(everyone):
                if u.is_idle:
                    u.attack(spots[(i + int(self.time) // 20) % len(spots)])
            return
        for u in everyone:
            if u.is_idle or u.order_target != target:
                u.attack(target)

    def _attack_target(self, army_first: bool):
        center = self.units.filter(lambda u: u.type_id in ARMY_UNITS).center
        seen = self.enemy_units.filter(
            lambda e: e.can_be_attacked and not e.is_snapshot
        )
        if army_first and seen:
            return seen.closest_to(center).position
        if self.enemy_structures:
            return self.enemy_structures.closest_to(center).position
        if seen:
            return seen.closest_to(center).position
        return None

    def _sweep_spots(self):
        a = self.game_info.playable_area
        x0, y0, x1, y1 = a.x, a.y, a.x + a.width, a.y + a.height
        edges = [
            Point2((x, y))
            for x in (x0 + 3, (x0 + x1) / 2, x1 - 3)
            for y in (y0 + 3, (y0 + y1) / 2, y1 - 3)
        ]
        return sorted(list(self.expansion_locations_list) + edges,
                      key=lambda p: p.distance_to(self.enemy_start_locations[0]))  # fmt: skip
