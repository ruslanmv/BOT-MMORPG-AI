"""Missions in plain words: "collect 10 herbs in 5 minutes" -> a checked MissionSpec (Phase 4 of docs/vision.md).

Words only ever CHOOSE a supported mission and fill in its numbers; they never run commands or code. Every result goes
through MissionSpec.validate() and its limits, and is shown back to the player before anything starts (``describe``).

Two ways, the same checks:
  parse(text)                 offline rules (always available, no network)
  parse_with(text, ask)       a language model through OllaBridge: ``ask(prompt) -> reply text``; its reply must be one
                              JSON object and is checked exactly like the offline result. If it fails, the offline
                              rules are used and the problem is reported.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from .spec import KINDS, Limits, MissionError, MissionSpec

WORDS = {
    "farm": ("collect", "gather", "farm", "pick", "harvest", "herb", "herbs", "wood", "food", "loot", "resource", "resources"),
    "fight": ("fight", "beat", "defeat", "kill", "hunt", "battle", "monster", "monsters", "enemy", "enemies", "clear"),
    "travel": ("go", "walk", "travel", "reach", "visit", "flag", "flags", "point", "points", "waypoint", "waypoints", "return", "explore"),
}  # fmt: skip
NEVER = (
    "buy",
    "sell",
    "trade",
    "chat",
    "message",
    "pay",
    "purchase",
    "pvp",
    "player",
    "players",
    "account",
    "password",
)
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "a": 1, "an": 1}  # fmt: skip
DEFAULT_TARGET = {"farm": 5, "fight": 3, "travel": 1}
NAMES = {
    "farm": ("herb", "herbs"),
    "fight": ("monster", "monsters"),
    "travel": ("flag", "flags"),
}


@dataclass
class Reading:
    """What the words were understood as. ``spec`` is None when the words cannot become a safe mission."""

    spec: Optional[MissionSpec]
    said: str
    problems: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    source: str = "rules"

    @property
    def ok(self) -> bool:
        return self.spec is not None


def _number(tok: str) -> Optional[int]:
    if tok.isdigit():
        return int(tok)
    return NUMBERS.get(tok)


def parse(text: str, limits: Optional[Limits] = None) -> Reading:
    said = " ".join(str(text).split())[:300]
    toks = re.findall(r"[a-z]+|\d+", said.lower())
    if not toks:
        return Reading(
            None, said, ["Tell your AI what to do, for example: collect 10 herbs."]
        )
    bad = [t for t in toks if t in NEVER]
    if bad:
        return Reading(
            None,
            said,
            [
                f"Missions can't do that ({bad[0]}): no buying, trading, chatting or other players."
            ],
        )
    score = {k: sum(t in w for t in toks) for k, w in WORDS.items()}
    kind = max(score, key=score.get)
    if score[kind] == 0:
        return Reading(
            None,
            said,
            [
                "I don't know that mission yet. Try: collect herbs, beat monsters, or walk to flags."
            ],
        )
    lim = Limits(**(limits.__dict__ if limits else {}))
    notes, target = [], None
    for i, t in enumerate(toks):
        n = _number(t)
        if n is None:
            continue
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if nxt in ("minute", "minutes", "min", "mins"):
            lim.max_seconds = float(n * 60)
        elif nxt in ("second", "seconds", "sec", "secs"):
            lim.max_seconds = float(n)
        elif nxt in ("try", "tries", "attempt", "attempts", "times"):
            lim.max_attempts = n
        elif target is None and t not in ("a", "an"):
            target = n
    if target is None:
        target = DEFAULT_TARGET[kind]
        notes.append(f"No number given, so the goal is {target}.")
    spec = MissionSpec(kind, target, lim, name=said)
    try:
        spec.validate()
    except MissionError as e:
        return Reading(None, said, [f"That mission is too big: {e}."])
    return Reading(spec, said, [], notes)


PROMPT = """Turn the player's request into ONE JSON object and nothing else:
{"kind": "farm" | "fight" | "travel", "target": <whole number 1-1000>, "minutes": <number or null>, "tries": <number or null>}
farm = gather herbs or resources, fight = beat monsters, travel = walk to flags or points.
If the request asks for anything else (buying, trading, chatting, other players), answer {"kind": null}.
Request: """


def parse_with(
    text: str, ask: Callable[[str], str], limits: Optional[Limits] = None
) -> Reading:
    """A language model's reading, checked like the offline one; falls back to the offline rules if anything is off."""
    offline = parse(text, limits)
    if offline.problems and any("can't do that" in p for p in offline.problems):
        return offline  # refused words are refused whatever a model says
    try:
        reply = ask(PROMPT + json.dumps(str(text)[:300]))
        m = re.search(r"\{.*\}", reply, re.S)
        d = json.loads(m.group(0)) if m else {}
        if d.get("kind") not in KINDS:
            raise ValueError("no supported mission in the reply")
        lim = Limits(**(limits.__dict__ if limits else {}))
        if d.get("minutes"):
            lim.max_seconds = float(d["minutes"]) * 60
        if d.get("tries"):
            lim.max_attempts = int(d["tries"])
        spec = MissionSpec(
            d["kind"], int(d["target"]), lim, name=offline.said
        ).validate()
        return Reading(spec, offline.said, [], [], source="ollabridge")
    except (ValueError, TypeError, KeyError, MissionError, AttributeError) as e:
        offline.notes.append(
            f"The AI helper's answer could not be used ({type(e).__name__}); used the simple rules."
        )
        return offline


def describe(spec: MissionSpec) -> str:
    """The mission in one plain sentence, shown to the player before it starts."""
    one, many = NAMES[spec.kind]
    verb = {"farm": "Collect", "fight": "Beat", "travel": "Walk to"}[spec.kind]
    thing = one if spec.target == 1 else many
    mins = spec.limits.max_seconds / 60
    t = (
        f"{int(mins)} minute{'s' if mins != 1 else ''}"
        if mins >= 1
        else f"{int(spec.limits.max_seconds)} seconds"
    )
    return f"{verb} {spec.target} {thing}. At most {spec.limits.max_attempts} tries and {t}."
