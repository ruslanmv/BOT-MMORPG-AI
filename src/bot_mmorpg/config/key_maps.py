"""MMORPG key maps: turn the keys and mouse a player held in one frame into the app's MMORPG actions (multi-label).

The action lists already exist in ``action_mapping`` ("extended": 73 actions with skills, combat, targeting, camera and
UI; "combat": 48). Each action has a default key (``ActionDefinition.key_binding``). Players rebind keys, so a game key
map can override any action's key, unbind it, or say that the camera only turns while a mouse button is held.

    km = KeyMap.for_space("extended", overrides={"skill_1": "Q", "use_item": None}, camera_button="RMB")
    vec = km.encode({"W", "Shift", "1"}, mouse_raw)        # multi-hot, len(km.actions)

Rules (written so a frame always gets the same labels):
  * Movement: only one direction, the longest W/A/S/D combination held (W+A is forward-left), as in collect_data.
  * A key that is part of a longer active combination does not also fire its own action (Shift+1 is skill_shift_1,
    not skill_1 and sprint as well).
  * Two actions bound to the same key: the first in the action list keeps it, the later one is unbound unless the
    game key map gives it a key (``ambiguous`` lists these so the owner can decide).
  * Mouse: LMB/RMB/MMB from the button fields, ScrollUp/ScrollDown from the scroll sign, MouseX-/+ and MouseY-/+ when
    the frame's movement is larger than ``camera_threshold`` (share of the window), optionally only while
    ``camera_button`` is held. ``RMB_hold`` counts as RMB.
  * ``idle`` is on when nothing else is.
Key names match ``key_binding`` ("Space", "Shift", "Ctrl", "Alt", "Tab", "Escape", "F1", "`", ...).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .action_mapping import ActionCategory, get_action_space

#: mouse block order (mouse_capture.MouseState.to_array): x, y, dx, dy, vx, vy, lmb, rmb, mmb, scroll
_DX, _DY, _LMB, _RMB, _MMB, _SCROLL = 2, 3, 6, 7, 8, 9
MOUSE_TOKENS = {
    "LMB",
    "RMB",
    "MMB",
    "ScrollUp",
    "ScrollDown",
    "MouseX-",
    "MouseX+",
    "MouseY-",
    "MouseY+",
}
_ALIASES = {"RMB_hold": "RMB", " ": "Space", "\b": "Backspace"}


def _keys_of(binding: Optional[str]) -> Tuple[str, ...]:
    """'Shift+1' -> ('Shift', '1'); a trailing '+' belongs to the key ('MouseX+', 'Ctrl+MouseY+')."""
    if not binding:
        return ()
    parts, keys = binding.split("+"), []
    for part in parts:
        if part == "" and keys:  # the '+' of 'MouseX+' split off
            keys[-1] += "+"
        elif part:
            keys.append(part)
    return tuple(_ALIASES.get(k, k) for k in keys)


@dataclass
class KeyMap:
    space: str
    actions: List[str]
    bindings: Dict[str, Tuple[str, ...]]
    categories: Dict[str, ActionCategory]
    camera_button: Optional[str] = None
    camera_threshold: float = 0.002
    ambiguous: List[Tuple[str, str, str]] = field(default_factory=list)

    @classmethod
    def for_space(
        cls,
        space: str = "extended",
        overrides: Optional[Mapping[str, Optional[str]]] = None,
        camera_button: Optional[str] = None,
        camera_threshold: float = 0.002,
    ) -> "KeyMap":
        cfg = get_action_space(space)
        overrides = dict(overrides or {})
        names = [a.name for a in cfg.actions]
        unknown = set(overrides) - set(names)
        if unknown:
            raise ValueError(
                f"key map names actions that {space!r} does not have: {sorted(unknown)}"
            )
        bindings: Dict[str, Tuple[str, ...]] = {}
        owner: Dict[Tuple[str, ...], str] = {}
        ambiguous = []
        for a in cfg.actions:
            keys = (
                _keys_of(overrides[a.name])
                if a.name in overrides
                else _keys_of(a.key_binding)
            )
            if keys and keys in owner and a.name not in overrides:
                ambiguous.append((a.name, "+".join(keys), owner[keys]))
                keys = ()
            if keys:
                owner.setdefault(keys, a.name)
            bindings[a.name] = keys
        return cls(space, names, bindings, {a.name: a.category for a in cfg.actions}, camera_button,
                   camera_threshold, ambiguous)  # fmt: skip

    @classmethod
    def load(cls, path: Path) -> "KeyMap":
        """A game key map file: {"space": "extended", "bindings": {"skill_1": "Q"}, "camera_button": "RMB"}."""
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.for_space(d.get("space", "extended"), d.get("bindings"), d.get("camera_button"),
                             float(d.get("camera_threshold", 0.002)))  # fmt: skip

    def keys_needed(self) -> List[str]:
        """Every keyboard key some action uses (what the recorder has to watch)."""
        return sorted(
            {
                k
                for keys in self.bindings.values()
                for k in keys
                if k not in MOUSE_TOKENS
            }
        )

    def held_tokens(
        self, keys: Iterable[str], mouse_raw: Optional[Sequence[float]]
    ) -> Set[str]:
        held = {_ALIASES.get(k, k) for k in keys}
        if mouse_raw is not None and len(mouse_raw) >= 10:
            if mouse_raw[_LMB] > 0.5:
                held.add("LMB")
            if mouse_raw[_RMB] > 0.5:
                held.add("RMB")
            if mouse_raw[_MMB] > 0.5:
                held.add("MMB")
            if mouse_raw[_SCROLL] > 0:
                held.add("ScrollUp")
            elif mouse_raw[_SCROLL] < 0:
                held.add("ScrollDown")
            if self.camera_button is None or self.camera_button in held:
                t = self.camera_threshold
                if mouse_raw[_DX] < -t:
                    held.add("MouseX-")
                elif mouse_raw[_DX] > t:
                    held.add("MouseX+")
                if mouse_raw[_DY] < -t:
                    held.add("MouseY-")
                elif mouse_raw[_DY] > t:
                    held.add("MouseY+")
        return held

    def active(
        self, keys: Iterable[str], mouse_raw: Optional[Sequence[float]] = None
    ) -> List[str]:
        held = self.held_tokens(keys, mouse_raw)
        hits = [
            n
            for n in self.actions
            if self.bindings[n] and all(k in held for k in self.bindings[n])
        ]
        # movement: one direction only, the longest combination
        moves = [n for n in hits if self.categories[n] == ActionCategory.MOVEMENT
                 and set(self.bindings[n]) <= {"W", "A", "S", "D"}]  # fmt: skip
        if moves:
            best = max(moves, key=lambda n: len(self.bindings[n]))
            hits = [n for n in hits if n not in moves or n == best]
        # a key used inside a longer active combination does not fire its own action
        sets = {n: set(self.bindings[n]) for n in hits}
        hits = [n for n in hits if not any(sets[n] < sets[m] for m in hits if m != n)]
        if not hits and "idle" in self.actions:
            hits = ["idle"]
        return hits

    def encode(
        self, keys: Iterable[str], mouse_raw: Optional[Sequence[float]] = None
    ) -> List[int]:
        on = set(self.active(keys, mouse_raw))
        return [1 if n in on else 0 for n in self.actions]
