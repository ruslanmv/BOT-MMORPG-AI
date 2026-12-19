// Planner v3x economy bot (3,000-tick rule): static miners + pickup workers + extensions at level 2.
// Tuned on seeds 1-5 / 1001-1010 only; frozen before the v3 final test.
const WORKERS = 5;
function bodyFor(role, cap) {
  if (role === 'miner') return cap >= 550 ? [WORK, WORK, WORK, WORK, WORK, MOVE] : [WORK, WORK, MOVE];
  if (cap >= 550) return [WORK, WORK, WORK, CARRY, CARRY, MOVE, MOVE, MOVE];
  return [WORK, CARRY, CARRY, MOVE, MOVE];
}
function minerSpot(src) {
  const t = src.room.getTerrain();
  const spawn = src.room.find(FIND_MY_SPAWNS)[0];
  let best = null, bd = 1e9;
  for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
    if (!dx && !dy) continue;
    const x = src.pos.x + dx, y = src.pos.y + dy;
    if (t.get(x, y) === TERRAIN_MASK_WALL) continue;
    const d = spawn ? Math.max(Math.abs(spawn.pos.x - x), Math.abs(spawn.pos.y - y)) : 0;
    if (d < bd) { bd = d; best = { x, y }; }
  }
  return best;
}
function placeExtensions(room, spawn) {
  const have = room.find(FIND_MY_STRUCTURES, { filter: (s) => s.structureType === STRUCTURE_EXTENSION }).length
    + room.find(FIND_MY_CONSTRUCTION_SITES, { filter: (s) => s.structureType === STRUCTURE_EXTENSION }).length;
  const allowed = CONTROLLER_STRUCTURES[STRUCTURE_EXTENSION][room.controller.level] || 0;
  if (have >= allowed) return;
  const t = room.getTerrain();
  for (let r = 2; r <= 4 && have < allowed; r++) for (let dx = -r; dx <= r; dx++) for (let dy = -r; dy <= r; dy++) {
    if (Math.max(Math.abs(dx), Math.abs(dy)) !== r || (dx + dy) % 2 !== 0) continue; // checkerboard keeps paths open
    const x = spawn.pos.x + dx, y = spawn.pos.y + dy;
    if (x < 2 || y < 2 || x > 47 || y > 47 || t.get(x, y) === TERRAIN_MASK_WALL) continue;
    if (room.createConstructionSite(x, y, STRUCTURE_EXTENSION) === OK) return; // one per tick
  }
}
module.exports.loop = function () {
  const spawn = Game.spawns[Object.keys(Game.spawns)[0]];
  if (!spawn) return;
  const room = spawn.room;
  const sources = room.find(FIND_SOURCES);
  const creeps = Object.values(Game.creeps);
  const role = (r) => creeps.filter((c) => c.memory.role === r);
  const miners = role('miner'), workers = role('worker');
  const cap = room.energyCapacityAvailable;
  if (room.controller.level >= 2 && Game.time % 10 === 0) placeExtensions(room, spawn);
  // spawning: 2 starter workers, then one miner per source, then the rest of the workers
  if (!spawn.spawning) {
    const minedSrc = new Set(miners.map((m) => m.memory.src));
    const freeSrc = sources.find((s) => !minedSrc.has(s.id));
    let want = null;
    if (workers.length < 1) want = { role: 'worker', body: [WORK, CARRY, MOVE] };
    else if (freeSrc && miners.length < 1) want = { role: 'miner', body: bodyFor('miner', cap), src: freeSrc.id };
    else if (workers.length < 2) want = { role: 'worker', body: [WORK, CARRY, MOVE] };
    else if (freeSrc) want = { role: 'miner', body: bodyFor('miner', cap), src: freeSrc.id };
    else if (workers.length < WORKERS) want = { role: 'worker', body: bodyFor('worker', cap) };
    if (want) {
      const cost = want.body.reduce((a, p) => a + BODYPART_COST[p], 0);
      if (room.energyAvailable >= cost) spawn.spawnCreep(want.body, want.role[0] + Game.time, { memory: { role: want.role, src: want.src } });
    }
  }
  const sinks = () => room.find(FIND_MY_STRUCTURES, { filter: (s) => (s.structureType === STRUCTURE_SPAWN || s.structureType === STRUCTURE_EXTENSION) && s.store.getFreeCapacity(RESOURCE_ENERGY) > 0 });
  const needEnergy = workers.length + miners.length < WORKERS + sources.length;
  for (const c of creeps) {
    if (c.spawning) continue;
    if (c.memory.role === 'miner') {
      const src = Game.getObjectById(c.memory.src);
      if (!c.memory.spot && src) c.memory.spot = minerSpot(src);
      const spot = c.memory.spot;
      if (spot && (c.pos.x !== spot.x || c.pos.y !== spot.y)) c.moveTo(spot.x, spot.y, { reusePath: 20 });
      else if (src) c.harvest(src);
      continue;
    }
    // worker
    if (c.memory.full && c.store[RESOURCE_ENERGY] === 0) c.memory.full = false;
    if (!c.memory.full && c.store.getFreeCapacity() === 0) c.memory.full = true;
    if (!c.memory.full) {
      const drop = c.pos.findClosestByPath(FIND_DROPPED_RESOURCES, { filter: (d) => d.resourceType === RESOURCE_ENERGY && d.amount >= 30 });
      if (drop) { if (c.pickup(drop) === ERR_NOT_IN_RANGE) c.moveTo(drop, { reusePath: 5 }); continue; }
      if (!miners.length) { // before the miners exist, harvest directly
        const s = c.pos.findClosestByPath(FIND_SOURCES_ACTIVE);
        if (s && c.harvest(s) === ERR_NOT_IN_RANGE) c.moveTo(s, { reusePath: 10 });
      }
      continue;
    }
    const sink = (needEnergy || room.controller.level >= 2) ? c.pos.findClosestByPath(sinks()) : null;
    const site = c.pos.findClosestByPath(FIND_MY_CONSTRUCTION_SITES);
    if (sink) { if (c.transfer(sink, RESOURCE_ENERGY) === ERR_NOT_IN_RANGE) c.moveTo(sink, { reusePath: 10 }); }
    else if (site) { if (c.build(site) === ERR_NOT_IN_RANGE) c.moveTo(site, { reusePath: 10 }); }
    else if (c.upgradeController(room.controller) === ERR_NOT_IN_RANGE) c.moveTo(room.controller, { reusePath: 10, range: 3 });
  }
  if (Game.time % 100 === 0) console.log('V3X', Game.time, 'lvl', room.controller.level, 'prog', room.controller.progress,
    'miners', miners.length, 'workers', workers.length, 'cap', cap, 'ext', room.find(FIND_MY_STRUCTURES, { filter: (s) => s.structureType === STRUCTURE_EXTENSION }).length);
};
