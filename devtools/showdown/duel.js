// Run battles: our SmartPlayer vs an opponent, one JSON line per battle.
// node duel.js <random|maxpower|smart> <seedA> <from> <to> [out.jsonl]   (seed = [seedA,seedA,seedA,s] for the final, [1,2,3,s] in design)
const fs = require('fs');
const { BattleStream, getPlayerStreams } = require('pokemon-showdown');
const { RandomPlayerAI } = require('pokemon-showdown/dist/sim/tools/random-player-ai');
const { SmartPlayer, MaxPowerPlayer } = require('./bot');

const [opp, seedA, from, to, out] = process.argv.slice(2);
const OPP = { random: RandomPlayerAI, maxpower: MaxPowerPlayer, smart: SmartPlayer };

async function battle(s) {
  const streams = getPlayerStreams(new BattleStream());
  const oursFirst = s % 2 === 1; // our bot plays p1 on odd seeds, p2 on even seeds
  const mk = (stream, ours) => (ours ? new SmartPlayer(stream) : new OPP[opp](stream));
  const p1 = mk(streams.p1, oursFirst), p2 = mk(streams.p2, !oursFirst);
  void p1.start(); void p2.start();
  const seed = seedA === 'design' ? [1, 2, 3, s] : [+seedA, +seedA, +seedA, s];
  let winner = null, turns = 0;
  const done = (async () => { for await (const c of streams.omniscient) {
    const w = c.match(/\|win\|(.+)/); if (w) winner = w[1].trim();
    const t = c.match(/\|turn\|(\d+)/g); if (t) turns = +t[t.length - 1].split('|')[2];
    if (turns >= 300 && !winner) { break; }
  } })();
  void streams.omniscient.write(`>start ${JSON.stringify({ formatid: 'gen9randombattle', seed })}\n>player p1 {"name":"${oursFirst ? 'ours' : 'opp'}"}\n>player p2 {"name":"${oursFirst ? 'opp' : 'ours'}"}`);
  await done;
  return { opp, seed, ours_side: oursFirst ? 'p1' : 'p2', winner, won: winner === 'ours', turns };
}

(async () => {
  let w = 0, n = 0;
  for (let s = +from; s <= +to; s++) {
    const r = await battle(s); n++; w += r.won ? 1 : 0;
    if (out) fs.appendFileSync(out, JSON.stringify(r) + '\n');
  }
  console.log(JSON.stringify({ opp, battles: n, wins: w, rate: +(w / n).toFixed(3) }));
})();
