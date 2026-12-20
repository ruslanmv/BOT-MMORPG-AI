"""Our StarCraft II bot ("skyfleet"), Protoss, plain rules on the official AI interface.

Economy: probes to 22 per base (max 2 bases at first, 3 later), two gases per base, pylons
ahead of supply. Army: a few stalkers for early defence, then void rays from stargates.
Defend whenever enemies come near our bases; attack once the fleet is big enough; after
the enemy main falls, hunt the remaining buildings. No learning, no network.
"""

from __future__ import annotations

from sc2.bot_ai import BotAI
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U

PROBES_PER_BASE = 22
ATTACK_AT = 8  # void rays before the first attack
EARLY_STALKERS = 4


class SkyFleet(BotAI):
    async def on_step(self, iteration: int):
        await self.distribute_workers()
        await self.economy()
        await self.production()
        await self.army()

    # ------------------------------------------------------------------ economy
    async def economy(self):
        if not self.townhalls:
            return
        for nexus in self.townhalls.ready:
            if (
                self.supply_workers + self.already_pending(U.PROBE)
                < min(PROBES_PER_BASE * self.townhalls.amount, 66)
                and nexus.is_idle
                and self.can_afford(U.PROBE)
            ):
                nexus.train(U.PROBE)
            if nexus.energy >= 50:
                target = self.structures(U.STARGATE).ready.filter(
                    lambda s: not s.is_idle
                )
                target = target.first if target else nexus
                if not target.has_buff(BuffId.CHRONOBOOSTENERGYCOST):
                    nexus(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, target)
        # pylons ahead of supply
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
        # gas: two per base once a gateway exists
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
        # expand: second base early, third later
        bases_wanted = 2 if self.time < 420 else 3
        if (
            self.townhalls.amount < bases_wanted
            and self.already_pending(U.NEXUS) == 0
            and self.can_afford(U.NEXUS)
        ):
            await self.expand_now()

    # --------------------------------------------------------------- production
    async def production(self):
        pylons = self.structures(U.PYLON).ready
        if not pylons or not self.townhalls:
            return
        near = pylons.closest_to(self.townhalls.first)
        if (
            not self.structures(U.GATEWAY)
            and self.can_afford(U.GATEWAY)
            and not self.already_pending(U.GATEWAY)
        ):
            await self.build(U.GATEWAY, near=near)
            return
        if (
            self.structures(U.GATEWAY).ready
            and not self.structures(U.CYBERNETICSCORE)
            and not self.already_pending(U.CYBERNETICSCORE)
            and self.can_afford(U.CYBERNETICSCORE)
        ):
            await self.build(U.CYBERNETICSCORE, near=near)
            return
        if self.structures(U.CYBERNETICSCORE).ready:
            stargates_wanted = min(1 + self.townhalls.amount, 4)
            if self.structures(U.STARGATE).amount + self.already_pending(
                U.STARGATE
            ) < stargates_wanted and self.can_afford(U.STARGATE):
                await self.build(U.STARGATE, near=pylons.random)
            for sg in self.structures(U.STARGATE).ready.idle:
                if self.can_afford(U.VOIDRAY) and self.supply_left >= 4:
                    sg.train(U.VOIDRAY)
            stalkers = self.units(U.STALKER).amount + self.already_pending(U.STALKER)
            for gw in self.structures(U.GATEWAY).ready.idle:
                if stalkers < EARLY_STALKERS and self.can_afford(U.STALKER):
                    gw.train(U.STALKER)
                    stalkers += 1

    # --------------------------------------------------------------------- army
    async def army(self):
        fleet = self.units(U.VOIDRAY)
        guards = self.units(U.STALKER)
        everyone = fleet | guards
        if not everyone:
            return
        threats = self.enemy_units.filter(
            lambda e: (
                self.townhalls
                and self.townhalls.closest_distance_to(e) < 25
                and not e.is_snapshot
            )
        )
        if threats:  # defend first
            for u in everyone:
                u.attack(threats.closest_to(u))
            return
        if fleet.amount >= ATTACK_AT or (self.supply_used > 180 and fleet):
            target = self.attack_target()
            if target is None:  # nothing known: split up and sweep the whole map
                spots = self.sweep_spots()
                for i, u in enumerate(fleet):
                    if u.is_idle:
                        u.attack(spots[(i + int(self.time) // 20) % len(spots)])
            else:
                for u in fleet:
                    if u.is_idle or u.order_target != target:
                        u.attack(target)
        else:
            rally = self.townhalls.closest_to(
                self.game_info.map_center
            ).position.towards(self.game_info.map_center, 8)
            for u in everyone:
                if u.distance_to(rally) > 6:
                    u.move(rally)

    def attack_target(self):
        if self.enemy_units.not_flying:
            seen = self.enemy_units.filter(lambda e: e.can_be_attacked)
            if seen:
                return seen.closest_to(self.units(U.VOIDRAY).center).position
        if self.enemy_structures:
            return self.enemy_structures.closest_to(
                self.units(U.VOIDRAY).center
            ).position
        return None  # nothing known: the fleet sweeps the map (sweep_spots)

    def sweep_spots(self):
        """Every base location plus the playable corners and edges (Terran buildings
        can lift off and hide in a corner)."""
        a = self.game_info.playable_area
        x0, y0, x1, y1 = a.x, a.y, a.x + a.width, a.y + a.height
        from sc2.position import Point2

        edges = [
            Point2((x, y))
            for x in (x0 + 3, (x0 + x1) / 2, x1 - 3)
            for y in (y0 + 3, (y0 + y1) / 2, y1 - 3)
        ]
        return sorted(
            list(self.expansion_locations_list) + edges,
            key=lambda p: p.distance_to(self.enemy_start_locations[0]),
        )
