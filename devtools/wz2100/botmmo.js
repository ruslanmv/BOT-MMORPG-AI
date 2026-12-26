// BotMMO: our own Warzone 2100 skirmish AI (docs/wz2100-own-ai.md). Rule-based, written by us.
// Trucks build the base and grab oil, labs research a short priority list, factories make trucks then the best tank
// design available, and the army attacks the compared opponent's base once it is big enough; it defends when attacked.
// BOTMMO_IDLE (set by the runner's 'idle' baseline) makes it do nothing.

const B_OIL = "OilResource";
const B_LAB = "A0ResearchFacility";
const B_POWER = "A0PowerGenerator";
const B_FACTORY = "A0LightFactory";
const B_DERRICK = "A0ResourceExtractor";
const B_HQ = "A0CommandCentre";
const B_RESEARCH = [
	"R-Struc-PowerModuleMk1", "R-Wpn-MG1Mk1", "R-Struc-Power-Upgrade01", "R-Vehicle-Prop-Halftracks", "R-Wpn-MG2Mk1",
	"R-Wpn-MG-Damage01", "R-Defense-Tower01", "R-Vehicle-Body05", "R-Wpn-MG3Mk1", "R-Struc-Power-Upgrade01b",
	"R-Struc-Factory-Module", "R-Wpn-MG-Damage02", "R-Struc-Research-Module", "R-Struc-Power-Upgrade02",
	"R-Wpn-Rocket05-MiniPod", "R-Wpn-Rocket01-LtA-T", "R-Vehicle-Metals01", "R-Wpn-MG-Damage03", "R-Struc-Power-Upgrade03",
	"R-Vehicle-Body11", "R-Wpn-Rocket-Damage01", "R-Vehicle-Metals02", "R-Wpn-MG-ROF01", "R-Wpn-Rocket-ROF01",
];
const B_BODIES = ["Body11ABT", "Body5REC", "Body1REC"];      // python, cobra, viper
const B_PROPS = ["HalfTrack", "wheeled01"];
const B_WEAPONS = ["Rocket-LtA-T", "MG3Mk1", "Rocket-Pod", "MG2Mk1", "MG1Mk1"];
const B_MAX_LABS = 3, B_MAX_FACTORIES = 4, B_MIN_TRUCKS = 6, B_ATTACK_SIZE = 14;
const B_CYBORG = "A0CyborgFactory";
var idle = false;

function opponent() { return me === 1 ? 2 : 1; }  // the other compared AI (slot 0 is a third team)
function base() { return startPositions[me]; }
function built(stat) { return enumStruct(me, stat).filter(function (s) { return s.status === BUILT; }); }
function trucks() { return enumDroid(me, DROID_CONSTRUCT); }
function army() { return enumDroid(me).filter(function (d) { return d.droidType === DROID_WEAPON || d.droidType === DROID_CYBORG; }); }
function busy(d) { return d.order === DORDER_BUILD || d.order === DORDER_HELPBUILD; }
function first(list, ok) { for (var i = 0; i < list.length; i++) if (ok(list[i])) return list[i]; return null; }

function buildNearBase(truck, stat) {
	if (!isStructureAvailable(stat, me)) return false;
	var b = base(), at = pickStructLocation(truck, stat, b.x, b.y, 0);
	return at ? orderDroidBuild(truck, DORDER_BUILD, stat, at.x, at.y) : false;
}

const B_SAFE_OIL = 40;  // tiles from our base; farther oil only while the army is out
const B_TOWER = "GuardTower1";
function grabOil(truck) {
	var b = base();
	var oils = enumFeature(ALL_PLAYERS, B_OIL).filter(function (o) {
		// first 3 min: every truck rushes the oil; later only near oil unless the army is out
		return gameTime < 180000 || attacking || distBetweenTwoPoints(b.x, b.y, o.x, o.y) <= B_SAFE_OIL;
	}).sort(function (a, c) {
		return distBetweenTwoPoints(truck.x, truck.y, a.x, a.y) - distBetweenTwoPoints(truck.x, truck.y, c.x, c.y);
	});
	var o = oils[0];  // enumFeature only lists oil nobody has built on yet
	return o ? orderDroidBuild(truck, DORDER_BUILD, B_DERRICK, o.x, o.y) : false;
}

function guardDerrick(truck) {  // one guard tower next to each derrick far from the base
	if (!isStructureAvailable(B_TOWER, me)) return false;
	var b = base(), towers = enumStruct(me, B_TOWER);
	var d = first(enumStruct(me, B_DERRICK), function (x) {
		return distBetweenTwoPoints(b.x, b.y, x.x, x.y) > 12 &&
			!first(towers, function (w) { return distBetweenTwoPoints(w.x, w.y, x.x, x.y) < 4; });
	});
	if (!d) return false;
	var at = pickStructLocation(truck, B_TOWER, d.x, d.y, 0);
	return at ? orderDroidBuild(truck, DORDER_BUILD, B_TOWER, at.x, at.y) : false;
}

