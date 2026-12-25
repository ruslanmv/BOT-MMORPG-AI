// Baseline "random": the same builder unit, but it places affordable random blocks near the core.
// (Rhino picks the decimal version of Rand.random(a, b), so whole numbers are made here; the first version never built.)
var BOT = {team: Team.sharded, n: 0, unit: null, rng: new Rand(Number(BOT_SEED))};
BOT.whole = function(a, b){ return a + Math.floor(BOT.rng.nextDouble() * (b - a + 1)); };
BOT.core = function(){ var cs = Vars.state.teams.cores(BOT.team); return cs.isEmpty() ? null : cs.first(); };
BOT.step = function(){
  var c = BOT.core(); if (!c) return;
  if (BOT.unit == null || BOT.unit.dead) BOT.unit = UnitTypes.alpha.spawn(BOT.team, c.x, c.y);
  if (BOT.unit.plans.size > 0) return;
  var blocks = [Blocks.conveyor, Blocks.duo, Blocks.mechanicalDrill, Blocks.copperWall];
  var b = blocks[BOT.whole(0, 3)];
  if (c.items.get(Items.copper) < 40) return;
  for (var k = 0; k < 20; k++){
    var x = c.tileX() + BOT.whole(-10, 10), y = c.tileY() + BOT.whole(-10, 10), r = BOT.whole(0, 3);
    if (Build.validPlace(b, BOT.team, x, y, r)) { BOT.unit.addBuild(new BuildPlan(x, y, r, b)); return; }
  }
};
Events.run(Trigger.update, function(){ if (++BOT.n % 60 == 0) { try { BOT.step(); } catch (e) { Log.info("BOT error " + e); } } });
"random bot loaded";
