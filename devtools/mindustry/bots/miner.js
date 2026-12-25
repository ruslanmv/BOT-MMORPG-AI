// BOT-MMORPG-AI Mindustry bot v7 "miner" (docs/mindustry-task.md). Runs in the server's own JavaScript console.
// Fair play: one builder unit (alpha, the unit a player gets, respawned at the core like a player's), normal build
// plans that cost core items. No instant builds, no free items, no map editing.
var BOT = {team: Team.sharded, every: 60, n: 0, unit: null, reserved: {}, drills: 0, log: [], routers: [], trunk: [], copperDrills: [], maxDrills: 14, firstDuo: false, noDrill: 0};
BOT.core = function(){ var cs = Vars.state.teams.cores(BOT.team); return cs.isEmpty() ? null : cs.first(); };
BOT.key = function(x, y){ return x + "," + y; };
BOT.free = function(x, y, block){ return !BOT.reserved[BOT.key(x, y)] && Build.validPlace(block, BOT.team, x, y, 0); };
BOT.copper = function(){ var c = BOT.core(); return c ? c.items.get(Items.copper) : 0; };
BOT.plan = function(x, y, rot, block){ BOT.unit.addBuild(new BuildPlan(x, y, rot, block)); BOT.reserved[BOT.key(x, y)] = 1; };
BOT.ensureUnit = function(){
  if (BOT.unit != null && !BOT.unit.dead) return true;
  var c = BOT.core(); if (!c) return false;
  BOT.unit = UnitTypes.alpha.spawn(BOT.team, c.x, c.y); return true;
};
BOT.oreUnder = function(x, y, ore){ var n = 0; for (var i = 0; i < 2; i++) for (var j = 0; j < 2; j++){ var t = Vars.world.tile(x+i, y+j); if (t && t.overlay() == ore) n++; } return n; };
BOT.drillFree = function(x, y){ for (var i = 0; i < 2; i++) for (var j = 0; j < 2; j++) if (BOT.reserved[BOT.key(x+i, y+j)]) return false; return Build.validPlace(Blocks.mechanicalDrill, BOT.team, x, y, 0); };
BOT.findDrill = function(ore){
  var c = BOT.core(), cx = c.tileX(), cy = c.tileY(), best = null, bd = 1e9;
  for (var dx = -22; dx <= 22; dx++) for (var dy = -22; dy <= 22; dy++){
    var x = cx + dx, y = cy + dy, d = Math.abs(dx) + Math.abs(dy);
    if (d < 4 || d >= bd || BOT.oreUnder(x, y, ore) < 3 || !BOT.drillFree(x, y)) continue;
    best = [x, y]; bd = d;
  }
  return best;
};
// shortest conveyor path from the drill's edge to the core (or into an existing conveyor of ours)
BOT.path = function(x0, y0){
  var c = BOT.core(), cx = c.tileX(), cy = c.tileY(), D = [[1,0],[0,1],[-1,0],[0,-1]];
  var start = [[x0-1,y0],[x0-1,y0+1],[x0+2,y0],[x0+2,y0+1],[x0,y0-1],[x0+1,y0-1],[x0,y0+2],[x0+1,y0+2]];
  var prev = {}, q = [], seen = {};
  start.forEach(function(s){ if (BOT.free(s[0], s[1], Blocks.conveyor)){ q.push(s); seen[BOT.key(s[0], s[1])] = 1; prev[BOT.key(s[0], s[1])] = null; } });
  var goal = null, into = null, steps = 0;
  while (q.length && steps < 4000){
    var p = q.shift(); steps++;
    for (var r = 0; r < 4; r++){
      var nx = p[0] + D[r][0], ny = p[1] + D[r][1], t = Vars.world.tile(nx, ny);
      if (!t) continue;
      var b = t.build;
      if (b != null && b.team == BOT.team && (b.block == c.block || b.block == Blocks.conveyor)){ goal = p; into = r; BOT.toCore = (b.block == c.block); break; }
      var k = BOT.key(nx, ny);
      if (seen[k] || !BOT.free(nx, ny, Blocks.conveyor)) continue;
      seen[k] = 1; prev[k] = p; q.push([nx, ny]);
    }
    if (goal) break;
  }
  if (!goal) return null;
  var path = [[goal[0], goal[1], into]], cur = goal;
  while (prev[BOT.key(cur[0], cur[1])] != null){
    var pp = prev[BOT.key(cur[0], cur[1])];
    var dx = cur[0] - pp[0], dy = cur[1] - pp[1];
    path.unshift([pp[0], pp[1], dx == 1 ? 0 : dy == 1 ? 1 : dx == -1 ? 2 : 3]); cur = pp;
  }
  return path;
};
BOT.duoNear = function(x0, y0){
  var cand = [[x0-1,y0-1],[x0+2,y0-1],[x0-1,y0+2],[x0+2,y0+2],[x0-1,y0],[x0+2,y0+1],[x0,y0+2],[x0+1,y0-1]];
  for (var i = 0; i < cand.length; i++) if (BOT.free(cand[i][0], cand[i][1], Blocks.duo)) return cand[i];
  return null;
};
BOT.addDuoAtRouter = function(){
  var D = [[1,0],[0,1],[-1,0],[0,-1]];
  for (var k = 0; k < BOT.routers.length; k++){ var r = BOT.routers[k];
    for (var d = 0; d < 4; d++){ var nx = r[0] + D[d][0], ny = r[1] + D[d][1]; if (BOT.free(nx, ny, Blocks.duo)) { BOT.plan(nx, ny, 0, Blocks.duo); return true; } } }
  return false;
};
// v3: when every router side is taken, turn a trunk conveyor (>= 3 tiles from other routers) into a new router
BOT.newRouter = function(){
  var best = null;
  Vars.state.teams.get(BOT.team).buildings.each(function(b){
    if (best || b.block != Blocks.conveyor) return;
    var x = b.tileX(), y = b.tileY(), near = false;
    for (var k = 0; k < BOT.routers.length; k++) if (Math.abs(BOT.routers[k][0] - x) + Math.abs(BOT.routers[k][1] - y) < 3) near = true;
    if (near) return;
    var D = [[1,0],[0,1],[-1,0],[0,-1]], free = 0;
    for (var d = 0; d < 4; d++) if (Build.validPlace(Blocks.duo, BOT.team, x + D[d][0], y + D[d][1], 0)) free++;
    if (free >= 2) best = [x, y, b.rotation];
  });
  if (!best) return false;
  BOT.unit.addBuild(new BuildPlan(best[0], best[1], best[2], Blocks.router)); BOT.routers.push([best[0], best[1]]); return true;
};
BOT.step = function(){
  if (!BOT.core() || !BOT.ensureUnit()) return;
  // v7: with nothing to build, the unit mines copper itself with the game's own "mine" command, as players do
  var ctl = BOT.unit.controller(), want = BOT.unit.plans.size > 0 ? UnitCommand.moveCommand : UnitCommand.mineCommand;
  if (ctl.command != want) { ctl.command = want; if (want == UnitCommand.mineCommand) ctl.setStance(ItemUnitStance.getByItem(Items.copper)); }
  if (BOT.unit.plans.size > 0) {  // fly to the building site when it is out of reach
    var pl = BOT.unit.plans.first();
    if (!BOT.unit.within(pl, 160)) ctl.commandPosition(new Vec2(pl.drawx(), pl.drawy()));
    return;
  }
  var cu = BOT.copper();
  // v5: one duo at the first copper line's router before anything else: two early units kill an unguarded core
  if (!BOT.firstDuo && BOT.drills >= 1 && BOT.routers.length > 0){
    if (cu < 35) return;
    BOT.firstDuo = true;
    if (BOT.addDuoAtRouter()) return;
  }
  // v6: rebuild what the enemy destroyed (the team's own list of broken blocks), as a player does
  var broken = Vars.state.teams.get(BOT.team).plans;
  if (broken.size > 0 && cu >= 20){ var bp = broken.removeFirst(); if (String(bp.block.name).indexOf("scrap") == 0) return; BOT.unit.addBuild(new BuildPlan(bp.x, bp.y, bp.rotation, bp.block)); return; }
  // economy first (4 drills, or fewer when no more ore is in reach), then spend: a duo whenever affordable, a new router when the sides are full, else a drill
  BOT.buys = BOT.buys || 0;
  var drillTurn = BOT.buys % 3 == 2 && BOT.drills < BOT.maxDrills && BOT.noDrill < 3;
  if ((BOT.drills >= 4 || BOT.noDrill >= 3) && !drillTurn && BOT.routers.length > 0 && cu >= 35){
    if (BOT.addDuoAtRouter()) { BOT.buys++; return; }
    if (cu >= 38 && BOT.newRouter()) return;
    // v4: no router side left: a duo fed straight by a copper drill
    for (var q = 0; q < BOT.copperDrills.length; q++){ var cd = BOT.copperDrills[q], u = BOT.duoNear(cd[0], cd[1]); if (u) { BOT.plan(u[0], u[1], 0, Blocks.duo); BOT.buys++; return; } }
  }
  if (BOT.drills >= BOT.maxDrills) return;  // v4: no endless drills while the core goes unguarded
  var ore = (BOT.drills % 3 == 2) ? Blocks.oreLead : Blocks.oreCopper;
  var d = BOT.findDrill(ore) || BOT.findDrill(Blocks.oreCopper);
  if (!d) { BOT.noDrill++; return; }
  var p = BOT.path(d[0], d[1]);
  if (!p || p.length > 30) { BOT.reserved[BOT.key(d[0], d[1])] = 1; BOT.noDrill++; return; }
  if (cu < 12 + p.length + 3) return;
  BOT.plan(d[0], d[1], 0, Blocks.mechanicalDrill);
  for (var i = 0; i < 2; i++) for (var j = 0; j < 2; j++) BOT.reserved[BOT.key(d[0]+i, d[1]+j)] = 1;
  var toCore = BOT.toCore;
  p.forEach(function(s, i){
    var last = i == p.length - 1, mid = toCore && p.length >= 8 && i == p.length - 5;
    var b = (toCore && (last || mid)) ? Blocks.router : Blocks.conveyor;
    BOT.plan(s[0], s[1], s[2], b);
    if (b == Blocks.router) BOT.routers.push([s[0], s[1]]);
  });
  if (BOT.oreUnder(d[0], d[1], Blocks.oreCopper) >= 3) BOT.copperDrills.push([d[0], d[1]]);
  BOT.drills++; BOT.buys = (BOT.buys || 0) + 1;
};
BOT.listener = function(){ if (++BOT.n % BOT.every == 0) { try { BOT.step(); } catch (e) { Log.info("BOT error " + e); } } };
Events.run(Trigger.update, BOT.listener);
"miner bot v7 loaded";
