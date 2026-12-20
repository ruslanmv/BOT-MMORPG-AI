// BOT-MMORPG-AI Pokemon Showdown player (hand-written, no learning). See docs/showdown-task.md.
// Reads the simulator's battle log to know the opposing Pokemon in play, then scores moves by
// base power x same-type bonus x type matchup x accuracy, and switches when a benched Pokemon
// would do much more damage. Local simulator only; never used on public servers.
const { BattlePlayer } = require('pokemon-showdown/dist/sim/battle-stream');
const { Dex } = require('pokemon-showdown');

const speciesOf = (details) => details.split(',')[0].trim();

function moveScore(moveId, myTypes, oppTypes, myStats, oppSpecies) {
  const m = Dex.moves.get(moveId);
  if (!m.exists) return 0;
  if (m.category === 'Status' || !m.basePower) return 1; // keep status moves as a last resort
  if (oppTypes && !Dex.getImmunity(m.type, oppTypes)) return 0;
  const eff = oppTypes ? Math.pow(2, Dex.getEffectiveness(m.type, oppTypes)) : 1;
  const stab = myTypes.includes(m.type) ? 1.5 : 1;
  const acc = m.accuracy === true ? 1 : m.accuracy / 100;
  // v3: the game's damage formula with our real stat, the opponent's level and its estimated defence
  // (random battles use 85 EVs / 31 IVs), as a share of the opponent's estimated max HP
  if (myStats && oppSpecies) {
    const bs = Dex.species.get(String(oppSpecies)).baseStats;
    const L = oppSpecies.level || 80, myL = myStats.level || 80;
    const est = (b) => Math.floor(((2 * b + 31 + 21) * L) / 100) + 5;
    const hp = Math.floor(((2 * bs.hp + 31 + 21) * L) / 100) + L + 10;
    const A = m.category === 'Physical' ? myStats.atk : myStats.spa;
    const D = m.category === 'Physical' ? est(bs.def) : est(bs.spd);
    const dmg = (((2 * myL) / 5 + 2) * m.basePower * (A / D)) / 50 + 2;
    return (dmg * stab * eff * acc) / hp * 100; // % of the opponent's HP per hit
  }
  return m.basePower * stab * eff * acc;
}

// how hard the opponent's own types (its likely main attacks) hit a defender with these types
function threat(oppTypes, defTypes) {
  if (!oppTypes) return 1;
  return Math.max(...oppTypes.map((t) => (Dex.getImmunity(t, defTypes) ? Math.pow(2, Dex.getEffectiveness(t, defTypes)) : 0)));
}

