"""Game Library store pages: catalog data, the sync tool and the renderer's safety rules."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "games"))
CATALOG = json.loads(
    (ROOT / "docs" / "games" / "catalog.json").read_text(encoding="utf-8")
)
HTML = (ROOT / "docs" / "games.html").read_text(encoding="utf-8")
JS = (ROOT / "docs" / "games" / "store.js").read_text(encoding="utf-8")


def test_every_store_game_has_the_store_fields_and_a_library_card():
    assert CATALOG["schema"] == "games-catalog.v1"
    for g in CATALOG["games"]:
        experiment = (
            g.get("kind") == "experiment"
        )  # an honest result with a video, no model to download
        for key in (
            "id",
            "repo",
            "title",
            "pitch",
            "verdict",
            "facts",
            "tags",
            "links",
            "requirements",
            "media",
        ):
            if experiment and key == "repo":
                assert (
                    g["repo"] is None
                    and g["links"]["ai"] is None
                    and g["tutorial_folder"]
                )
                continue
            assert g.get(key), (g.get("id"), key)
        assert 4 <= len(g["facts"]) <= 5
        if not experiment:
            assert g["links"]["ai"] == f"https://huggingface.co/{g['repo']}"
        assert f'data-store="{g["id"]}"' in HTML and f'href="#game={g["id"]}"' in HTML
        # media is either the published tutorial or a real file (no placeholders)
        for m in g["media"]:
            assert m["kind"] in ("tutorial", "short") or m.get("src")
            if m.get("local"):
                assert (ROOT / "docs" / m["src"]).exists(), m["src"]


def test_verdicts_quote_the_model_cards():
    by = {g["id"]: g for g in CATALOG["games"]}
    assert (
        by["supertuxkart"]["verdict"]["headline"] == "72% right"
    )  # card: 1283/1782 (72 %)
    fg = by["flightgear"]["verdict"]
    assert (
        fg["headline"] == "92% right" and "391 of 427" in fg["detail"]
    )  # card: 391/427 (92 %)


def test_sync_builds_the_tutorial_block_and_refuses_unapproved_or_missing_files():
    import sync_catalog as sc

    tj = {
        "schema": "library-tutorial.v1",
        "captions": {"path": "tutorials/x/captions-en.srt"},
        "thumbnail": "tutorials/x/thumbnail.jpg",
        "made_with": "AI Video Studio",
        "disclosure": "AI voice",
        "videos": [
            {"path": "tutorials/x/tutorial-16x9.mp4", "sha256": "a" * 64, "title": "T",
             "chapters": [{"t": 0, "title": "Start"}, {"t": 61, "title": "Next"}],
             "approval": {"decision": "owner_approved_editorial"}},
            {"path": "tutorials/x/tutorial-9x16.mp4", "sha256": "b" * 64, "title": "T", "chapters": None},
        ],
    }  # fmt: skip
    b = sc.tutorial_block(tj, exists=lambda u: True, duration=lambda u: 158.0)
    assert (
        b["duration"] == "2:38" and b["captions_vtt"] == "tutorials/x/captions-en.vtt"
    )
    assert b["chapters"] == [[0, "Start"], [61, "Next"]] and b["short"].endswith(
        "9x16.mp4"
    )
    assert (
        sc.tutorial_block(None, exists=lambda u: True, duration=lambda u: 1.0) is None
    )
    with pytest.raises(SystemExit):
        sc.tutorial_block(
            tj, exists=lambda u: not u.endswith(".vtt"), duration=lambda u: 1.0
        )
    unapproved = json.loads(json.dumps(tj))
    unapproved["videos"][0]["approval"] = {"decision": "pending"}
    with pytest.raises(SystemExit):
        sc.tutorial_block(unapproved, exists=lambda u: True, duration=lambda u: 1.0)


def test_renderer_is_safe_and_respects_motion_and_data_saver():
    assert ".innerHTML" not in JS and "textContent" in JS
    assert "prefers-reduced-motion: reduce" in JS and "saveData" in JS
    assert (
        "IntersectionObserver" in JS and "video.muted && !video.dataset.started" in JS
    )
    assert 'kind: "captions"' in JS and "crossorigin" in JS
    # the static SuperTuxKart block stays as the no-JavaScript fallback
    assert (
        'id="stkStore"' in HTML
        and '<script src="games/store.js" defer></script>' in HTML
    )
    assert re.search(r'"stkStore" : "store-" \+ g\.id', JS)


def test_released_models_join_the_catalog_with_their_videos():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sync_catalog", ROOT / "devtools" / "games" / "sync_catalog.py"
    )
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    base = {"schema": "games-catalog.v1", "games": [
        {"id": "old", "repo": "ruslanmv/autoteach-old", "audience": "dev", "cover": "images/old.jpg",
         "media": [{"kind": "test", "src": "videos/old.mp4", "local": True}]},
        {"id": "gone", "repo": "ruslanmv/autoteach-gone", "audience": "dev", "media": []},
    ]}  # fmt: skip
    approved = [{"repo_id": "ruslanmv/autoteach-old", "audience": "public"},
                {"repo_id": "ruslanmv/autoteach-new-game", "audience": "dev"}]  # fmt: skip
    on_hub = {sc.BASE + "showcase/autoteach-old.mp4", sc.BASE + "autoteach-old.mp4",
              sc.BASE + "showcase/autoteach-new-game.mp4"}  # fmt: skip
    out = sc.sync_released(base, approved, lambda u: u in on_hub)
    by = {g["id"]: g for g in out["games"]}
    assert (
        by["old"]["audience"] == "public" and by["old"]["listed"]
    )  # audience follows the list
    assert [m["kind"] for m in by["old"]["media"]] == [
        "showcase",
        "evidence",
        "test",
    ]  # local kept
    new = by["new-game"]  # a newly approved model shows up at once, flagged for review
    assert (
        new["needs_review"]
        and new["listed"]
        and new["media"][0]["src"] == "showcase/autoteach-new-game.mp4"
    )
    assert new["links"]["ai"] == "https://huggingface.co/ruslanmv/autoteach-new-game"
    assert by["gone"]["listed"] is False  # withdrawn: hidden, not deleted
    assert out["games"][0]["id"] == "old"  # public first, hidden last
    assert out["games"][-1]["id"] == "gone"


def test_every_catalog_game_has_a_cover_and_video():
    for g in CATALOG["games"]:
        if g.get("listed", True):
            assert g.get("cover"), g["id"]
            assert any(m.get("src") for m in g["media"]), g["id"]


def _gallery(game_id):
    """Run docs/games/gallery.js (the store page's gallery rules) in Node for one catalog game."""
    import shutil
    import subprocess

    import pytest

    if not shutil.which("node"):
        pytest.skip("node not installed")
    js = (
        "const G=require(process.argv[1]);const c=require(process.argv[2]);"
        "const url=(p,l)=>p&&(l||/^https/.test(p)?p:c.videos_base+p);"
        "const g=c.games.find(x=>x.id===process.argv[3]);"
        "process.stdout.write(JSON.stringify(G.split(g,url)));"
    )
    out = subprocess.run(
        ["node", "-e", js, str(ROOT / "docs/games/gallery.js"), str(ROOT / "docs/games/catalog.json"), game_id],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return json.loads(out.stdout)


def test_store_gallery_is_gameplay_tutorial_then_screenshots_max_six():
    fg = _gallery("flightgear")
    assert [m["kind"] for m in fg["main"]] == ["gameplay", "tutorial"] + [
        "screenshot"
    ] * 4
    assert [m["label"] for m in fg["main"][:2]] == ["Gameplay", "Tutorial"]
    # clean capture, test clips, the short and the pilot clip move to "AI performance & testing" (kept, not deleted)
    assert sorted(m["kind"] for m in fg["extra"]) == [
        "clean",
        "evidence",
        "pilot",
        "short",
        "test",
    ]
    lu = _gallery(
        "luanti-look"
    )  # Luanti got its tutorial on 2026-12-23: gameplay, tutorial, 4 screenshots
    has_tut = bool(
        next(g for g in CATALOG["games"] if g["id"] == "luanti-look").get("tutorial")
    )
    assert [m["kind"] for m in lu["main"]] == ["gameplay"] + (
        ["tutorial"] if has_tut else []
    ) + ["screenshot"] * 4
    for g in CATALOG["games"]:
        if g.get("listed", True):
            main = _gallery(g["id"])["main"]
            assert 1 <= len(main) <= 6 and main[0]["kind"] == "gameplay", g["id"]
            # every video of the catalog is still reachable (main or extra)
            gal = _gallery(g["id"])
            n = sum(1 for m in gal["main"] if m["kind"] != "screenshot") + len(
                gal["extra"]
            )
            t = g.get("tutorial") or {}
            want = (
                sum(1 for m in g["media"] if m.get("src"))
                + (1 if t else 0)  # a published tutorial is always shown
                + sum(1 for m in g["media"] if m["kind"] == "short" and t.get("short"))
            )
            assert n == want, g["id"]


def test_store_gallery_fallback_without_showcase_or_screenshots():
    cr = _gallery("carracing-play")  # no showcase video, no screenshots
    assert [m["kind"] for m in cr["main"]] == ["gameplay", "tutorial"]
    assert cr["main"][0]["from"] == "evidence"  # a real video stands in for Gameplay
    ve = _gallery("veloren-time")  # no tutorial, 3 screenshots
    assert [m["kind"] for m in ve["main"]] == ["gameplay"] + ["screenshot"] * 3


def test_store_page_ui_rules():
    assert '<script src="games/gallery.js" defer></script>' in HTML
    assert HTML.index("games/gallery.js") < HTML.index("games/store.js")
    assert (
        '"class": "rail"' in JS
        and "AI performance & testing" in JS
        and "System requirements" in JS
    )
    assert (
        "real gameplay frame" not in JS and "📷 Screenshot" not in JS
    )  # no repeated text on thumbnails
    assert (
        "requestFullscreen" in JS and "ArrowRight" in JS
    )  # fullscreen screenshots, keyboard along the rail
    assert (
        "times[current] = video.currentTime" in JS
    )  # a video comes back at the same moment
    assert (
        ".store .rail{display:flex" in HTML and "scroll-snap-type:x mandatory" in HTML
    )


def test_library_shows_at_most_12_games_per_page_and_loads_hidden_covers_lazily():
    """Owner (2026-12-24): at most 12 games per page, numbered pages for the rest, so the page loads fast."""
    pager = (ROOT / "docs" / "games" / "pager.js").read_text(encoding="utf-8")
    assert re.search(r"var PER_PAGE = 12;", pager)
    for shelf in ("runShelf", "readyShelf", "soonShelf"):
        assert f'"{shelf}"' in pager and f'id="{shelf}"' in HTML
    assert '<script src="games/pager.js" defer></script>' in HTML
    store_tag = '<script src="games/store.js" defer></script>'
    assert HTML.index(store_tag) < HTML.index('<script src="games/pager.js" defer>')
    assert (
        "window.BotPager.filter(f)" in HTML
    )  # the genre chips filter first, then paginate
    assert ".shelf>.game[hidden]{display:none}" in HTML
    assert (
        'aria-current", "page"' in pager and "min-height:44px" in HTML
    )  # accessible, touch-sized buttons
    # a cover's src set before loading="lazy" downloads at once, which defeats the hidden pages
    m = re.search(r"var attrs = \{(.*?)\};", JS) or re.search(
        r'var img = el\("img", \{(.*?)\}\);', JS
    )
    card = m.group(
        1
    )  # the card's <img> attributes (a variable since the 640 px WebP covers)
    assert card.index("loading") < card.index("src")
    # pages live in the address (Back/Forward, shareable, links from ruslanmv.com's AI Gaming Lab)
    assert (
        'readyShelf: "library"' in pager
        and 'runShelf: "runnable"' in pager
        and 'soonShelf: "soon"' in pager
    )
    assert "history.pushState" in pager and 'addEventListener("popstate"' in pager
    assert (
        'addEventListener("hashchange"' in pager
        and "/game=/.test(location.hash)" in pager
    )
    # screen readers hear each page change; focus moves to the shelf
    assert (
        'setAttribute("aria-live", "polite")' in pager
        and "shelf.focus({ preventScroll: true })" in pager
    )
    assert ".shelf:focus{outline:none}" in HTML


def test_library_page_stays_light():
    """Owner request via AI Video Studio (2026-12-24): first view of games.html was ~5 MB, mostly pictures."""
    import re

    docs = Path(__file__).resolve().parents[1] / "docs"
    html = (docs / "games.html").read_text(encoding="utf-8")
    assert (
        "supertuxkart-demo.gif" not in html
    )  # the 2.8 MB GIF poster is a 45 KB still now
    imgs = re.findall(r"<img\b[^>]*>", html)
    assert imgs and all(" width=" in t and " height=" in t for t in imgs)
    assert (
        "img{max-width:100%;height:auto}" in html
    )  # size attributes never override the CSS shapes
    for small in re.findall(r"images/catalog/640/[\w.-]+\.(?:webp|jpg)", html):
        assert (docs / small).exists(), small
    cat = json.loads((docs / "games" / "catalog.json").read_text(encoding="utf-8"))
    for g in cat["games"]:
        if g.get("cover_small"):
            assert (docs / g["cover_small"]).exists() and (
                docs / g["cover_small"]
            ).stat().st_size < 120_000
    big = [
        p
        for p in (docs / "images" / "catalog" / "640").glob("*")
        if p.stat().st_size > 120_000
    ]
    assert not big, big
    assert (
        "https://ruslanmv.com/ai-gaming/" in html
    )  # the Library links back to the AI Gaming Lab


def test_the_luanti_wood_video_links_its_model_page_and_says_what_the_app_cannot_do_yet():
    lu = next(g for g in CATALOG["games"] if g["id"] == "luanti-look")
    m = next(m for m in lu["media"] if m["kind"] == "video")
    assert "autoteach-luanti-wood/" in m["src"] and m["captions"].endswith(".vtt")
    assert "video only" not in m["card_label"] and "Linux" in m["sub"]
    assert any(
        r[-1] == "https://huggingface.co/ruslanmv/autoteach-luanti-wood"
        and "Linux" in r[1]
        for r in lu["requirements"]
    )
    assert not any("luanti-wood" in (g["repo"] or "") for g in CATALOG["games"])
    v = next(x for x in _gallery("luanti-look")["extra"] if x["kind"] == "video")
    assert v["cc"].endswith("captions-en.vtt")  # its own captions, not the tutorial's


def test_xonotic_has_its_clear_picture_and_a_failed_picture_is_tried_again():
    docs = Path(__file__).resolve().parents[1] / "docs"
    xo = next(g for g in CATALOG["games"] if g["id"] == "xonotic-arena")
    assert xo["cover"] == "images/catalog/xonotic-player.jpg"
    assert (docs / xo["cover"]).exists() and (docs / xo["cover_small"]).exists()
    js = (docs / "games" / "store.js").read_text(encoding="utf-8")
    assert (
        "again = true"
        in js.split("function recover", 1)[1].split("function hoverPreview", 1)[0]
    )


def test_the_tree_chopper_has_its_own_card_with_the_ai_plays_label():
    """Owner 2026-12-30: "Add tree video card". The AI plays, but only on Linux, outside the app."""
    g = next(x for x in CATALOG["games"] if x["id"] == "luanti-wood")
    card = HTML.split('data-store="luanti-wood"')[1].split("</article>")[0]
    assert g["plays"] is True and "18 of 20" in g["score_line"] and "18 / 20" in card
    assert "Linux" in dict(g["facts"])["Can I try it?"]
    assert g["tutorial"]["duration"] in card and "Get the AI" not in card
    assert 'g.kind !== "experiment" || g.plays' in JS


def test_an_experiment_card_has_no_download_and_says_it_did_not_pass():
    """Owner 2026-12-26: a published video of a failed test gets a Library card, with no "Get the AI" (no model)."""
    g = next(x for x in CATALOG["games"] if x["id"] == "luanti-shooter")
    assert g["kind"] == "experiment" and g["repo"] is None and g["links"]["ai"] is None
    assert "not passed" in g["badge"].lower() and "11 of 20" in g["score_line"]
    card = HTML.split('data-store="luanti-shooter"')[1].split("</article>")[0]
    assert "Get the AI" not in card and "huggingface.co/ruslanmv/" not in card
    js = (ROOT / "docs/games/store.js").read_text(encoding="utf-8")
    assert "g.links.ai ? el(" in js and "if (g.links.ai) acts.push(" in js


def test_the_maze_and_torcs_videos_have_honest_cards_and_credits():
    """Owner 2026-12-27: both videos are public. No model is, and the car and track authors stay named."""
    by = {g["id"]: g for g in CATALOG["games"]}
    maze, torcs = by["luanti-maze"], by["torcs-driver"]
    assert (
        "19 of 20" in maze["score_line"]
        and "not passed" in torcs["badge"].lower()
        and "26 of 27" in torcs["score_line"]
    )
    credits = dict(torcs["facts"])["Credits"]
    assert (
        "Free Art License" in credits
        and "Christos Dimitrakakis" in credits
        and "Torben Thellefsen" in credits
    )
    for g in (maze, torcs):
        card = HTML.split(f'data-store="{g["id"]}"')[1].split("</article>")[0]
        assert (
            g["tutorial"]["duration"] in card
            and "Get the AI" not in card
            and "huggingface.co/ruslanmv/" not in card
        )


def test_the_zero_k_card_says_how_narrow_it_was():
    """Owner 2026-12-27: the video is public. No bot is, and 6 of 10 was exactly what the rule asked for."""
    g = next(x for x in CATALOG["games"] if x["id"] == "zero-k-bot")
    card = HTML.split('data-store="zero-k-bot"')[1].split("</article>")[0]
    assert "narrowly" in g["score_line"] and "6 needed" in g["score_line"]
    assert "not a neural network" in dict(g["facts"])["What it is"]
    assert g["links"]["ai"] is None and "huggingface.co/ruslanmv/" not in card
    assert g["tutorial"]["duration"] in card and "6 / 10" in card


def test_the_naev_card_says_what_was_tested():
    """Owner 2026-12-29: the video is public. No bot is; one ship, one weapon, one enemy."""
    g = next(x for x in CATALOG["games"] if x["id"] == "naev-bot")
    card = HTML.split('data-store="naev-bot"')[1].split("</article>")[0]
    facts = dict(g["facts"])
    assert "0 of 16" in facts["Honest test"] and "one enemy" in card
    assert "not the picture" in facts["What it is"] and "99" in facts["What it is"]
    assert g["links"]["ai"] is None and "huggingface.co/ruslanmv/" not in card
    assert g["tutorial"]["duration"] in card and "40 / 40" in card


def test_the_supertux_player_card_says_it_is_still_learning():
    """Only practice levels so far: the card must not look like a passed test."""
    g = next(x for x in CATALOG["games"] if x["id"] == "supertux-player")
    card = HTML.split('data-store="supertux-player"')[1].split("</article>")[0]
    assert "still learning" in g["badge"] and "passed" not in json.dumps(g).lower()
    assert (
        "practice" in g["score_line"] and "still to come" in card and "6 / 84" in card
    )
    assert "not the picture" in dict(g["facts"])["What the AI does"]
    assert g["links"]["ai"] is None and "huggingface.co/ruslanmv/" not in card
    assert g["tutorial"]["duration"] in card


def test_featured_shows_the_best_looking_games_and_a_click_from_our_pages_plays_with_sound():
    featured = sorted(
        (g for g in CATALOG["games"] if g.get("featured")), key=lambda g: g["featured"]
    )
    assert [g["featured"] for g in featured] == list(range(1, len(featured) + 1))
    assert all(g["audience"] == "public" and g.get("tutorial") for g in featured)
    # the picture in the page itself is the first one, so nothing jumps when the list arrives
    assert f'class="feature-link" href="games.html?watch={featured[0]["id"]}"' in HTML
    assert "route(false, fromThisSite())" in JS and "document.referrer" in JS


def test_new_tutorials_can_be_linked_without_touching_other_games():
    from devtools.games import sync_catalog as sc

    def tj(url):
        name = url.split("/tutorials/")[1].split("/")[0]
        if name == "autoteach-none":
            return None
        f = f"tutorials/{name}/"
        return {
            "schema": "library-tutorial.v1",
            "model_repo": f"ruslanmv/{name}",
            "videos": [
                {
                    "path": f + "tutorial-16x9.mp4",
                    "sha256": "a" * 64,
                    "title": "New",
                    "approval": {"decision": "owner_approved_editorial"},
                }
            ],
            "captions": {"path": f + "captions-en.srt"},
            "thumbnail": f + "thumbnail.jpg",
        }

    def games():
        return {
            "games": [
                {"id": i, "repo": f"ruslanmv/autoteach-{i}", "tutorial": None}
                for i in ("a", "b", "none")
            ]
        }

    def link(ids):
        return sc.link_tutorials(games(), ids, tj, lambda u: True, lambda u: 65.0)

    a, b, _ = link(["a"])["games"]
    assert a["tutorial"]["duration"] == "1:05" and b == games()["games"][1]
    old = {**tj("x/tutorials/autoteach-a/tutorial.json"), "model_repo": None}
    args = (lambda u: True, lambda u: 65.0)
    assert sc.tutorial_block(old, *args, expected_repo="ruslanmv/autoteach-a")
    with pytest.raises(SystemExit, match="mismatch"):
        sc.tutorial_block(
            {**old, "model_repo": "x/y"}, *args, expected_repo="ruslanmv/autoteach-a"
        )
    for wrong in (["none"], ["unknown"]):
        with pytest.raises(SystemExit):
            link(wrong)
    # an experiment without a model repo: the entry names its tutorial folder
    test = {"id": "x", "repo": None, "tutorial_folder": "autoteach-a", "tutorial": None}
    got = sc.link_tutorials(
        {"games": [test]},
        ["x"],
        lambda u: {**tj(u), "model_repo": None},
        lambda u: True,
        lambda u: 65.0,
    )
    assert got["games"][0]["tutorial"]["video"].startswith("tutorials/autoteach-a/")


def test_a_narrated_gameplay_video_joins_the_tutorial_on_the_same_card():
    from devtools.games import sync_catalog as sc

    f = "tutorials/bot-a-gameplay/"
    tj = {
        "schema": "library-tutorial.v1",
        "videos": [
            {
                "path": f + "tutorial-16x9.mp4",
                "sha256": "b" * 64,
                "title": "Ride along",
                "approval": {"decision": "owner_approved_editorial"},
            }
        ],
        "captions": {"path": f + "captions-en.srt"},
        "thumbnail": f + "thumbnail.jpg",
        "disclosure": "AI voice; our bot plays",
    }
    before = {
        "games": [
            {"id": "a", "cover": "c.jpg", "tutorial": {"video": "t"}, "media": []}
        ]
    }
    for _ in range(2):  # a second run does not add it twice
        before = sc.link_gameplay(
            before,
            {"a": "bot-a-gameplay"},
            lambda u: tj,
            lambda u: True,
            lambda u: 74.0,
        )
    (g,) = before["games"]
    (m,) = g["media"]
    assert g["tutorial"] == {"video": "t"} and m["kind"] == "watch"
    assert m["poster"] == "c.jpg" and m["disclosure"] == "AI voice; our bot plays"
    assert "watch" not in sc.AUTO_KINDS  # a later full run keeps it


def test_every_narrated_gameplay_video_is_approved_material_with_its_disclosure():
    games = json.loads(
        (ROOT / "docs" / "games" / "catalog.json").read_text(encoding="utf-8")
    )["games"]
    watch = [(g, m) for g in games for m in g["media"] if m["kind"] == "watch"]
    assert len(watch) >= 7
    for g, m in watch:
        assert g["tutorial"] and m["src"] != g["tutorial"]["video"]
        assert "AI-generated voice" in m["disclosure"] and m["captions"]


def test_switching_videos_clears_the_old_subtitle_first():
    js = (ROOT / "docs" / "games" / "store.js").read_text(encoding="utf-8")
    off, gone = js.index('old.track.mode = "disabled"'), js.index("old.remove()")
    assert off < gone  # removed while showing, its last line stays on the picture


def test_library_opens_with_the_tutorials_and_the_owner_s_order():
    """Owner, 2027-01-02: Tutorials, How to, AI plays, All games."""
    page = (ROOT / "docs" / "games.html").read_text(encoding="utf-8")
    chips = re.findall(
        r'<button class="chip" data-f="([a-z-]+)" aria-pressed="(\w+)"', page
    )
    assert [c for c, _ in chips][:4] == ["tutorial", "howto", "play", "all"]
    assert [c for c, pressed in chips if pressed == "true"] == ["tutorial"]


def test_no_page_ever_says_video_unavailable():
    """Owner, 2027-01-02: an old script in the browser met a new page and said so on the home page's own video."""
    docs = ROOT / "docs"
    for f in [*docs.glob("*.html"), *docs.glob("games/*.js"), docs / "site.js"]:
        assert "Video unavailable" not in f.read_text(encoding="utf-8"), f
    js = (docs / "games" / "store.js").read_text(encoding="utf-8")
    assert 'cache: "reload"' in js and 'location.replace("games.html#library")' in js


def test_every_finished_public_starcraft_video_is_on_its_page():
    games = json.loads(
        (ROOT / "docs" / "games" / "catalog.json").read_text(encoding="utf-8")
    )["games"]
    sc2 = next(g for g in games if g["id"] == "starcraft2-bot")
    extra = [m for m in sc2["media"] if m["kind"].startswith("episode-")]
    assert [m["kind"] for m in extra] == ["episode-terran", "episode-zerg"]
    for m in extra:
        assert "AI-generated voice" in m["disclosure"] and m["captions"] and m["sha256"]
