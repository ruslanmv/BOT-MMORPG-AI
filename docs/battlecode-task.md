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
