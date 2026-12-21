# Battlesnake — local feasibility (2026-12-19)

Battlesnake is a free online game made for bots: each snake is a small web server that answers
`/move` with up, down, left or right (official API). Bots are the point of the game.

Local setup (no public server, nothing online):
- Official open-source engine (`BattlesnakeOfficial/rules`, AGPL-3.0) built with Go's module proxy:
  `GOPATH=<dir> go install github.com/BattlesnakeOfficial/rules/cli/battlesnake@latest`
  (direct GitHub downloads are blocked here; Go's module proxy works). Binary ~15 MB.
- Our test snakes: `devtools/battlesnake/snakes.py` (Python standard library, HTTP on 127.0.0.1):
  `random` and `safe` (any move that does not hit a wall or a body).
- `battlesnake play -n A -u http://127.0.0.1:8001 -n B -u http://127.0.0.1:8002 -r <seed> -o game.jsonl`
  plays a whole game in a few hundredths of a second; the last line of the output file holds
  `winnerName` / `isDraw`. Seeds make games repeatable on the engine side.

Next (after Screeps): a scored task with the rule written first (our snake vs `safe` and `random`
over many seeds, on new seeds for the final test). Entering the public Battlesnake arena needs a
public address for the bot and the owner's OK.
