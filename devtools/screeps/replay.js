// Replay ONE logged Screeps final room on the local server and snapshot it for a video (docs/screeps-economy-task.md).
//   node replay.js --seed 3002 --ticks 3000 --every 5 --out ../../.dev-data/sims/runs/screeps-replay-3002.jsonl
// Same layout and bots as bench.js (makeLayout is shared). One JSON line per snapshot: tick, and per player
// (naive, planner) the creeps, structures, sources and controller points. The last line holds the final scores,
// to compare with the logged final line.
const fs = require('fs');
const path = require('path');
const { ScreepsServer, TerrainMatrix } = require('screeps-server-mockup');
const { makeLayout, points, ROOMS } = require('./bench.js');

const PLAYERS = ['idle', 'naive', 'planner'];
const SHOW = ['naive', 'planner'];

(async () => {
  const args = Object.fromEntries(process.argv.slice(2).reduce((acc, v, i, arr) => (v.startsWith('--') ? acc.concat([[v.slice(2), arr[i + 1]]]) : acc), []));
  const seed = Number(args.seed), ticks = Number(args.ticks || 3000), every = Number(args.every || 5);
  const lay = makeLayout(seed);
  const server = new ScreepsServer();
  await server.world.reset();
  for (const room of ROOMS) {
    const t = new TerrainMatrix();
    for (let x = 0; x < 50; x++) for (let y = 0; y < 50; y++) if (lay.grid[x][y] !== 'plain') t.set(x, y, lay.grid[x][y]);
    await server.world.addRoom(room);
    await server.world.setTerrain(room, t);
    await server.world.addRoomObject(room, 'controller', ...lay.controller, { level: 0 });
    for (const s of lay.sources) await server.world.addRoomObject(room, 'source', ...s, { energy: 3000, energyCapacity: 3000, ticksToRegeneration: 300 });
  }
  for (let i = 0; i < PLAYERS.length; i++) {
    const code = fs.readFileSync(path.join(__dirname, 'bots', PLAYERS[i] + '.js'), 'utf8');
    await server.world.addBot({ username: PLAYERS[i], room: ROOMS[i], x: lay.spawn[0], y: lay.spawn[1], modules: { main: code } });
  }
  fs.mkdirSync(path.dirname(args.out), { recursive: true });
  const out = fs.createWriteStream(args.out);
  out.write(JSON.stringify({ layout: { grid: lay.grid, spawn: lay.spawn, controller: lay.controller, sources: lay.sources }, seed, ticks }) + '\n');
  const snap = async (tick) => {
    const row = { tick, rooms: {} };
    for (const p of SHOW) {
      const objs = await server.world.roomObjects(ROOMS[PLAYERS.indexOf(p)]);
      const ctrl = objs.find((o) => o.type === 'controller');
      row.rooms[p] = {
        points: points(ctrl), level: ctrl.level || 0,
        creeps: objs.filter((o) => o.type === 'creep').map((o) => [o.x, o.y, (o.store && o.store.energy) || 0]),
        structures: objs.filter((o) => !['creep', 'controller', 'source'].includes(o.type)).map((o) => [o.x, o.y, o.type]),
      };
    }
    out.write(JSON.stringify(row) + '\n');
  };
  await server.start();
  for (let i = 0; i < ticks; i++) { await server.tick(); if ((i + 1) % every === 0) await snap(i + 1); }
  const scores = {};
  for (let i = 0; i < PLAYERS.length; i++) {
    const ctrl = (await server.world.roomObjects(ROOMS[i])).find((o) => o.type === 'controller');
    scores[PLAYERS[i]] = points(ctrl);
  }
  out.write(JSON.stringify({ result: true, seed, ticks, scores }) + '\n');
  out.end();
  console.log(JSON.stringify({ seed, ticks, scores }));
  server.stop();
  setTimeout(() => process.exit(0), 500);
})().catch((e) => { console.error(e); process.exit(1); });
