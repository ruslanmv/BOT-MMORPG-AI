// Planner v2 economy bot (tuned on seeds 1-5 and 1001-1010 only; frozen before the v2 final test).
const TARGET = 5; // 2 sources x 5 WORK each = ~10 WORK parts; 2-WORK workers -> 5 workers
const CHEAP = [WORK, CARRY, MOVE];
const BIG = [WORK, WORK, CARRY, MOVE];
function freeSpots(src) {
  const t = src.room.getTerrain(); let n = 0;
  for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++)
    if ((dx || dy) && t.get(src.pos.x + dx, src.pos.y + dy) !== TERRAIN_MASK_WALL) n++;
  return n;
}
module.exports.loop = function () {
  const spawn = Game.spawns[Object.keys(Game.spawns)[0]];
  if (!spawn) return;
  const room = spawn.room;
  const sources = room.find(FIND_SOURCES);
  const creeps = Object.values(Game.creeps);
  if (!Memory.cap) Memory.cap = {};
  for (const s of sources) if (Memory.cap[s.id] === undefined) Memory.cap[s.id] = freeSpots(s);
  const load = {}; sources.forEach((s) => (load[s.id] = 0));
  creeps.forEach((c) => { if (c.memory.src in load) load[c.memory.src]++; });
  const pick = sources.slice().sort((a, b) => load[a.id] / Memory.cap[a.id] - load[b.id] / Memory.cap[b.id])[0];
  const wantMore = creeps.length < TARGET;
  if (!spawn.spawning && wantMore && pick) {
    const body = creeps.length < 2 ? CHEAP : BIG;
    spawn.spawnCreep(body, 'w' + Game.time, { memory: { src: pick.id, full: false } });
  }
  // refill the spawn only while another worker is really needed; else feed the controller
  const needSpawn = wantMore && spawn.store.getFreeCapacity(RESOURCE_ENERGY) > 0;
  let feeders = 0;
  for (const c of creeps) {
    if (c.spawning) continue;
    if (c.memory.full && c.store[RESOURCE_ENERGY] === 0) c.memory.full = false;
    if (!c.memory.full && c.store.getFreeCapacity() === 0) c.memory.full = true;
    if (!c.memory.full) {
      const s = Game.getObjectById(c.memory.src) || c.pos.findClosestByPath(FIND_SOURCES_ACTIVE);
      if (s && c.harvest(s) === ERR_NOT_IN_RANGE) c.moveTo(s, { reusePath: 10 });
      continue;
    }
    // with 4+ workers only one feeds the spawn; the rest upgrade
    const feed = needSpawn && (creeps.length < 4 || feeders < 1);
    if (feed) {
      feeders++;
      if (c.transfer(spawn, RESOURCE_ENERGY) === ERR_NOT_IN_RANGE) c.moveTo(spawn, { reusePath: 10 });
    } else if (c.upgradeController(room.controller) === ERR_NOT_IN_RANGE) {
      c.moveTo(room.controller, { reusePath: 10, range: 3 });
    }
  }
};
