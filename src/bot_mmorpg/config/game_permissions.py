"""What the AI tools may do with each game: one central, configurable place (owner, 2026-12-26).

Six separate abilities (``CAPABILITIES``): record, train, infer, simulate, execute, publish.
Levels: ``yes`` (always), ``ask`` (after it is switched on for that game), ``owner`` (only when the owner names that
exact game on that PC), ``no`` (never). Defaults and per-game rules live in ``game_profiles/permissions.json``; a
player or owner can add or change games in their own file (``BOTMMO_PERMISSIONS`` or
``~/.config/botmmo/permissions.json``) without changing code. Things no file can switch on are in ``NEVER``.

Stdlib only, so the stdlib-only developer tools (devtools/pc_control) can load it too.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

CAPABILITIES = ("record", "train", "infer", "simulate", "execute", "publish")
LEVELS = ("yes", "ask", "owner", "no")
NEVER = {
    "console_control": "HDMI and capture cards carry no control channel; consoles are never controlled.",
    "memory_reading": "No tool reads or changes a game's memory.",
    "anti_cheat_bypass": "Nothing works around a game's protection; if a game ignores our input, we stop.",
    "private_apps": "Browsers, chat, mail and other private apps are never seen or driven.",
    "system_shortcuts": "Alt and Windows-key shortcuts are never sent.",
}
ROOT = Path(__file__).resolve().parents[3]
BUILTIN = ROOT / "game_profiles" / "permissions.json"


class PermissionError_(ValueError):
    """A rule file is broken (unknown ability or level)."""


@dataclass(frozen=True)
class Permission:
    capability: str
    level: str
    why: str = ""
    scope: str = ""

    def allowed(self, switched_on: bool = False, owner_named: bool = False) -> bool:
        """``switched_on``: the player/owner turned this game on (ask); ``owner_named``: the owner named it exactly."""
        if self.level == "yes":
            return True
        if self.level == "ask":
            return switched_on or owner_named
        if self.level == "owner":
            return owner_named
        return False


def _user_file() -> Optional[Path]:
    env = os.environ.get("BOTMMO_PERMISSIONS")
    if env:
        return Path(env)
    p = Path.home() / ".config" / "botmmo" / "permissions.json"
    return p if p.exists() else None


def _check(rules: dict, where: str) -> None:
    for gid, g in {
        "default": rules.get("default", {}),
        **rules.get("games", {}),
    }.items():
        for k, v in g.items():
            if k in CAPABILITIES and v not in LEVELS:
                raise PermissionError_(
                    f"{where}: {gid}.{k} = {v!r}; levels are {LEVELS}"
                )


def load(builtin: Path = BUILTIN, user: Optional[Path] = None) -> dict:
    """The built-in rules, then the user's own file on top (it can add games or change levels, one field at a time)."""
    rules = json.loads(Path(builtin).read_text(encoding="utf-8"))
    _check(rules, str(builtin))
    user = user if user is not None else _user_file()
    if user is not None and Path(user).exists():
        mine = json.loads(Path(user).read_text(encoding="utf-8"))
        _check(mine, str(user))
        rules["default"] = {**rules.get("default", {}), **mine.get("default", {})}
        for gid, g in mine.get("games", {}).items():
            rules["games"][gid] = {**rules["games"].get(gid, {}), **g}
    return rules


def for_game(game_id: str, rules: Optional[dict] = None) -> Dict[str, Permission]:
    rules = rules or load()
    g = rules["games"].get(game_id, {})
    d = rules.get("default", {})
    return {
        c: Permission(c, g.get(c, d.get(c, "no")), g.get("why", ""), g.get("scope", ""))
        for c in CAPABILITIES
    }


def game_of_exe(exe: str, rules: Optional[dict] = None) -> Optional[str]:
    """Which game a program file belongs to (case does not matter), or None for an unknown program."""
    rules = rules or load()
    e = Path(exe).name.lower()
    for gid, g in rules["games"].items():
        if e in {x.lower() for x in g.get("executables", [])}:
            return gid
    return None


def can(game_id: str, capability: str, *, switched_on: bool = False, owner_named: bool = False,
        rules: Optional[dict] = None) -> bool:  # fmt: skip
    if capability in NEVER:
        return False
    if capability not in CAPABILITIES:
        raise PermissionError_(f"unknown ability {capability!r}; known: {CAPABILITIES}")
    return for_game(game_id, rules)[capability].allowed(switched_on, owner_named)


def table(rules: Optional[dict] = None) -> List[dict]:
    """Every known game with its six abilities: for docs, the connector and the app."""
    rules = rules or load()
    out = []
    for gid, g in rules["games"].items():
        p = for_game(gid, rules)
        out.append({"game_id": gid, "name": g.get("name", gid), **{c: p[c].level for c in CAPABILITIES},
                    "why": g.get("why", ""), "scope": g.get("scope", "")})  # fmt: skip
    return out
