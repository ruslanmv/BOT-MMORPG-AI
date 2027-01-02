"""Offline publication checks. No file in this module uploads or approves anything."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if not __package__:
    sys.path.insert(0, str(REPO))

from devtools.next_games import registry, rights  # noqa: E402

# Exact secondary Game Library IDs. Never grant a new model rights by prefix.
SECONDARY = {
    "supertuxkart-play": "SuperTuxKart",
    "flightgear-play": "FlightGear",
    "crafter-facing": "Crafter",
}
FILTERS = {
    "model": "model_eligible",
    "video": "video_eligible",
    "studio": "studio_ready",
    "editorial": "editorial_only",
    "youtube": "youtube_upload",
    "monetize": "youtube_monetize",
}
# Two legacy catalog IDs differ from their Hugging Face model names.
REPO_NAMES = {"supertuxkart": "supertuxkart-karts", "flightgear": "flightgear-bank"}
CHECKS = (
    "owner_approved",
    "result_verified",
    "footage_cleared",
    "audio_cleared",
    "thumbnail_cleared",
    "credits_checked",
    "privacy_checked",
)


def _read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def unique_by(rows, key):
    counts = Counter(r.get(key) for r in rows)
    return {r[key]: r for r in rows if r.get(key) and counts[r[key]] == 1}


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


NONPASS = re.compile(
    r"\b(fail(ed|ure)?|paused|blocked|pending|untested|not[ _-]+(pass(ed)?|tested)|"
    r"did(n.t| not) pass|inconclusive|unverified|unrated|unknown)\b",
    re.I,
)


def passed(status):
    return bool(
        isinstance(status, str)
        and re.match(r"^pass(ed)?\b", status, re.I)
        and not NONPASS.search(status)
    )


def model_grade(model, item):
    """Only explicit passes qualify. Old score-only records can inform private drafts."""
    verdict = model["verdict"]
    headline = verdict.get("headline") or ""
    if NONPASS.search(str([verdict, item.get("verdict_note"), model.get("badge")])):
        return None
    explicit = False
    for record in (model, verdict, item):
        for result in (record, record.get("evaluation", {})):
            if not isinstance(result, dict):
                return None
            if "status" in result or "passed" in result:
                if result.get("passed", True) is not True:
                    return None
                if str(result.get("status", "pass")).lower() not in ("pass", "passed"):
                    return None
                if record is not item:
                    explicit = True
    if explicit or passed(headline):
        return "passed"
    if re.search(r"\d+\s*(%|(/|of)\s*\d+)", headline):
        return "editorial"
    return None


def _screen(title, game_id="", policy=None):
    policy = policy or {"category": "unknown"}
    return {
        "title": title,
        "game_id": game_id,
        "category": policy["category"],
        "model_eligible": rights.may_publish(policy, "model"),
        "video_eligible": rights.may_publish(policy, "video")
        and policy.get("public_gameplay") is True
        and policy.get("public_screenshots") is True
        and policy.get("legal_review_required") is False,
        "studio_ready": [],
        "editorial_only": [],
        "evidence_only": [],
        "source_sha256": {},
        "youtube_upload": False,
        "youtube_monetize": False,
        "youtube_reason": "No verified video and owner decision",
    }


class Index:
    """Resolve exact IDs against the same source records used by Game Scout."""

    def __init__(self, repo):
        self.repo = repo
        folder = repo / "devtools/next_games"
        games = _read(folder / "registry.json", {}).get("games", [])
        records = _read(folder / "rights.json", {})
        self.games = unique_by(games, "title")
        ids = unique_by(games, "game_id")
        self.policies = {}
        for title, game in self.games.items():
            current = rights.rights_for(game)
            unambiguous = ids.get(game.get("game_id")) is game
            if unambiguous and records.get(title) == current == game.get("rights"):
                self.policies[title] = current

        self.tasks = unique_by(
            _read(repo / "devtools/bot_arena/tasks.json", {}).get("tasks", []), "id"
        )
        catalog = _read(repo / "docs/games/catalog.json", [])
        if isinstance(catalog, dict):
            catalog = catalog.get("games", [])
        self.models = unique_by(catalog, "repo")
        mapping = defaultdict(set)
        for title, task in registry.TASK.items():
            mapping[task + "-bot"].add(title)
        for title, key in registry.CATALOG.items():
            mapping[key].add(title)
        for key, title in SECONDARY.items():
            mapping[key].add(title)
        self.model_titles = {
            k: next(iter(v)) for k, v in mapping.items() if len(v) == 1
        }
        self.catalog_ids = unique_by(catalog, "id")

    def title_for(self, item):
        key = item.get("id")
        if item.get("kind") == "bot":
            names = [name for name, task in registry.TASK.items() if task == key]
            return names[0] if len(names) == 1 else None
        if item.get("kind") != "model" or not isinstance(key, str):
            return None
        repo = "ruslanmv/" + key
        if item.get("hf_model") != "https://huggingface.co/" + repo:
            return None
        model = self.models.get(repo)
        if not model or self.catalog_ids.get(model.get("id")) is not model:
            return None
        name = model["id"]
        if key != "autoteach-" + REPO_NAMES.get(name, name):
            return None
        return self.model_titles.get(name)

    def capture_title(self, key):
        titles = {t for t, game in self.games.items() if game.get("game_id") == key}
        for table in (registry.TASK, registry.CATALOG):
            titles.update(t for t, value in table.items() if key == value)
        return next(iter(titles)) if len(titles) == 1 else None

    def screen(self, title):
        game = self.games.get(title, {})
        return _screen(title, game.get("game_id", ""), self.policies.get(title))

    def evidence(self, item):
        """Check the latest task/catalog evidence again when reading a saved handoff."""
        key, status = item.get("id"), item.get("verdict")
        if item.get("kind") == "bot":
            task = self.tasks.get(key, {})
            if (
                passed(status)
                and status == task.get("status")
                and task.get("doc") == item.get("doc")
                and task.get("doc")
            ):
                doc = self.repo / task["doc"]
                if doc.is_file() and doc.stat().st_size:
                    return {"grade": "passed", "proof": [task, file_hash(doc)]}
        elif item.get("kind") == "model" and key:
            model = self.models.get("ruslanmv/" + key, {})
            verdict = model.get("verdict") or {}
            expected = " ".join(
                v for v in (verdict.get("headline"), verdict.get("detail")) if v
            )
            if (
                expected
                and expected == status
                and model.get("audience") == item.get("audience") in ("public", "dev")
                and re.fullmatch(r"[a-f0-9]{64}", item.get("weights_sha256") or "")
                and re.fullmatch(r"[a-f0-9]{40}", item.get("hf_revision") or "")
            ):
                grade = model_grade(model, item)
                if grade:
                    return {
                        "grade": grade,
                        "proof": [model, item["hf_revision"], item["weights_sha256"]],
                    }
        return None


def _check(row, review, video, policy):
    key = review.get("source_id")
    if not isinstance(key, str) or key not in row["studio_ready"]:
        return "No matching public source with passing evidence"
    if not video or not video.is_file() or not video.stat().st_size:
        return "Missing or empty final video"
    if review.get("video_sha256") != file_hash(video):
        return "Video changed or missing hash"
    if review.get("source_sha256") != row["source_sha256"][key]:
        return "Source or rights changed or missing hash"
    try:
        start, end = (
            dt.date.fromisoformat(review[field])
            for field in ("reviewed_on", "expires_on")
        )
    except (ValueError, KeyError, TypeError):
        return "Missing or invalid review dates"
    if not start <= dt.datetime.now(dt.timezone.utc).date() <= end:
        return "Review is outside its validity dates"
    for field in ("owner_decision_ref", "rights_ref"):
        if not isinstance(review.get(field), str) or not review[field].strip():
            return "Missing " + field
    for field in CHECKS:
        if review.get(field) is not True:
            return "Missing approval for " + field
    row["youtube_upload"] = True
    row["reviewed_source_id"] = key
    row["video_sha256"] = review["video_sha256"]
    row["youtube_monetize"] = (
        (
            policy.get("commercial_promotion") is True
            or policy.get("commercial_promotion") == "owner_ok"
        )
        and review.get("commercial_rights") is True
        and review.get("owner_monetization_approved") is True
    )
    if row["youtube_monetize"] and row["game_id"] == "assaultcube":
        ref = review.get("commercial_permission_ref")
        if (
            not isinstance(ref, str)
            or not ref.strip()
            or ref.strip()
            in {review["owner_decision_ref"].strip(), review["rights_ref"].strip()}
        ):
            row["youtube_monetize"] = False
            return "Upload only, missing separate written commercial permission for AssaultCube"
    return (
        "Exact video reviewed"
        if row["youtube_monetize"]
        else "Upload only, monetization unconfirmed"
    )


def game_report(*, repo=REPO, review=None, video=None):
    """Report one row per title. A review applies to one source and one exact file."""
    index = Index(repo)
    rows = {title: index.screen(title) for title in index.games}
    handoff = _read(repo / "docs/video-handoff/ready.json", {})
    ready = handoff.get("ready", [])
    all_items = ready + handoff.get("needs_review", []) + handoff.get("not_ready", [])
    unique = unique_by(all_items, "id")
    for item in ready:
        key = item.get("id")
        title = index.title_for(item)
        row = rows.get(title)
        if not row or not row["video_eligible"] or unique.get(key) is not item:
            continue
        evidence = index.evidence(item)
        if not evidence or item.get("rights") != row["category"]:
            continue
        if item.get("game_id", row["game_id"]) != row["game_id"]:
            continue
        if item.get("audience") == "dev":
            row["evidence_only"].append(key)
            continue
        if evidence["grade"] == "editorial":
            row["editorial_only"].append(key)
            continue
        row["studio_ready"].append(key)
        row["source_sha256"][key] = _digest(
            [title, row["game_id"], key, evidence, index.policies[title]]
        )
    for title, row in rows.items():
        if not row["video_eligible"]:
            row["youtube_reason"] = "Missing, inconsistent or ineligible video rights"
        elif not row["studio_ready"]:
            row["youtube_reason"] = "No public source with passing evidence"
        elif review and review.get("game_id") == row["game_id"]:
            row["youtube_reason"] = _check(row, review, video, index.policies[title])
    return list(rows.values())


def screen_game(title):
    return next((r for r in game_report() if r["title"] == title), _screen(title))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-id")
    parser.add_argument("--only", choices=FILTERS)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    if bool(args.review) != bool(args.video):
        parser.error("Use --review and --video together")
    review = (
        json.loads(args.review.read_text(encoding="utf-8")) if args.review else None
    )
    if args.review and not isinstance(review, dict):
        parser.error("Expected one JSON review object")
    rows = game_report(review=review, video=args.video)
    if args.game_id:
        rows = [r for r in rows if r["game_id"] == args.game_id]
    if args.only:
        rows = [r for r in rows if r[FILTERS[args.only]]]
    print(json.dumps(rows, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
