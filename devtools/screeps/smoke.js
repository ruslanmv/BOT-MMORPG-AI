const { ScreepsServer } = require('screeps-server-mockup');
const BOT = `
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
  if (Game.time % 50 === 0) console.log('STAT', Game.time, Object.keys(Game.creeps).length,
    spawn ? spawn.store[RESOURCE_ENERGY] : -1, spawn ? spawn.room.controller.progress : -1);
};`;
(async () => {
  const server = new ScreepsServer();
  try {
    await server.world.reset();
    await server.world.stubWorld();
    const bot = await server.world.addBot({ username: 'botmmo', room: 'W0N1', x: 25, y: 25, modules: { main: BOT } });
    bot.on('console', (logs) => logs.forEach((l) => console.log(l)));
    await server.start();
    const t0 = Date.now();
    for (let i = 0; i < 300; i++) await server.tick();
    console.log('ticks=300 wall_s=' + ((Date.now() - t0) / 1000).toFixed(1));
  } catch (e) { console.error('ERR', e); }
  finally { server.stop(); process.exit(0); }
})();
