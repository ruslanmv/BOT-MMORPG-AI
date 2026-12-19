# MIT Battlecode 2026 — first task: beat the example bot (written before any test, 2026-12-19)

Battlecode 2026 (MIT, https://battlecode.org/): the official scaffold
(`battlecode/battlecode26-scaffold`, engine 1.2.4 from Battlecode's own package server) runs whole
matches headless here with `./gradlew run`. Local only; entering the online competition needs the
owner's OK and the competition's eligibility rules.

Game facts used (engine constants): each team starts with 2,500 cheese and one rat king, which
eats 2 cheese per round and loses health without it (so an unfed king starves around round
1,250-1,300). A match is won by killing every enemy rat king; at round 2,000 by more points, then
more robots alive, then more cheese, then a coin flip.

## Players
- `examplefuncsplayer` (the scaffold's example bot: walks forward, turns at walls).
- `botmmo` (ours): the king builds rats while cheese allows; rats pick up cheese, bring it back to
  the king, and bite enemy rats and kings in reach.

## Games
Every map is played twice, once on each side (A and B). **Score:** wins of `botmmo`.
- Design maps (to build and tune `botmmo`): the 33 maps not listed below.
- **Final test maps, run once** (after `botmmo` is frozen, its hash written here first):
  averyfineline, cheesefarm, evileye, jail, knifefight, minimaze, pipes, rift, thunderdome,
  whereisthecheese (10 maps × 2 sides = 20 games).

## Pass rule (pre-declared)
`botmmo` wins **≥ 18 of the 20** final games, and **none** of those counted wins is a coin flip
("won arbitrarily").

## Design progress (design maps only; no final-test map played) — 2026-12-19
Each row: 8 design maps × both sides = 16 games vs `examplefuncsplayer`.

| Version | Wins | What changed / what we learned |
|---|---|---|
| v1 | 11 (2 coin flips) | King spent its cheese on rats; on cheese-poor maps it starved first (round 1,250) |
| v2 | 8 | Half the rats hunted the enemy king at map-mirror spots: no kills, less cheese, starved at 1,220 |
| v3 | 9 | Spend only profit (stay above the "no income" line); rats camp at cheese mines |
| v4 | **11** (0 coin-flip wins) | Rats never saw their king (vision is a cone): king now writes its spot to the shared array; blocked rats dig dirt |
| v5 | 12 (2 coin flips → **10** clean) | Early pack of 6, half hunt with shared enemy-king sightings: real kills (round 719, 894) but the pack's cost makes the king starve earlier on cheese-poor maps (cheesebottles, canyoudig ~1,270) |
| v6 | 11 (2 coin flips → 9 clean) | 2 starters (one hunts), profit-only growth, dig only from profit: no better |
| v7 | 11 (0 coin-flip wins) | v4 + shared mine spots (rats squeak their mine to the king, the king keeps the nearest in the shared array, rats without a mine go there): same 11, losses on the same maps (cheesebottles, closeup, canyoudig) |

Best so far: **v4** (11 clean wins of 16); `devtools/battlecode/botmmo/RobotPlayer.java` is back to v4.
Still below the final-test bar (18 of 20). The cheese-poor maps (cheesebottles, canyoudig) and
closeup decide it. Sharing mine spots (v7) did not change them: on those maps the king starves
around round 1,300 whatever the rats do, so the next idea is to win earlier (a real attack on the
enemy king before round ~1,000) rather than to gather more cheese.

How matches are decided here: an unfed king starves at about round 1,310 (2,500 cheese ÷ 2 per
round, then health), so a team that earns back more than it spends outlives the example bot.
Still losing: cheesebottles and canyoudig (our king starves at 1,300) and closeup (coin flips).
Not yet ready for the final test (rule: 18 of 20). Matches: `./gradlew run -PteamA=… -PteamB=…
-Pmaps=…` in the scaffold; `./gradlew build` also compiles tests and hit Maven Central 429, `run` does not.
