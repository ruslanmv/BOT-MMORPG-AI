"""Publishing guardrail (owner, 2026-12-20): every game gets a rights category before anything about it
is published - models, videos, screenshots, store pages or promotion.

  🟢 distribution_eligible  rights verified for the intended model and media distribution (free/open games
                            whose code and assets allow it). Normal publishing rules apply.
  🔵 official_ai_license    the publisher provides an official AI interface and a machine-learning licence (e.g.
                            StarCraft II: Blizzard's API + AI and Machine Learning License): we may develop, train
                            and test AI models freely; publishing models, videos or promotion needs extra caution
                            (owner review per item against the licence and the publisher's video policy).
  🟡 research_only          local experiments are fine; publishing models, gameplay videos, screenshots or
                            promotion needs the owner's review (and, for franchise IP, a lawyer's review of
                            the exact material) first. Numeric research results and our own original code
                            are lower risk but still pass through the owner.
  🔴 restricted             online games whose terms forbid bots: WE never publish anything for them (no models,
                            videos, screenshots, pages or promotion). The app still works with them: players may
                            record, train and run models on their own PC at their own responsibility under the
                            game's terms. Our own sessions may train locally on recorded gameplay. They send input to such a
                            game only when the owner names it on their own PC, single player, at the owner's risk
                            (game_profiles/permissions.json, execute "owner"; CLAUDE.md), and never to competitive
                            games with anti-cheat (execute "no").

The software licence (e.g. a simulator under MIT) is recorded separately from the franchise IP (characters,
names, art, music), because an open-source simulator does not license the franchise.
This file is the single source of these rules: registry.py, public_roadmap.py, video_handoff/build_ready.py
and the connector's model_publish read it (via rights.json, written by registry.py build).
"""

from __future__ import annotations

CATEGORIES = (
    "distribution_eligible",
    "official_ai_license",
    "research_only",
    "restricted",
)
ICON = {
    "distribution_eligible": "🟢",
    "official_ai_license": "🔵",
    "research_only": "🟡",
    "restricted": "🔴",
}

# Explicit decisions. Anything not listed here falls back to `default_rights`.
OVERRIDES: dict[str, dict] = {
    # Private factory pilot, outside the fixed 100-game roadmap.
    "FooBillard++": {
        "category": "research_only",
        "software_license": "GPL-2.0-only (main code)",
        "franchise_ip": "project_or_open",
        "research_status": "local_only",
        "model_distribution": "pending_review",
        "public_screenshots": False,
        "public_gameplay": "owner_review",
        "commercial_promotion": False,
        "youtube_clearance": "owner_review",
        "reason": "The Debian build omits non-free music. Check the selected build's assets and credits. "
        "The owner must review the model and each video before release.",
        "source": "https://metadata.ftp-master.debian.org/changelogs/main/f/foobillardplus/foobillardplus_3.43~svn170+dfsg-7_copyright",
    },
    "foobillard": {"same_as": "FooBillard++"},
    "foobillardplus": {"same_as": "FooBillard++"},
    "Pokemon Showdown (own server)": {
        "category": "research_only",
        "software_license": "MIT (simulator code)",
        "franchise_ip": "third_party_protected (Nintendo / Game Freak / The Pokémon Company)",
        "research_status": "local_only",
        "training_data_review": "required",
        "model_distribution": "pending_review",
        "public_screenshots": False,
        "public_gameplay": False,
        "commercial_promotion": False,
        "youtube_clearance": "pending_review",
        "legal_review_required": True,
        "reason": "MIT covers the simulator only; Pokémon characters, names, sprites and music are protected IP. "
        "Keep local research separate from the commercial pipeline until a lawyer reviews the exact material.",
    },
    "StarCraft II": {
        "category": "official_ai_license",
        "software_license": "Blizzard AI and Machine Learning License (accepted by the owner)",
        "franchise_ip": "third_party_protected (Blizzard)",
        "model_distribution": "pending_review",
        "public_screenshots": False,
        "public_gameplay": "owner_review",
        "commercial_promotion": False,
        "youtube_clearance": "owner_review (check Blizzard's video policy per video)",
        "legal_review_required": False,
        "reason": "Official AI interface + Blizzard's AI and Machine Learning License: we develop, train and test AI "
        "models freely. Publishing models, videos or promotion needs extra caution: owner review per item "
        "against the licence and Blizzard's video policy.",
    },
    "StarCraft II real footage": {"same_as": "StarCraft II"},
    "Grand Theft Auto V (Story Mode)": {
        "category": "research_only",
        "software_license": "commercial",
        "franchise_ip": "third_party_protected (Rockstar)",
        "model_distribution": "never",
        "public_screenshots": False,
        "public_gameplay": False,
        "commercial_promotion": False,
        "youtube_clearance": "never",
        "legal_review_required": True,
        "reason": "Capture-only on the owner's PC (CLAUDE.md); models stay local; never GTA Online.",
    },
    "Trackmania Nations Forever": {
        "category": "research_only",
        "franchise_ip": "third_party_protected (Nadeo / Ubisoft)",
        "reason": "Freeware from a commercial publisher; offline TMInterface research only until reviewed.",
    },
    "Dwarf Fortress Classic": {
        "category": "research_only",
        "franchise_ip": "third_party_protected (Bay 12 Games)",
        "reason": "Free but not open; publishing needs the owner's review.",
    },
    "Screeps": {
        "category": "distribution_eligible",
        "reason": "Bot game by design; server MIT; owner-approved entry.",
    },
    "Battlesnake": {
        "category": "distribution_eligible",
        "reason": "Bot game by design; owner-approved entry.",
    },
}

