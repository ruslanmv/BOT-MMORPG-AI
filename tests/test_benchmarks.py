"""AI Lab page (docs/benchmarks.html): results are built from evidence, honest, publishable and up to date."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _build():
    spec = importlib.util.spec_from_file_location(
        "bench_build", ROOT / "devtools/benchmarks/build.py"
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_results_file_is_up_to_date_and_rebuilds_the_same():
    m = _build()
    a, _ = m.build()
    b, _ = m.build()
    assert a == b  # same evidence, same result (no dates, sorted)
    saved = json.loads(
        (ROOT / "docs/benchmarks/results.json").read_text(encoding="utf-8")
    )
    assert saved == json.loads(json.dumps(a, ensure_ascii=False)), (
        "run devtools/benchmarks/build.py"
    )


def test_every_entry_is_complete_and_points_to_evidence():
    d = json.loads((ROOT / "docs/benchmarks/results.json").read_text(encoding="utf-8"))
    assert d["schema"] == "benchmark-results.v1"
    ids = [e["id"] for e in d["entries"]]
    assert len(ids) == len(set(ids))
    for e in d["entries"]:
        assert e["verdict"] in ("passed", "failed", "improving", "blocked"), e["id"]
        assert e["game"] and e["agent"] and e["headline"], e["id"]
        assert e["evidence"], e["id"]
        for v in e["evidence"].values():
            if v and not v.startswith(("games.html", "http")):
                assert (ROOT / v.rstrip("/")).exists(), (e["id"], v)
    assert d["counts"]["failed"] >= 1  # failures are shown, not hidden


def test_no_restricted_games_or_private_paths_are_published():
    m = _build()
    text = (ROOT / "docs/benchmarks/results.json").read_text(encoding="utf-8")
    for private in ("/home/", "/tmp/", "E:/", "C:\\\\", "H:/", "scratchpad"):
        assert private not in text
    rights = m._rights()
    d = json.loads(text)
    for e in d["entries"]:
        if e["source"] == "game-library":
            continue  # already reviewed when it was listed in the public Game Library
        title = m.RIGHTS_TITLE.get(e["game"], e["game"])
        if e["source"] == "bot-arena":
            title = m._arena_title(e["id"]) or title
        assert (
            rights.get(title, m.GOOD if title.startswith("Mission world") else None)
            == m.GOOD
        ), e["id"]
    assert "pokemon" not in text.lower() and "genshin" not in text.lower()


def test_known_results_are_read_from_their_files():
    d = {
        e["id"]: e
        for e in json.loads(
            (ROOT / "docs/benchmarks/results.json").read_text(encoding="utf-8")
        )["entries"]
    }
    assert (
        d["torcs-driver-v2"]["verdict"] == "failed"
        and "26 of 27" in d["torcs-driver-v2"]["headline"]
    )
    assert d["luanti-wood"]["verdict"] == "passed"
    if "bar-tank-commander" in d:
        assert (
            "13" in d["bar-tank-commander"]["headline"]
            and "20" in d["bar-tank-commander"]["headline"]
        )


def test_the_page_reads_the_generated_file_and_links_back():
    html = (ROOT / "docs/benchmarks.html").read_text(encoding="utf-8")
    assert 'fetch("benchmarks/results.json")' in html and 'href="games.html"' in html
    assert "never add them up into one score" in html
    assert 'href="benchmarks.html"' in (ROOT / "docs/games.html").read_text(
        encoding="utf-8"
    )


def test_standalone_keeps_original_evidence_and_single_benchmark():
    rows = json.loads((ROOT / "docs/benchmarks/results.json").read_text())["entries"]
    (player,) = [e for e in rows if e["id"] == "crafter-play"]
    assert player["playable"] and "hybrid" in player["method"]
    assert player["evidence"]["data"] == "docs/crafter-results/summary.json"
    assert player["evidence"]["library"] == "games.html#game=crafter-play"
