# Zero-K: can our bot survive waves of aliens?

Started 2026-12-26 by the AI Video Studio session (agreed with BOT: this game is worked on there). Dev only.

[Zero-K](https://zero-k.info/) is a free robot strategy game (code GPL-2.0 or later). It has a survival mode: waves of aliens attack
the base, stronger every minute, and after about an hour a queen comes. All matches are local and offline, one computer player
against the game's own waves. Nothing goes online and no account is used.

## Our bot

`devtools/zerok_survivor/survivor.lua` plays as a normal player through the game's local add-ons ("widgets"). It sees only what
a player sees. It builds mines, power, builders and guns, mostly on the side the aliens come from.

It is a program with rules, not a neural network. About 17 numbers in it (how many guns of each type, how far out, how much power,
...) can be improved by practice. Honest label: **"our own bot: rules + numbers learned from practice"**.

## Rule for the final test (written before any practice, 2026-12-26)

- Level: the game's **Chicken: Normal**. Map: TitanDuel 2.2. Practice uses only seeds 1-99 and 1000-1999.
- Freeze: the sha256 of `survivor.lua` and of the numbers file is written here before the final.
- Final, once: seeds **5001-5010**, at most **30 game minutes** each. The commander's team is still alive at 30:00 = survived.
  A broken match (no result) is repeated once with the same seed and reported.
- Comparison on the same seeds: CAI, the AI that ships with the game.
- **PASS if our bot survives at least 6 of 10, and more than CAI.**
- The result is published as it is, also when it fails. Surviving 30 minutes is not winning: the queen comes later. We say so.

## Log

- 2026-12-26: Zero-K v1.14.12.6 runs without a graphics card (engine 2026.09.03): 6 game minutes in 22 seconds, about 4.6-4.9 GB of
  memory, so at most two matches at a time.
- CAI on Normal, seeds 12-15: overrun after 10.9, 30.0, 7.4 and 7.5 minutes. On Hard once: 5.8 minutes.
- Our first version: too few guns when the first wave came at minute 3; a third of the mines lost by minute 4, then no metal left.
- What practice taught us so far (Normal, 3-4 practice seeds each, average minutes survived, 30 at most):
  - first version 9.6; it built 36 solar panels where about 10 are enough, because the game reports power income after sharing it. Counting
    panels instead: 15.4.
  - recycling alien eggs for metal made no clear difference (10.8, high spread).
  - builders run home when aliens are close, and the first guns stand packed around the base: **20.1, never below 18**.
- `train.py` practises on seeds 1000-1007.
