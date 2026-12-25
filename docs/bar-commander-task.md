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
