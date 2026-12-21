"""Skyfleet v3 (StarCraft II round 2): round 1's frozen Skyfleet (``bots.py``, unchanged) plus
stronger early defence for Blizzard's Harder / VeryHard AI.

Added on top of every step of the round-1 bot:
* a second gateway and up to 7 stalkers (round 1: 4), so an early attack at ~5 minutes
  meets a real army (design loss vs Harder Protoss: 7 enemy units vs 4 stalkers at 5:00);
* two shield batteries at every finished base (they heal units and buildings nearby);
* the air weapons upgrade (level 1) for the void ray fleet.
"""

from __future__ import annotations

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId

import bots

V3_STALKERS = 7
BATTERIES_PER_BASE = 2


class SkyFleetV3(bots.SkyFleet):
    async def on_step(self, iteration: int):
        await super().on_step(iteration)
        await self.defence()

    async def defence(self):
        core = self.structures(U.CYBERNETICSCORE).ready
        pylons = self.structures(U.PYLON).ready
        if not core or not pylons or not self.townhalls:
            return
        # second gateway
        if self.structures(U.GATEWAY).amount + self.already_pending(
            U.GATEWAY
        ) < 2 and self.can_afford(U.GATEWAY):
            await self.build(U.GATEWAY, near=pylons.closest_to(self.townhalls.first))
        # more stalkers early
        stalkers = self.units(U.STALKER).amount + self.already_pending(U.STALKER)
        for gw in self.structures(U.GATEWAY).ready.idle:
            if (
                stalkers < V3_STALKERS
                and self.can_afford(U.STALKER)
                and self.supply_left >= 2
            ):
                gw.train(U.STALKER)
                stalkers += 1
        # shield batteries at every finished base
        for nexus in self.townhalls.ready:
            near = self.structures(U.SHIELDBATTERY).closer_than(9, nexus).amount
            if (
                near < BATTERIES_PER_BASE
                and not self.already_pending(U.SHIELDBATTERY)
                and self.can_afford(U.SHIELDBATTERY)
                and pylons.closer_than(12, nexus)
            ):
                spot = nexus.position.towards(self.game_info.map_center, 5)
                await self.build(U.SHIELDBATTERY, near=spot)
        # air weapons level 1
        if (
            self.structures(U.STARGATE).ready
            and self.already_pending_upgrade(UpgradeId.PROTOSSAIRWEAPONSLEVEL1) == 0
            and self.can_afford(UpgradeId.PROTOSSAIRWEAPONSLEVEL1)
            and core.idle
        ):
            core.first.research(UpgradeId.PROTOSSAIRWEAPONSLEVEL1)
