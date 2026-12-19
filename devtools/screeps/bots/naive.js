// The smoke-test bot (baseline): up to 4 small workers, harvest -> fill spawn -> upgrade.
module.exports.loop = function () {
  const spawn = Game.spawns[Object.keys(Game.spawns)[0]];
  if (spawn && !spawn.spawning && Object.keys(Game.creeps).length < 4) {
    spawn.spawnCreep([WORK, CARRY, MOVE], 'h' + Game.time);
  }
  for (const name in Game.creeps) {
    const c = Game.creeps[name];
    if (c.store.getFreeCapacity() > 0) {
      const s = c.pos.findClosestByPath(FIND_SOURCES);
      if (s && c.harvest(s) === ERR_NOT_IN_RANGE) c.moveTo(s);
    } else if (spawn && c.transfer(spawn, RESOURCE_ENERGY) === ERR_NOT_IN_RANGE) c.moveTo(spawn);
    else if (spawn && spawn.store.getFreeCapacity(RESOURCE_ENERGY) === 0) {
      const ctrl = c.room.controller;
      if (c.upgradeController(ctrl) === ERR_NOT_IN_RANGE) c.moveTo(ctrl);
    }
  }
};