RESTRICTED_TITLES = ("watch only", "Genshin Impact", "War Thunder", "World of Tanks", "Apex", "Fortnite",
                     "Path of Exile", "Warframe")  # fmt: skip


def default_rights(row: dict) -> dict:
    t, lic, route = (
        row["title"],
        row.get("licence", ""),
        row.get("route", row.get("connects", "")),
    )
    if any(x in t for x in RESTRICTED_TITLES) or "observe only" in route:
        return {"category": "restricted", "software_license": lic, "franchise_ip": "third_party_protected",
                "model_distribution": "never", "public_screenshots": False, "public_gameplay": False,
                "commercial_promotion": False, "youtube_clearance": "never", "legal_review_required": True,
                "reason": "Online game whose terms forbid bots: we publish nothing for it. The app still works with it; players use it on their own PC at their own responsibility."}  # fmt: skip
    if lic in ("open", "free server", "free"):
        return {"category": "distribution_eligible", "software_license": lic, "franchise_ip": "project_or_open",
                "model_distribution": "allowed", "public_screenshots": True, "public_gameplay": True,
                "commercial_promotion": "owner_ok", "youtube_clearance": "allowed", "legal_review_required": False,
                "reason": "Free/open game; check the asset licence when adding media."}  # fmt: skip
    return {"category": "research_only", "software_license": lic, "franchise_ip": "third_party_protected",
            "model_distribution": "pending_review", "public_screenshots": False, "public_gameplay": "owner_review",
            "commercial_promotion": False, "youtube_clearance": "owner_review", "legal_review_required": False,
            "reason": "Free-to-play or commercial game: local research is fine; publishing needs the owner's review."}  # fmt: skip


def rights_for(row: dict) -> dict:
    o = OVERRIDES.get(row["title"])
    if o and "same_as" in o:
        o = OVERRIDES[o["same_as"]]
    base = default_rights(row)
    if o:
        base = {**base, **o}
    assert base["category"] in CATEGORIES, row["title"]
    return base


def may_publish(r: dict, what: str) -> bool:
    """what: 'model' | 'video' | 'screenshots' | 'store_page'. Only distribution_eligible games pass automatically."""
    if r["category"] != "distribution_eligible":
        return False
    return {"model": r.get("model_distribution") == "allowed", "video": r.get("youtube_clearance") == "allowed",
            "screenshots": r.get("public_screenshots") is True, "store_page": True}[what]  # fmt: skip
