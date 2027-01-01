"""Reconcile a game's saved, paired trials with its actual playable model, offline.

    python -m devtools.play.factory check miniworld /path/to/pinned-package
    python -m devtools.play.factory build crafter .dev-data/crafter --out /tmp/verified

A recipe is reviewed source. Never execute commands, imports or code from a
downloaded manifest. The build step only consumes completed experiments.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from bot_mmorpg.plugins.gameplay.packages import ALLOWED_OFFLINE_GAMES, GAMES, PLAYERS
from devtools.next_games.rights import may_publish
from devtools.play.package import validate_manifest

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Recipe:
    game: str
    student_game: str
    architecture: str
    model_id: str
    weights: str
    records: str
    seeds: range
    baselines: Tuple[str, ...]
    minimum: int
    margin: int
    steps: int
    candidate: str = "hybrid"

    @property
    def repo(self):
        return f"ruslanmv/autoteach-{self.game}-play"


# The record digest binds both manifests and all candidate decision logs.
# The win thresholds come from the games' original, predeclared experiments.
RECIPES = {
    "crafter": Recipe(
        "crafter",
        "crafter",
        "crafter_policy",
        "autoteach-crafter-play",
        "10a8a2b34b7fc31d33c45287df28081e3c601fb431d57f287599119a3bc101f8",
        "971609a3e2b3b463ff14f63b7b150e0e081e50ce2cadf82cad3b3854eebfaeb8",
        range(14501, 14541),
        ("blind", "random"),
        32,
        4,
        300,
    ),
    "miniworld": Recipe(
        "miniworld",
        "custom",
        "mobilenet_v3",
        "autoteach-custom-44e10df2dbaa",
        "efdb8f60cfbc8d5103067988ad19eb1ab8e799f475ef318afa6158b89452bda7",
        "cc6341c224dce42302f0acf9c5cc42c9a5307a94ccd160bed6ede21b7519f69f",
        range(1000, 1020),
        ("random", "forward"),
        14,
        8,
        180,
    ),
}


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def eligible(game):
    if game not in PLAYERS or game not in ALLOWED_OFFLINE_GAMES:
        raise ValueError("no trusted offline player")
    rights = read(ROOT / "devtools/next_games/rights.json").get(GAMES[game]["title"])
    if not rights or not all(
        may_publish(rights, k) for k in ("model", "video", "store_page")
    ):
        raise ValueError("model and media rights required")


def scores(recipe, evidence):
    seeds = list(recipe.seeds)
    if evidence["verdict"] != "PASS" or evidence["seeds"] != seeds:
        raise ValueError("require the complete passing trial set in order")
    results = evidence["results"]
    if set(results) != {recipe.candidate, *recipe.baselines}:
        raise ValueError("missing candidate or baseline")
    wins = {}
    for name, trials in results.items():
        if set(trials) != set(map(str, seeds)) or any(
            type(n) not in (int, float) or n not in (0, 1) for n in trials.values()
        ):
            raise ValueError("require binary results on every paired world")
        wins[name] = int(sum(trials.values()))
        if evidence["means"][name] != round(wins[name] / len(seeds), 4):
            raise ValueError("reported mean differs from paired results")
    strongest = max(recipe.baselines, key=wins.get)
    if wins[recipe.candidate] < max(recipe.minimum, wins[strongest] + recipe.margin):
        raise ValueError("failed predeclared rule against strongest baseline")
    return {"worlds": len(seeds), "wins": wins, "strongest_baseline": strongest}


def check_log(path, recipe, seed, success):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if not 2 <= len(rows) <= recipe.steps + 1 or any(
        r.get("schema") != "play-events.v1" for r in rows
    ):
        raise ValueError(f"{seed}: invalid or empty replay")
    for step, row in enumerate(rows[:-1]):
        if (
            row.get("kind") != "decision"
            or row.get("step") != step
            or not row.get("action")
        ):
            raise ValueError(f"{seed}: missing decision at {step}")
    last = rows[-1]
    if (
        last.get("kind") != "result"
        or last.get("player") != recipe.candidate
        or last.get("seed") != seed
        or last.get("steps") != len(rows) - 1
        or last.get("success") is not bool(success)
        or (success and last.get("dead"))
    ):
        raise ValueError(f"{seed}: terminal result disagrees with score")


def records_digest(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(bytes.fromhex(sha(path)))
    return digest.hexdigest()


def audit(recipe, source):
    eligible(recipe.game)
    student, play = source / "student_manifest.json", source / "play_manifest.json"
    man, package = read(student), read(play)
    problems = validate_manifest(package)
    if problems:
        raise ValueError(", ".join(problems))
    if (
        man.get("model_id") != recipe.model_id
        or man.get("game_id") != recipe.student_game
        or man.get("architecture") != recipe.architecture
        or man.get("weights_file") != "model.pth"
        or man.get("weights_sha256") != recipe.weights
        or sha(source / "model.pth") != recipe.weights
    ):
        raise ValueError("student identity or frozen weights mismatch")
    safety = package.get("safety", {})
    if (
        package["game_id"] != recipe.game
        or package["controller"]["kind"] != recipe.candidate
        or recipe.candidate not in ("hybrid", "learned")
        or safety.get("max_steps") != recipe.steps
        or safety.get("offline_only", safety.get("local_only")) is not True
    ):
        raise ValueError("incompatible runtime, controller or safety limits")
    ev = package["evidence"]
    report = scores(recipe, ev)
    files = [student, play]
    for seed in recipe.seeds:
        log = source / "play-events" / f"play-events-{seed}.jsonl"
        check_log(log, recipe, seed, ev["results"][recipe.candidate][str(seed)])
        files.append(log)
    if records_digest(files) != recipe.records:
        raise ValueError("record digest differs from reviewed experiment")
    return dict(
        report,
        repo=recipe.repo,
        game=recipe.game,
        controller=recipe.candidate,
        weights_sha256=recipe.weights,
        records_sha256=recipe.records,
    )


def verify_zip(archive, folder):
    """Compare every path and byte against a fresh build before distribution."""
    expected = {p.relative_to(folder.parent).as_posix(): p for p in folder.rglob("*")}
    expected[folder.name] = folder
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            name = entry.filename.rstrip("/")
            target = expected.pop(name, None)
            if (
                not target
                or target.is_symlink()
                or stat.S_ISLNK(entry.external_attr >> 16)
                or target.is_dir() != entry.is_dir()
            ):
                raise ValueError(f"unexpected archive entry {name}")
            if not entry.is_dir() and (
                entry.file_size != target.stat().st_size
                or z.read(entry) != target.read_bytes()
            ):
                raise ValueError(f"archive file differs from tested runtime: {name}")
        if any(p.is_file() for p in expected.values()):
            raise ValueError("incomplete player archive")


def _crafter(root, folder):
    from devtools.crafter import bundle

    bundle.build(root, folder)


# Only code reviewed in this repository can populate the standalone archive.
BUILDERS = {"crafter": _crafter}


def build(recipe, root, out, player: Optional[Path] = None):
    """Use a trusted local adapter to rebuild from frozen runs. Never repeat a final."""
    if recipe.game not in BUILDERS:
        raise ValueError("audit only for this game, no standalone builder registered")
    from bot_mmorpg.plugins.ai_training.export import load_bundle

    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / (GAMES[recipe.game]["title"] + "-player")
        BUILDERS[recipe.game](root, folder)
        report = audit(recipe, folder)
        load_bundle(folder, expected_architecture=recipe.architecture)
        if player is None:
            player = Path(shutil.make_archive(str(folder), "zip", tmp, folder.name))
        verify_zip(player, folder)
        shutil.copytree(folder, out)
        shutil.copyfile(player, out / "player.zip")
        return dict(report, player_sha256=sha(out / "player.zip"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "build"])
    parser.add_argument("game", choices=RECIPES)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--player", type=Path, help="verify and reuse an already reviewed ZIP"
    )
    args = parser.parse_args()
    recipe = RECIPES[args.game]
    if args.command == "check":
        report = audit(recipe, args.source)
    else:
        if not args.out:
            parser.error("build requires --out")
        report = build(recipe, args.source, args.out, args.player)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
