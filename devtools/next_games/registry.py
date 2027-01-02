"""Game Scout v2 registry: one record per game, every status derived from evidence.

Sources (never edited here, only read):
  plan_100.py            planning (genre, where it runs, connection, looks/viral estimates, priority)
  bot_arena/tasks.json   bot test verdicts (rule-first, frozen bot, one final)
  docs/games/catalog.json  published models in the Game Library (verdict, tutorial, media)
  docs/*-results/        replays, event logs, gameplay captures
  screenshots.json       screenshot audit with provenance (audit_screenshots.py)
  activity.json          what an agent is really doing now (written only by `activity start|done`)

  python3 devtools/next_games/registry.py build                       -> registry.json (game-scout.v2)
  python3 devtools/next_games/registry.py activity start <game_id> "<task>" [--job ID] [--stage TRAINING]
  python3 devtools/next_games/registry.py activity done  <game_id> "<milestone>"
Stable game IDs live in game_ids.json (title -> id, append-only), so renaming a title keeps its id.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
STALE_HOURS = 3

DEV = [
    "DISCOVERED",
    "PLANNED",
    "QUEUED",
    "INSTALLING",
    "DEVELOPING",
    "TRAINING",
    "EVALUATING",
    "COMPLETED",
    "BLOCKED",
    "PAUSED",
]
EVAL = ["NOT_TESTED", "TESTING", "PASSED", "FAILED"]
MEDIA = ["SCREENSHOTS_NEEDED", "SCREENSHOTS_READY", "REPLAY_READY", "RECORDING_READY", "CAPTURED", "STUDIO_READY",
         "VIDEO_IN_PRODUCTION", "VIDEO_COMPLETED"]  # fmt: skip
RELEASE = ["INTERNAL", "UNDER_REVIEW", "APPROVED", "AVAILABLE", "PUBLISHED", "ARCHIVED"]

# plan title -> bot task id / Game Library catalog id (only where they exist)
TASK = {"StarCraft II": "starcraft2", "0 A.D.": "0ad", "Screeps": "screeps", "Battlesnake": "battlesnake",
        "Robocode Tank Royale": "robocode", "Lux AI S3": "luxai-s3", "Lux AI 2021": "lux-ai-2021",
        "Neural MMO": "neural-mmo", "OpenTTD": "openttd", "Battle for Wesnoth": "wesnoth", "ConnectX": "connectx",
        "Hungry Geese": "hungry-geese", "Planet Wars": "planet-wars", "Rock Paper Scissors": "rps",
        "Battlecode": "battlecode", "Kore Fleets": "kore-fleets", "Warzone 2100": "warzone2100",
        "Hedgewars": "hedgewars", "Mindustry": "mindustry", "Endless Sky": "endless-sky", "Naev": "naev"}  # fmt: skip
CATALOG = {"Speed Dreams": "speed-dreams-driver", "SuperTuxKart": "supertuxkart", "FlightGear": "flightgear", "MetaDrive": "metadrive-traffic",
           "Flare": "flare-screens", "SuperTux": "supertux-world", "OpenTTD": "openttd-climate",
           "Luanti (Minetest)": "luanti-look", "Endless Sky": "endless-sky-screens", "Widelands": "widelands-world",
           "Crafter": "crafter-play", "ViZDoom (Freedoom)": "vizdoom-monster", "CarRacing": "carracing-road",
           "NetHack": "nethack-neighbours", "Knights Archers Zombies": "kaz-danger", "Miniworld": "miniworld-box",
           "LunarLander": "lunar-pad", "Google Research Football": "gfootball-ball", "MuJoCo humanoid (Gymnasium)": "mujoco-pose", "Armagetron Advanced": "armagetron-phase", "OpenArena": "openarena-arena", "Xonotic": "xonotic-arena", "Veloren": "veloren-time", "highway-env": "highway-lanes", "Beyond All Reason": "bar-tank-commander"}  # fmt: skip
EXTRA_DOCS = {"Xonotic": "docs/xonotic-task.md", "Google Research Football": "docs/gfootball-task.md",
              "Veloren": "devtools/veloren/setup_and_check.sh"}  # fmt: skip
RESULTS_DIR = {"StarCraft II": "docs/starcraft2-results", "ConnectX": "docs/connectx-results",
               "Hungry Geese": "docs/hungry-geese-results", "Planet Wars": "docs/planet-wars-results",
               "Xonotic": "docs/xonotic-results", "Google Research Football": "docs/gfootball-results"}  # fmt: skip


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def load(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def game_ids(titles: list[str]) -> dict[str, str]:
    p = HERE / "game_ids.json"
    ids = load(p, {})
    changed = False
    for t in titles:
        if t not in ids:
            ids[t] = slug(t)
            changed = True
    if len(set(ids.values())) != len(ids):
        raise SystemExit("game_ids.json: duplicate ids")
    if changed:
        p.write_text(json.dumps(ids, indent=1, ensure_ascii=False) + "\n")
    return ids


def evaluation(
    title: str,
    plan_status: str,
    task: dict | None,
    cat: dict | None,
    active: dict | None,
) -> tuple[str, str | None]:
    """(status, evidence) from the authoritative records only."""
    if active and active.get("stage") == "EVALUATING":
        return "TESTING", "activity.json"
    if task:
        s = task.get("status", "").lower()
        if s.startswith("pass"):
            return "PASSED", task.get("doc")
        if s.startswith("fail"):
            return "FAILED", task.get("doc")
        return "NOT_TESTED", task.get("doc")
    if cat and cat.get("verdict"):
        return "PASSED", "docs/games/catalog.json"
    if plan_status == "failed":
        return "FAILED", "docs/lessons-learned.md"
    if plan_status == "passed":
        return "PASSED", "docs/lessons-learned.md"
    return "NOT_TESTED", None


def media_status(
    files: dict, shots: list, cat: dict | None, ready_ids: set, gid: str
) -> str:
    if cat and cat.get("tutorial"):
        return "VIDEO_COMPLETED"
    if gid in ready_ids and files["gameplay"]:
        return "STUDIO_READY"
    if files["gameplay"]:
        return "CAPTURED"
    if files["replays"]:
        return "REPLAY_READY"
    if any(s.get("ok") for s in shots):
        return "SCREENSHOTS_READY"
    return "SCREENSHOTS_NEEDED"


def scan(title: str) -> dict:
    d = RESULTS_DIR.get(title)
    out = {"gameplay": [], "replays": [], "event_logs": [], "final_results": []}
    if not d or not (REPO / d).exists():
        return out
    for p in sorted((REPO / d).rglob("*")):
        rel = str(p.relative_to(REPO))
        if p.parent.name == "gameplay" and p.suffix == ".mp4":
            out["gameplay"].append(rel)
        elif p.suffix in (".SC2Replay", ".replay", ".dem"):
            out["replays"].append(rel)
        elif p.name.endswith(".events.jsonl"):
            out["event_logs"].append(rel)
        elif p.suffix == ".jsonl" and "final" in p.name:
            out["final_results"].append(rel)
    return out


def build() -> dict:
    import plan_100
    import rights as rights_mod

    rows = plan_100.build()
    ids = game_ids([r["title"] for r in rows])
    tasks = {
        t["id"]: t
        for t in json.loads((REPO / "devtools/bot_arena/tasks.json").read_text(encoding="utf-8"))[
            "tasks"
        ]
    }
    cat = json.loads((REPO / "docs/games/catalog.json").read_text(encoding="utf-8"))
    cat = {
        g["id"]: g for g in (cat.get("games", cat) if isinstance(cat, dict) else cat)
    }
    shots = load(HERE / "screenshots.json", {}).get("images", {})
    ready = load(REPO / "docs/video-handoff/ready.json", {"ready": []})
    ready_ids = {r["id"] for r in ready.get("ready", [])}
    activity = load(HERE / "activity.json", {"active": {}, "history": []})
    games = []
    for r in rows:
        t = r["title"]
        gid = ids[t]
        task = tasks.get(TASK.get(t, ""))
        c = cat.get(CATALOG.get(t, ""))
        act = activity["active"].get(gid)
        if act:
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(
                act["heartbeat"], "%Y-%m-%dT%H:%MZ"
            ).replace(tzinfo=dt.timezone.utc)
            if age > dt.timedelta(hours=STALE_HOURS):
                act = None  # no heartbeat: never shown as active
        ev, ev_src = evaluation(t, r["status"], task, c, act)
        files = scan(t)
        gshots = shots.get(t, [])
        rel_ready = TASK.get(t, "") in ready_ids or CATALOG.get(t, "") in ready_ids
        m = media_status(files, gshots, c, ready_ids, TASK.get(t, CATALOG.get(t, "")))
        blockers = (
            [r["note"]]
            if r["status"] == "blocked" and r["note"]
            else ([] if r["status"] != "blocked" else ["see notes"])
        )
        if act:
            stage = act.get("stage", "DEVELOPING")
        elif r["status"] == "blocked":
            stage = "BLOCKED"
        elif r["status"] == "paused":
            stage = "PAUSED"
        elif ev in ("PASSED", "FAILED"):
            stage = "COMPLETED"
        elif r["status"] in ("design", "runs here"):
            stage = "DEVELOPING" if r["status"] == "design" else "INSTALLING"
        elif r["priority"] and r["priority"] <= 10:
            stage = "QUEUED"
        else:
            stage = "PLANNED"
        if c and c.get("tutorial"):
            release = "PUBLISHED"
        elif c and c.get("listed", True):
            release = "AVAILABLE"
        elif ev == "PASSED":
            release = "UNDER_REVIEW"
        else:
            release = "INTERNAL"
        last = [h for h in activity["history"] if h.get("game_id") == gid]
        done = [h for h in last if h.get("event") == "done"]
        games.append({
            "game_id": gid, "title": t, "genre": r["genre"], "platform": r["where"], "connects": r["route"],
            "licence": r["licence"], "looks": r["looks"], "viral": r["viral"], "priority": r["priority"],
            "development": {"stage": stage, "current_task": act.get("task") if act else None,
                            "active_job": act.get("job") if act else None, "last_activity": (act or {}).get("heartbeat")
                            or (last[-1]["time"] if last else None),
                            "latest_milestone": done[-1]["text"] if done else None,
                            "next_action": r.get("next_action") or r["note"] or None, "blockers": blockers},
            "evaluation": {"status": ev, "verdict": (task or {}).get("status") or ((c or {}).get("verdict") or {}).get("headline"),
                           "evidence": ev_src},
            "model": {"repo": (c or {}).get("repo"), "audience": (c or {}).get("audience"),
                      "verdict": " ".join(x for x in (((c or {}).get("verdict") or {}).get("headline"),
                                                      ((c or {}).get("verdict") or {}).get("detail")) if x) or None},
            "media": {"status": m, "screenshots": gshots, **files, "tutorial": bool(c and c.get("tutorial")),
                      "in_studio_handoff": rel_ready},
            "release": {"status": release, "estimated_date": None},
            "notes": r["note"],
            "rights": rights_mod.rights_for(r),
        })  # fmt: skip
    for g in games:
        for k, allowed in (("stage", DEV),):
            assert g["development"][k] in allowed
        assert (
            g["evaluation"]["status"] in EVAL
            and g["media"]["status"] in MEDIA
            and g["release"]["status"] in RELEASE
        )
    runnable = sorted(
        {
            g.get("repo")
            for g in cat.values()
            if g.get("repo")
            and g.get("listed", True)
            and (
                g.get("badge") == "🎮 Runnable"
                or (g.get("standalone") and g.get("kind") == "runnable")
            )
        }
    )
    count = lambda f: sum(1 for g in games if f(g))  # noqa: E731
    counters = {
        "total_games": len(games),
        "available_models": count(lambda g: g["release"]["status"] in ("AVAILABLE", "PUBLISHED")),
        "currently_developing": count(lambda g: g["development"]["active_job"] is not None),
        "training": count(lambda g: g["development"]["stage"] == "TRAINING"),
        "passed_evaluation": count(lambda g: g["evaluation"]["status"] == "PASSED"),
        "ready_for_recording": count(lambda g: g["media"]["status"] in ("REPLAY_READY", "RECORDING_READY", "CAPTURED")),
        "ready_for_studio": count(lambda g: g["media"]["status"] == "STUDIO_READY"),
        "published_tutorials": count(lambda g: g["media"]["tutorial"]),
        # games whose AI really plays (approved play packages, learned / hybrid / bot), from the Game Library catalog
        "runnable_games": len(runnable),
        "official_ai_license": count(lambda g: g["rights"]["category"] == "official_ai_license"),
        "research_only": count(lambda g: g["rights"]["category"] == "research_only"),
        "restricted": count(lambda g: g["rights"]["category"] == "restricted"),
    }  # fmt: skip
    return {"schema": "game-scout.v2", "built": now(), "counters": counters, "runnable": runnable,
            "active": [g for g in games if g["development"]["active_job"] is not None],
            "history": activity["history"][-30:], "games": games}  # fmt: skip


def activity_cmd(args: list[str]) -> None:
    p = HERE / "activity.json"
    a = load(p, {"active": {}, "history": []})
    op, gid, text = args[0], args[1], args[2]
    opts = dict(zip(args[3::2], args[4::2]))
    if op == "start":
        import held_out

        if held_out.held_out(gid):
            raise SystemExit(f"{gid} is a held-out game: no AI is built for it (held_out.py)")
        a["active"][gid] = {"task": text, "job": opts.get("--job", f"{gid}-{now()}"), "stage": opts.get("--stage", "DEVELOPING"),
                            "started": now(), "heartbeat": now()}  # fmt: skip
        a["history"].append(
            {"time": now(), "game_id": gid, "event": "start", "text": text}
        )
    elif op == "beat":
        a["active"][gid]["heartbeat"] = now()
    elif op == "done":
        a["active"].pop(gid, None)
        a["history"].append(
            {"time": now(), "game_id": gid, "event": "done", "text": text}
        )
    p.write_text(json.dumps(a, indent=1, ensure_ascii=False) + "\n")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "activity":
        activity_cmd(sys.argv[2:])
        return
    reg = build()
    (HERE / "registry.json").write_text(
        json.dumps(reg, indent=1, ensure_ascii=False) + "\n"
    )
    # stdlib-readable copy for the connector's publish guard (title -> rights)
    rj = {g["title"]: g["rights"] for g in reg["games"]}
    (HERE / "rights.json").write_text(
        json.dumps(rj, indent=1, ensure_ascii=False) + "\n"
    )
    print(json.dumps(reg["counters"]))


if __name__ == "__main__":
    main()
