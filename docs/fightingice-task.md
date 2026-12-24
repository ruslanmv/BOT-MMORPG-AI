# DareFightingICE — our fighting-game AI (feasibility, 2026-12-24; no rule or final yet)

DareFightingICE 6.3 (Ritsumeikan University's fighting game made for AI competitions, IEEE CoG; Java 17+), downloaded from
the official GitHub releases into `.dev-data/sims/fightingice/` (never redistributed). **Rights:** the game repository has
no licence file, so it counts as research-only for publishing (local work fine; nothing public without the owner). The
Python client `pyftg` is MIT.

## What works (2026-12-24)
- Headless: `xvfb-run ... java -cp "FightingICE.jar:./lib/*:./lib/lwjgl/*:./lib/lwjgl/natives/linux/amd64/*:./lib/grpc/*"
  Main --limithp 400 400 --fastmode --disable-window --mute --grey-bg --grpc-auto` (it still needs a display; a game is 3
  rounds; results in `log/point/*.csv`, replays in `log/replay/`).
- Our Python AI connects with **pyftg 2.1.1** (released the same day as the game; 2.3 does not talk to 6.3) through the
  gRPC gateway on port 50051: `devtools/fightingice/probe.py` (walk forward, kick when close) played a full game vs the
  built-in `MctsAi23i` (the 2023 competition's MCTS AI, shipped in `data/ai/`).
- Built-in AI vs itself (fast mode): 3 close rounds (HP left 322/330, 267/372, 345/362).

## Open before a rule is written
- The probe **won all 3 rounds** vs MctsAi23i (95/0, 26/0, 12/0 HP), which is not believable for a 2-rule bot. Likely the
  MCTS AI gets too little thinking time with our setup (fast mode / remote control). Check first: MctsAi23i vs a
  do-nothing AI and vs itself through the same gRPC path, and with and without `--fastmode`; only then pick the opponent
  and write the pass rule (characters ZEN / GARNET / LUD; new seeds for the final; sides swapped).
