// BOT-MMORPG-AI Mindustry bot v11 "miner" (docs/mindustry-task.md). Runs in the server's own JavaScript console.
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
// v8: carry copper by hand from the core to empty turrets, as players do: take a stack next to the core (never more than
// the unit can hold), fly over, drop it in next to the turret. Nothing is moved from a distance.
BOT.go = function(x, y){ var ctl = BOT.unit.controller(); if (ctl.command != UnitCommand.moveCommand) ctl.command = UnitCommand.moveCommand; ctl.commandPosition(new Vec2(x, y)); };
BOT.near = function(b){ return BOT.unit.within(b, Vars.itemTransferRange + b.block.size * 4); };
BOT.emptyDuo = function(){
  var best = null, bd = 1e9, c = BOT.core();
  Vars.state.teams.get(BOT.team).buildings.each(function(b){
    if (b.block != Blocks.duo || b.totalAmmo > 2 || !b.within(c, 240)) return;
    var d = b.dst2(BOT.unit); if (d < bd) { bd = d; best = b; }
  });
  return best;
};
BOT.deliver = function(){  // true while it is busy carrying
  var u = BOT.unit, c = BOT.core(), t = BOT.emptyDuo();
  if (!t) return false;
  if (u.stack.item != Items.copper || u.stack.amount < 6){
    var take = Math.min(u.type.itemCapacity, BOT.copper() - 10);
    if (take < 12) return false;
    BOT.go(c.x, c.y);  // also leaves mining mode: a mining unit next to the core puts every stack straight back
    u.mineTile = null;  // v10: the last mined tile stays set after the command changes, and the stack still went back
    if (!BOT.near(c)) return true;
    c.removeStack(Items.copper, take); u.clearItem(); u.addItem(Items.copper, take); BOT.taken = (BOT.taken || 0) + take; return true;
  }
  if (!BOT.near(t)) { BOT.go(t.x, t.y); return true; }
  var n = t.acceptStack(Items.copper, u.stack.amount, u);
  if (n > 0) { t.handleStack(Items.copper, n, u); u.stack.amount -= n; BOT.fed = (BOT.fed || 0) + 1; }
  return n > 0;
};
BOT.ringDuo = function(){
  var c = BOT.core(), cx = c.tileX(), cy = c.tileY();
  for (var r = 4; r <= 9; r++) for (var a = 0; a < 16; a++){
    var x = cx + Math.round(r * Math.cos(a * Math.PI / 8)), y = cy + Math.round(r * Math.sin(a * Math.PI / 8));
    if ((x + y) % 2 == 0 && BOT.free(x, y, Blocks.duo)) { BOT.plan(x, y, 0, Blocks.duo); return true; }  // gaps stay open for conveyors
  }
  return false;
};
BOT.cost = function(b){ var n = 0; for (var i = 0; i < b.requirements.length; i++) if (b.requirements[i].item == Items.copper) n += b.requirements[i].amount; return n; };
// v11: a half-built block with no copper left kept the unit waiting forever instead of mining. Now it puts the plans
// aside after 3 seconds without copper, mines, and comes back when it can pay.
BOT.later = []; BOT.broke = 0;
BOT.setAside = function(){
  var ps = BOT.unit.plans;
  if (ps.size == 0 || BOT.copper() >= 5) { BOT.broke = 0; return; }
  if (++BOT.broke < 3) return;
  while (ps.size > 0) { var q = ps.removeFirst(); BOT.later.push([q.x, q.y, q.rotation, q.block]); }
  BOT.broke = 0;
};
BOT.resume = function(){
  if (BOT.later.length == 0) return false;
  var q = BOT.later[0];
  if (BOT.copper() < Math.min(BOT.cost(q[3]) + 5, 60)) return true;  // save up first
  BOT.later.shift();
  if (Build.validPlace(q[3], BOT.team, q[0], q[1], q[2])) BOT.unit.addBuild(new BuildPlan(q[0], q[1], q[2], q[3]));
  return true;
};
BOT.step = function(){
  if (!BOT.core() || !BOT.ensureUnit()) return;
  BOT.setAside();
  // enemies on the map, or copper to spare: first fill the empty turrets
  BOT.busy = BOT.unit.plans.size == 0 && (Vars.state.enemies > 0 || BOT.copper() >= 150) && BOT.deliver();
  if (BOT.busy) return;
  // v7: with nothing to build, the unit mines copper itself with the game's own "mine" command, as players do
  var ctl = BOT.unit.controller(), want = BOT.unit.plans.size > 0 ? UnitCommand.moveCommand : UnitCommand.mineCommand;
  if (ctl.command != want) { ctl.command = want; if (want == UnitCommand.mineCommand) ctl.setStance(ItemUnitStance.getByItem(Items.copper)); }
  if (BOT.unit.plans.size > 0) {  // fly to the building site when it is out of reach
    var pl = BOT.unit.plans.first();
    if (!BOT.unit.within(pl, 160)) ctl.commandPosition(new Vec2(pl.drawx(), pl.drawy()));
    return;
  }
  if (BOT.resume()) return;
  var cu = BOT.copper();
  // v5: one duo at the first copper line's router before anything else: two early units kill an unguarded core
  if (!BOT.firstDuo && BOT.drills >= 1 && BOT.routers.length > 0){
    if (cu < 35) return;
    BOT.firstDuo = true;
    if (BOT.addDuoAtRouter()) return;
  }
  // v6: rebuild what the enemy destroyed (the team's own list of broken blocks), as a player does
  var broken = Vars.state.teams.get(BOT.team).plans;
  if (broken.size > 0 && cu >= Math.min(BOT.cost(broken.first().block) + 5, 60)){ var bp = broken.removeFirst(); if (String(bp.block.name).indexOf("scrap") == 0) return; BOT.unit.addBuild(new BuildPlan(bp.x, bp.y, bp.rotation, bp.block)); return; }
  // economy first (4 drills, or fewer when no more ore is in reach), then spend: a duo whenever affordable, a new router when the sides are full, else a drill
  BOT.buys = BOT.buys || 0;
  var drillTurn = BOT.buys % 3 == 2 && BOT.drills < BOT.maxDrills && BOT.noDrill < 3;
  if ((BOT.drills >= 4 || BOT.noDrill >= 3) && !drillTurn && BOT.routers.length > 0 && cu >= 35){
    if (BOT.addDuoAtRouter()) { BOT.buys++; return; }
    if (cu >= 38 && BOT.newRouter()) return;
    // v4: no router side left: a duo fed straight by a copper drill
    for (var q = 0; q < BOT.copperDrills.length; q++){ var cd = BOT.copperDrills[q], u = BOT.duoNear(cd[0], cd[1]); if (u) { BOT.plan(u[0], u[1], 0, Blocks.duo); BOT.buys++; return; } }
  }
  // v8: copper to spare and no fed place left: a turret in a ring around the core, filled by hand
  if (cu >= 120 && (BOT.drills >= 4 || BOT.noDrill >= 3) && BOT.ringDuo()) return;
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
BOT.listener = function(){ if (++BOT.n % (BOT.busy ? 10 : BOT.every) == 0) { try { BOT.step(); } catch (e) { Log.info("BOT error " + e); } } };
Events.run(Trigger.update, BOT.listener);
"miner bot v11 loaded";