function useTrucks() {
	var ts = trucks(), i = 0;
	ts.forEach(function (t) {
		if (busy(t)) return;
		i++;
		var labs = enumStruct(me, B_LAB).length, facs = enumStruct(me, B_FACTORY).length;
		var gens = enumStruct(me, B_POWER).length, ders = enumStruct(me, B_DERRICK).length;
		if (i % 2 === 1 && (gameTime > 180000 || i === 1)) {  // half the trucks build the base (one during the oil rush)
			if (gens * 4 < ders + 1 && buildNearBase(t, B_POWER)) return;
			if (facs < 1 && buildNearBase(t, B_FACTORY)) return;
			if (labs < 2 && buildNearBase(t, B_LAB)) return;
			if (facs < B_MAX_FACTORIES && buildNearBase(t, B_FACTORY)) return;
			if (facs < 5 && playerPower(me) > 500 && buildNearBase(t, B_FACTORY)) return;
			if (labs < B_MAX_LABS && gameTime > 480000 && buildNearBase(t, B_LAB)) return;  // 3rd lab after 8 min
			if (enumStruct(me, B_CYBORG).length < 1 && buildNearBase(t, B_CYBORG)) return;
			var mod = first(built(B_FACTORY), function (f) { return f.modules < 1; });
			if (mod && isStructureAvailable("A0FacMod1", me) && orderDroidBuild(t, DORDER_BUILD, "A0FacMod1", mod.x, mod.y)) return;
			var pm = first(built(B_POWER), function (p) { return p.modules < 1; });
			if (pm && isStructureAvailable("A0PowMod1", me) && orderDroidBuild(t, DORDER_BUILD, "A0PowMod1", pm.x, pm.y)) return;
		}
		if (grabOil(t)) return;
		guardDerrick(t);
	});
}

function useLabs() {
	built(B_LAB).forEach(function (lab) {
		if (!structureIdle(lab)) return;
		var next = first(B_RESEARCH, function (r) { var x = getResearch(r); return x && !x.done && !x.started; });
		if (next && pursueResearch(lab, next)) return;
		var any = enumResearch();
		if (any.length) pursueResearch(lab, any[0].name);
	});
}

function best(list) { return first(list, function (c) { return componentAvailable(c); }); }

function useFactories() {
	built(B_FACTORY).forEach(function (f) {
		if (!structureIdle(f)) return;
		if (trucks().length < B_MIN_TRUCKS) {
			buildDroid(f, "Truck", best(B_BODIES) || "Body1REC", best(B_PROPS) || "wheeled01", "", "", "Spade1Mk1");
			return;
		}
		var w = best(B_WEAPONS);
		if (w) buildDroid(f, "Tank", best(B_BODIES) || "Body1REC", best(B_PROPS) || "wheeled01", "", "", w);
	});
}

function target() {
	var e = opponent();
	var s = enumStruct(e).sort(function (a, c) {
		var b = base();
		return distBetweenTwoPoints(b.x, b.y, a.x, a.y) - distBetweenTwoPoints(b.x, b.y, c.x, c.y);
	});
	var key = first(s, function (x) { return x.stattype === FACTORY || x.stattype === HQ; });
	return key || s[0] || null;
}

var attacking = false;
function useArmy() {
	var a = army(), b = base();
	if (!attacking && a.length >= B_ATTACK_SIZE) attacking = true;       // go as one group
	if (attacking && a.length < B_ATTACK_SIZE / 2) attacking = false;    // too few left: regroup at home
	var t = attacking ? target() : null;
	var ders = enumStruct(me, B_DERRICK), home = b;  // when home, wait at the middle of our oil fields
	if (ders.length) home = {x: Math.round(ders.reduce(function (s2, d) { return s2 + d.x; }, 0) / ders.length),
	                         y: Math.round(ders.reduce(function (s2, d) { return s2 + d.y; }, 0) / ders.length)};
	a.forEach(function (d) {
		if (t) { if (d.order !== DORDER_SCOUT) orderDroidLoc(d, DORDER_SCOUT, t.x, t.y); }
		else if (distBetweenTwoPoints(d.x, d.y, home.x, home.y) > 6 && d.order !== DORDER_ATTACK) orderDroidLoc(d, DORDER_SCOUT, home.x, home.y);
	});
}

function useCyborgs() {
	built(B_CYBORG).forEach(function (f) {
		if (!structureIdle(f)) return;
		var w = first(["CyborgRocket", "CyborgChaingun"], function (c) { return componentAvailable(c); });
		if (w) buildDroid(f, "Cyborg", "CyborgLightBody", "CyborgLegs", "", "", w);
	});
}

function report() {
	debug("BOTMMO t=" + Math.round(gameTime / 1000) + " power=" + playerPower(me) + " trucks=" + trucks().length +
		" derricks=" + enumStruct(me, B_DERRICK).length + " gens=" + enumStruct(me, B_POWER).length + " labs=" + enumStruct(me, B_LAB).length +
		" facs=" + enumStruct(me, B_FACTORY).length + " army=" + army().length + " oilfree=" + enumFeature(ALL_PLAYERS, B_OIL).length);
}

function tick() {
	if (idle) return;
	if (gameTime % 60000 < 1000) report();
	useTrucks();
	useLabs();
	useFactories();
	useCyborgs();
	useArmy();
}

function eventAttacked(victim, attacker) {
	if (idle || !attacker || attacker.player === me) return;
	army().forEach(function (d) {
		if (distBetweenTwoPoints(d.x, d.y, victim.x, victim.y) < 14) orderDroidObj(d, DORDER_ATTACK, attacker);
	});
}

function eventStartLevel() {
	idle = (typeof BOTMMO_IDLE !== "undefined") && BOTMMO_IDLE;
	debug("BOTMMO start player " + me + (idle ? " (idle baseline)" : ""));
	setTimer("tick", 1000);
}
