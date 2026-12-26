# Beyond All Reason: our Tank Commander against the game's own AI

Started 2026-12-25 by the AI Video Studio session (agreed with BOT: this game is worked on there). It is separate from
`docs/bar-task.md`, which tunes a profile of BARb, the AI that ships with the game.

Beyond All Reason (BAR) is a free robot-war strategy game (code GPL; https://www.beyondallreason.info/). All matches are
local and offline, one computer player against another. Nothing goes online and no account is used.

## Our bot

`devtools/bar_commander/commander.lua` plays one side as a normal player, through the game's official add-ons ("widgets";
the game has an option that allows widgets which control units). It sees only what a player sees: its own sight and radar.
It builds mines, energy, factories and gun towers, collects wrecks, makes light and heavy tanks, and decides when to
gather, attack and retreat.

It is a program with rules, not a neural network. About 25 numbers in it (how big the first attack is, how many towers,
when to retreat, ...) are improved by practice matches: `train.py` tries many sets and keeps what wins.
Honest label: **"our own bot: rules + numbers learned from practice matches"**.

## Rule for the final test (written before the final test and before practice was finished)

- Opponent: the game's own AI BARb at **medium** level, same army (Armada) on both sides.
- Map: Red Comet Remake 1.8. Practice uses only seeds 1-99 and 1000-1999.
- Freeze: the sha256 of `commander.lua` and of the numbers file is written here before the final.
- Final, once: seeds **5001-5020** (20 new wars). Odd and even seeds swap the start positions. 30 game-minutes each;
  a war without a winner after that counts as not won. A broken match is repeated once with the same seed and reported.
- **PASS if our bot wins at least 12 of 20 (60 %)**, and more than the comparison: the same bot with the first numbers
  chosen by hand (before practice), on the same 20 seeds.
- The result is published as it is, also when it fails. Easy and hard level are played as extra information, 10 wars each,
  and cannot change the verdict.

## Log

- 2026-12-25: BAR runs in the cloud sandbox without a graphics card (engine 2026.09.03, game test-32347-d46b6e9):
  about 15 times real speed, about 4.5 GB of memory per match, so three at a time.
- First version: beat SimpleAI in 10.2 minutes (seed 2), lost to BARb medium.
- Fixed after looking at the logs: (1) the game's own helper makes new builders follow the factory, so ours never looked for
  mines; (2) too many solar panels early (930 metal) while a 50-metal mine pays for itself in about 20 seconds;
  (3) attacks started again seconds after a retreat; (4) wrecks were not collected.
- After that, one of three openings beat BARb medium on seed 2 in 12.0 minutes. One win is not a result: practice decides.

## Practice notes (2026-12-26, practice seeds only; the final has not been run)
What each idea did against BARb medium. Eight wars is a small sample: a difference of one or two wins means nothing.

| Idea | Won | What we learned |
|---|---|---|
| Tanks only | 0 of 15 | The medium AI trades better in fights; many of our mines fall to its scouts |
| 10 bombers at the enemy commander (search, 6 rounds) | best set 7 of 12 | Winning = removing the commander, not the army |
| More builders and energy | 2 of 8 and 2 of 8 | No help |
| Bombs held until the commander is seen, flight round the map edge, scout flies along | 3-4 of 8 | Planes arrive together now; one pass of 8 is too weak |
| Gunships (8 to 20 planned; 16 and 20 tested) | 1 of 16 | Cheaper, but shot down before they finish |
| **14 bombers** | 4 of 8 | All 4 strikes worked; the losses came before the bombers were ready |
| 14 bombers, fewer tanks | 4 of 8 | 2 of 6 strikes failed |
| More gun towers and energy with it | 0 of 8 | No strike was ever ready in time |

Against BARb easy: 3 of 3. Against BARb hard: 2 of 3 at first, then 0 of 6, so the early wins were luck.
Practice wars stopped at 20 minutes, the final allows 30: the next search uses full 30-minute wars.

## Freeze for the final (2026-12-26, written before the first final war)
- Practice with full 30-minute wars: 90 wars of search, then the best three sets on 10 fresh practice wars each
  (seeds 1500-1509): 6, **7** and 6 of 10. The set with 7 is frozen (10 of 14 in all its practice wars).
- `commander.lua` sha256 `bc75a0bcdced18a8bdd8908cee4693849dca943f425ae7ee90bcb374057f63b4`
- `final/numbers.json` sha256 `72ea908012dfa4bbfeba206c2a25654851118a0472a5eefc1bedfe2bf765c677`
- comparison `final/first_numbers.json` sha256 `889847fda18cf94a5b1fce98a4a8d60615b30c5e9800c31f8350a7699075d3ba` (hand-chosen numbers of the first
  version; no air force, no guns at the base, because that version had none)
- Seeds 5001-5020, 30 minutes, BARb medium, run once for each.

## Final result (2026-12-26, run once): PASS
| Player | Wins against BARb medium, seeds 5001-5020 |
|---|---|
| **Our bot, frozen** | **13 of 20** |
| Same bot with the first hand-chosen numbers (no air force) | 2 of 20 |

- Broken wars: 0 and 0. First start position 6 of 10, second 7 of 10.
- A win takes 12.0 minutes in the middle (10.6 to 18.7).
- Files: `devtools/bar_commander/final/ours.jsonl`, `comparison.jsonl`.
- Limits: one map, one opponent, one army. It wins by one plan (about 13 bombers at the enemy commander), not by better
  tank fights: in most wars it loses more than it destroys. It is a program with learned numbers, not a neural network.
- With 20 wars the true win rate is uncertain: 13 of 20 fits anything from about 41 % to 85 % (95 % interval).
