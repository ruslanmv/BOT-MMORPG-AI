"""Suggest a Smart Base for a game before the plan is approved (never during training)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from .cache import list_bases
from .schemas import NETWORKS

# Free test games and their family; unknown games fall back to universal.
GAME_FAMILY = {
    "stk": "racing", "supertuxkart": "racing", "metadrive": "racing",
    "carracing": "racing", "highway": "racing",
    "flightgear": "flying", "lunar": "flying", "pyflyt": "flying",
    "flare": "rpg", "nethack": "rpg", "kaz": "rpg",
    "luanti": "openworld", "crafter": "openworld", "miniworld": "openworld",
    "vizdoom": "shooter",
}  # fmt: skip


def _gain(entry: Dict[str, Any]) -> float:
    try:
        return float((entry.get("benchmark") or {}).get("mean_gain", 0.0))
    except (TypeError, ValueError):
        return 0.0


def suggest(
    premium_root,
    architecture: str,
    family: Optional[str] = None,
    game: Optional[str] = None,
) -> Dict[str, Any]:
    """{"base_model": ref or None, "reason": ...}. None means: train from zero."""
    fam = family or GAME_FAMILY.get((game or "").lower())
    net = NETWORKS.get(architecture)
    ok = [
        b
        for b in list_bases(premium_root)
        if "ref" in b and b["architecture"] == architecture
    ]
    if net is None or not ok:
        return {
            "base_model": None,
            "reason": "no compatible Smart Base installed: train from zero",
        }

    def best(entries):
        # newest version first among equals, then the measured transfer gain
        return max(entries, key=lambda b: (_gain(b), int(b["ref"]["version"][1:])))

    same = [b for b in ok if b["family"] == fam]
    uni = [b for b in ok if b["family"] == "universal"]
    pick = None
    if same and uni:
        pick = best(same) if _gain(best(same)) >= _gain(best(uni)) else best(uni)
    else:
        pick = best(same or uni) if (same or uni) else None
    if pick is None:
        return {
            "base_model": None,
            "reason": f"no {fam or 'matching'} or universal Smart Base: train from zero",
        }
    why = f"{pick['family']} base {pick['ref']['version']}"
    if fam and pick["family"] != fam:
        why += (
            f" (measured better than the {fam} base)"
            if same
            else f" (no {fam} base yet)"
        )
    return {"base_model": pick["ref"], "reason": why, "family": pick["family"]}
