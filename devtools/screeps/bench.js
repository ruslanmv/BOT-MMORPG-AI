// Screeps colony-growth benchmark (docs/screeps-economy-task.md). Dev only, local server only.
//   node bench.js --seeds 1-5 --ticks 1000 --out ../../.dev-data/sims/runs/screeps-design.jsonl
const fs = require('fs');
const path = require('path');
const { ScreepsServer, TerrainMatrix } = require('screeps-server-mockup');

let PLAYERS = ['idle', 'naive', 'planner']; // --players adds e.g. planner2 (a file in bots/)
const ROOMS = ['W1N1', 'W5N5', 'W9N9', 'W13N13', 'W17N17']; // far apart; every room is sealed by edge walls
const CONTROLLER_LEVELS = { 1: 200, 2: 45000, 3: 135000, 4: 405000, 5: 1215000, 6: 3645000, 7: 10935000 };

function rng(seed) { // mulberry32
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

function makeLayout(seed) {
  for (let attempt = 0; attempt < 50; attempt++) {
    const r = rng(seed * 7919 + attempt);
    const g = [...Array(50)].map(() => Array(50).fill('plain'));
    for (let i = 0; i < 50; i++) { g[0][i] = g[49][i] = g[i][0] = g[i][49] = 'wall'; }
    const blob = (kind, n, rmax) => { for (let k = 0; k < n; k++) {
      const cx = 3 + Math.floor(r() * 44), cy = 3 + Math.floor(r() * 44), rad = 1 + Math.floor(r() * rmax);
      for (let x = cx - rad; x <= cx + rad; x++) for (let y = cy - rad; y <= cy + rad; y++)
        if (x > 0 && x < 49 && y > 0 && y < 49 && (x - cx) ** 2 + (y - cy) ** 2 <= rad * rad) g[x][y] = kind; } };
    blob('wall', 14, 4); blob('swamp', 10, 4);
    const plain = (x, y) => g[x] && g[x][y] === 'plain';
    const pickTile = (minX, maxX) => { for (let k = 0; k < 500; k++) {
      const x = minX + Math.floor(r() * (maxX - minX)), y = 4 + Math.floor(r() * 42);
      if (plain(x, y)) return [x, y]; } return null; };
    const spawn = pickTile(5, 45); if (!spawn) continue;
    const far = (p, q, lo, hi) => { const d = Math.max(Math.abs(p[0] - q[0]), Math.abs(p[1] - q[1])); return d >= lo && d <= hi; };
    const objs = [];
    for (let k = 0; k < 400 && objs.length < 3; k++) {
      const t = pickTile(3, 47); if (!t) break;
      if (far(t, spawn, 7, 25) && objs.every((o) => far(t, o, 4, 99))) objs.push(t);
    }
    if (objs.length < 3) continue;
    // reachability from the spawn (walls block, swamps slow)
    const seen = new Set([spawn.join()]); const q = [spawn];
    while (q.length) { const [x, y] = q.shift(); for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      const nx = x + dx, ny = y + dy, key = nx + ',' + ny;
      if (!seen.has(key) && g[nx] && g[nx][ny] && g[nx][ny] !== 'wall') { seen.add(key); q.push([nx, ny]); } } }
    const reach = (p) => { for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) if ((dx || dy) && seen.has((p[0] + dx) + ',' + (p[1] + dy))) return true; return false; };
    if (!objs.every(reach)) continue;
    return { grid: g, spawn, controller: objs[0], sources: [objs[1], objs[2]], attempt };
  }
  throw new Error('no layout for seed ' + seed);
}

function points(ctrl) {
  let p = ctrl.progress || 0;
  for (let l = 1; l < (ctrl.level || 0); l++) p += CONTROLLER_LEVELS[l];
  return p;
}

async function runSeed(seed, ticks) {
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
    const bot = await server.world.addBot({ username: PLAYERS[i], room: ROOMS[i], x: lay.spawn[0], y: lay.spawn[1], modules: { main: code } });
    if (process.env.BENCH_LOG === PLAYERS[i]) bot.on('console', (logs) => logs.forEach((l) => console.error(PLAYERS[i] + ': ' + l)));
  }
  await server.start();
  const t0 = Date.now();
  for (let i = 0; i < ticks; i++) await server.tick();
  const res = { seed, ticks, layout_attempt: lay.attempt, wall_s: +((Date.now() - t0) / 1000).toFixed(1), scores: {}, creeps: {} };
  for (let i = 0; i < PLAYERS.length; i++) {
    const objs = await server.world.roomObjects(ROOMS[i]);
    const ctrl = objs.find((o) => o.type === 'controller');
    res.scores[PLAYERS[i]] = points(ctrl);
    res.creeps[PLAYERS[i]] = objs.filter((o) => o.type === 'creep').length;
  }
  server.stop();
  return res;
}

function parseSeeds(s) { return s.split(',').flatMap((p) => { const [a, b] = p.split('-').map(Number); return b ? Array.from({ length: b - a + 1 }, (_, i) => a + i) : [a]; }); }

module.exports = { makeLayout, points, ROOMS, CONTROLLER_LEVELS };
if (require.main === module) (async () => {
  const args = Object.fromEntries(process.argv.slice(2).reduce((acc, v, i, arr) => (v.startsWith('--') ? acc.concat([[v.slice(2), arr[i + 1]]]) : acc), []));
  const ticks = Number(args.ticks || 1000);
  if (args.players) PLAYERS = args.players.split(',');
  for (const seed of parseSeeds(args.seeds || '1')) {
    const r = await runSeed(seed, ticks);
    console.log(JSON.stringify(r));
    if (args.out) { fs.mkdirSync(path.dirname(args.out), { recursive: true }); fs.appendFileSync(args.out, JSON.stringify(r) + '\n'); }
  }
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
