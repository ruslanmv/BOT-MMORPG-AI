"""From a game's name to a profile for teaching its model: the game's own wiki, saved with WebClone, answers what the model must
know (dev only; the owner asked for it on 2026-12-28).

    python devtools/game_knowledge/game_brief.py "Genshin Impact" [--build] [--out .dev-data/game_knowledge]

--build saves (or refreshes) the wiki first with WebClone (it follows each site's robots.txt and speed limits; keep the files on a
big drive with WEBCLONE_KB_DIR). Then the brief asks the wiki about controls, movement, fighting, skills, enemies, things to
gather, staying alive and first quests, and writes:
  brief.json  the passages with their links and licence, plus what the trainer can use directly: the keys the wiki names, the
              smallest action space of the app that holds them, and which kinds of lessons fit (walk, gather, fight, quests)
  brief.md    the same in plain words for a person
Both stay in .dev-data: wiki text belongs to its writers and never goes into the repository, a model or a public dataset.
A site that says its pages are not for AI (ai-input=no) gives no passages here (the app's bridge decides that).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from bot_mmorpg.plugins.knowledge.bridge import Knowledge  # noqa: E402

TOPICS = (
    ("controls", "controls keyboard mouse keys default keybindings"),
    ("movement", "sprint jump climb glide swim movement stamina"),
    ("fighting", "combat normal attack charged attack dodge"),
    ("skills", "elemental skill elemental burst ability cooldown"),
    ("enemies", "enemies common enemies level weakness"),
    ("gathering", "gathering materials where to find resources"),
    ("staying_alive", "healing food health revive"),
    ("quests", "beginner first quest tutorial"),
)
KEY = re.compile(
    r"\b(W|A|S|D|E|Q|F|R|X|Z|Space|Shift|Ctrl|Tab|Esc|LMB|RMB|Left Click|Right Click|Mouse)\b"
)
# smallest app action space that holds what the wiki says the game needs (src/bot_mmorpg/config/action_mapping.py)
SPACES = (("basic", {"move"}), ("standard", {"move", "jump"}), ("combat", {"move", "jump", "attack", "skill"}), ("extended", set()))  # fmt: skip


def needs(keys: set, found: dict) -> set:
    n = {"move"} if keys & {"W", "A", "S", "D"} or found.get("movement") else set()
    if "Space" in keys or found.get("movement"):
        n.add("jump")
    if found.get("fighting") or keys & {"LMB", "Left Click"}:
        n.add("attack")
    if found.get("skills") or keys & {"E", "Q"}:
        n.add("skill")
    return n


def space_for(n: set) -> str:
    for name, holds in SPACES:
        if not holds or n <= holds:
            return name
    return "extended"


def brief(game: str, k: Knowledge) -> dict:
    kb = next((x for x in k.status().get("wikis", []) if game.lower() in str(x.get("name", "")).lower() or game.lower() in str(x.get("title", "")).lower()), None)  # fmt: skip
    name = (kb or {}).get("name") or game
    found, keys = {}, set()
    for topic, question in TOPICS:
        hits = k.for_bots(name, question, 3) or []
        found[topic] = [
            {
                "title": h.get("title"),
                "url": h.get("url"),
                "text": str(h.get("text", ""))[:600],
            }
            for h in hits
        ]
        if topic == "controls":
            for h in hits:
                keys |= set(KEY.findall(str(h.get("text", ""))))
    n = needs(keys, found)
    lessons = [x for x, t in (("walk A to B", "movement"), ("gather", "gathering"), ("fight", "fighting"), ("quests", "quests")) if found.get(t)]  # fmt: skip
    return {"game": game, "knowledge_base": name, "licence": (kb or {}).get("license"), "keys_named": sorted(keys),
            "needs": sorted(n), "action_space": space_for(n), "lessons_that_fit": lessons, "topics": found}  # fmt: skip


def markdown(b: dict) -> str:
    out = [f"# {b['game']}: what its model must know", "", f"Action space: **{b['action_space']}** (needs: {', '.join(b['needs']) or 'none found'}).",
           f"Keys the wiki names: {', '.join(b['keys_named']) or 'none found'}.", f"Lessons that fit: {', '.join(b['lessons_that_fit']) or 'none found'}.",
           f"Source: the game's wiki (licence: {b['licence'] or 'see each page'}); name the wiki when you share anything.", ""]  # fmt: skip
    for topic, hits in b["topics"].items():
        out += [
            f"## {topic.replace('_', ' ').title()}",
            *(f"- [{h['title']}]({h['url']})" for h in hits),
            "",
        ]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("game")
    ap.add_argument(
        "--build",
        action="store_true",
        help="save or refresh the wiki first (can take minutes)",
    )
    ap.add_argument("--out", type=Path, default=ROOT / ".dev-data" / "game_knowledge")
    a = ap.parse_args(argv)
    k = Knowledge()
    if not k.python():
        print(
            json.dumps(
                {
                    "ok": False,
                    "why": "WebClone is not installed: see docs/game-knowledge.md",
                }
            )
        )
        return 2
    if a.build:
        k.build(a.game)
    b = brief(a.game, k)
    folder = a.out / re.sub(r"[^a-z0-9]+", "-", a.game.lower()).strip("-")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "brief.json").write_text(
        json.dumps(b, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (folder / "brief.md").write_text(markdown(b), encoding="utf-8")
    print(json.dumps({k2: b[k2] for k2 in ("game", "action_space", "needs", "keys_named", "lessons_that_fit")} | {"folder": str(folder)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
