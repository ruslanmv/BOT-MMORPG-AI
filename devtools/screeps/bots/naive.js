// Naive baseline: up to 4 small workers; harvest until full, then fill the spawn or upgrade
// until empty. (v1 flipped between spawn and controller every tick and never upgraded; fixed
// before the final test so the comparison is fair, see docs/screeps-economy-task.md.)
module.exports.loop = function () {
  const spawn = Game.spawns[Object.keys(Game.spawns)[0]];
  if (spawn && !spawn.spawning && Object.keys(Game.creeps).length < 4) {
    spawn.spawnCreep([WORK, CARRY, MOVE], 'h' + Game.time);
  }
  for (const name in Game.creeps) {
    const c = Game.creeps[name];
    if (c.memory.full && c.store[RESOURCE_ENERGY] === 0) c.memory.full = false;
    if (!c.memory.full && c.store.getFreeCapacity() === 0) c.memory.full = true;
    if (!c.memory.full) {
      const s = c.pos.findClosestByPath(FIND_SOURCES);
      if (s && c.harvest(s) === ERR_NOT_IN_RANGE) c.moveTo(s);
    } else if (spawn && spawn.store.getFreeCapacity(RESOURCE_ENERGY) > 0) {
      if (c.transfer(spawn, RESOURCE_ENERGY) === ERR_NOT_IN_RANGE) c.moveTo(spawn);
    } else {
      const ctrl = c.room.controller;
      if (c.upgradeController(ctrl) === ERR_NOT_IN_RANGE) c.moveTo(ctrl);
    }
  }
};