class SmartPlayer extends BattlePlayer {
  constructor(stream) { super(stream); this.oppSpecies = null; this.side = null; }
  receiveLine(line) {
    super.receiveLine(line);
    this.trackHp(line);
    const m = line.match(/^\|(?:switch|drag|replace)\|(p[12])a: [^|]*\|([^|]*)/);
    if (m && this.side && m[1] !== this.side) {
      this.oppSpecies = speciesOf(m[2]); this.oppHp = 100;
      const lv = m[2].match(/, L(\d+)/); this.oppLevel = lv ? +lv[1] : 100;
    }
  }
  trackHp(line) {
    const d = line.match(/^\|-(?:damage|heal)\|(p[12])a: [^|]*\|(\d+)\/(\d+)/);
    if (d && this.side && d[1] !== this.side) this.oppHp = (100 * +d[2]) / +d[3];
  }
  receiveError(error) {
    if (/Unavailable choice|Invalid choice/.test(error.message) && this.fallback) {
      const f = this.fallback; this.fallback = 'default'; return this.choose(f);
    }
    throw error;
  }
  oppTypes() { return this.oppSpecies ? Dex.species.get(this.oppSpecies).types : null; }
  best(mon, moves) {
    const types = Dex.species.get(speciesOf(mon.details)).types;
    let best = { score: -1, idx: 0 };
    const all = [];
    moves.forEach((mv, i) => { if (mv.disabled) return; const lv = mon.details.match(/, L(\d+)/); const st = { ...mon.stats, level: lv ? +lv[1] : 100 };
      const opp = this.oppSpecies ? Object.assign(new String(this.oppSpecies), { level: this.oppLevel }) : null;
      const s = moveScore(mv.id || mv, types, this.oppTypes(), st, opp);
      all.push({ score: s, idx: i, id: mv.id || mv }); if (s > best.score) best = { score: s, idx: i, id: mv.id || mv }; });
    // v4: if several moves should knock the opponent out, prefer the one that moves first, then accuracy
    const hp = this.oppHp == null ? 100 : this.oppHp;
    const ko = all.filter((x) => x.score >= hp * 1.1 && x.score > 1);
    if (ko.length > 1) {
      const key = (x) => { const mv = Dex.moves.get(x.id); return [mv.priority || 0, mv.accuracy === true ? 101 : mv.accuracy]; };
      ko.sort((a, b) => { const ka = key(a), kb = key(b); return kb[0] - ka[0] || kb[1] - ka[1]; });
      return { ...ko[0], score: best.score };
    }
    return best;
  }
  bench(req) {
    return req.side.pokemon.map((p, j) => ({ p, j })).filter(({ p }) => !p.active && !p.condition.endsWith(' fnt'))
      .map(({ p, j }) => ({ slot: j + 1, score: this.best(p, p.moves.map((id) => ({ id }))).score,
        threat: threat(this.oppTypes(), Dex.species.get(speciesOf(p.details)).types) }))
      .sort((a, b) => b.score - a.score);
  }
  receiveRequest(req) {
    this.side = req.side && req.side.id;
    if (req.wait) return;
    if (req.teamPreview) return this.choose('default');
    if (req.forceSwitch) { const b = this.bench(req); return this.choose(b.length ? `switch ${b[0].slot}` : 'pass'); }
    const act = req.active[0];
    const me = req.side.pokemon.find((p) => p.active);
    const pick = this.best(me, act.moves);
    this.fallback = `move ${pick.idx + 1}`; // used if a switch is refused (hidden trapping)
    const b = act.trapped || act.maybeTrapped ? [] : this.bench(req);
    const hp = (() => { const [a, z] = me.condition.split(' ')[0].split('/').map(Number); return z ? a / z : 0; })();
    const myThreat = threat(this.oppTypes(), Dex.species.get(speciesOf(me.details)).types);
    if (b.length) {
      // offensive switch: a teammate hits much harder
      if (b[0].score > Math.max(2 * pick.score, 1.2 * (b[0].score > 0 ? 1 : 0)) && pick.score < 0.6 * b[0].score && hp > 0.3) return this.choose(`switch ${b[0].slot}`);
      // defensive switch: we are hit super-effectively; a teammate resists and can still hit back
      const safe = b.filter((x) => x.threat <= 0.5 && x.score >= 0.7 * pick.score);
      if (myThreat >= 2 && hp > 0.5 && safe.length) return this.choose(`switch ${safe[0].slot}`);
    }
    let choice = `move ${pick.idx + 1}`;
    if (act.canTerastallize && me.teraType && Dex.moves.get(pick.id).type === me.teraType) choice += ' terastallize';
    this.choose(choice);
  }
}

class MaxPowerPlayer extends BattlePlayer {
  receiveRequest(req) {
    if (req.wait) return;
    if (req.teamPreview) return this.choose('default');
    if (req.forceSwitch) { const j = req.side.pokemon.findIndex((p) => !p.active && !p.condition.endsWith(' fnt')); return this.choose(j >= 0 ? `switch ${j + 1}` : 'pass'); }
    const moves = req.active[0].moves;
    let bi = 0, bp = -1;
    moves.forEach((mv, i) => { if (mv.disabled) return; const p = Dex.moves.get(mv.id).basePower || 0; if (p > bp) { bp = p; bi = i; } });
    this.choose(`move ${bi + 1}`);
  }
}

module.exports = { SmartPlayer, MaxPowerPlayer, moveScore };
