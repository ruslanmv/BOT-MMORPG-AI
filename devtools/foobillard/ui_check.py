"""Offline Playwright walkthrough. Uses the real UI and Python sidecar, simulates Tauri IPC.

Run with Playwright and each installed challenge's local engine configured.
Pass --game foobillard_multi for Split the pack. With both previews installed, this
also verifies the original default and switching between them. Only the practice card
is captured. All Play data and logs live in a temporary directory.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[2]
UI = REPO / "tauri-ui"
PLAY = "/premium/play/"
COMMANDS = {
    "modelhub_is_available": "/modelhub/available",
    "modelhub_list_games": "/modelhub/games",
    "mh_get_catalog_data": "/modelhub/catalog",
}


def walk(page, client, token, source, copy, output, game="foobillard"):
    headers = {"x-auth-token": token}
    errors = []

    def bridge(command, args):
        if command in COMMANDS:
            response = client.get(COMMANDS[command], headers=headers)
        elif command == "premium_api" and args["path"] in (
            PLAY + "packages",
            PLAY + "status",
            PLAY + "start",
            PLAY + "stop",
        ):
            response = client.request(
                args["method"], args["path"], headers=headers, json=args.get("payload")
            )
        else:
            raise ValueError("Command outside this walkthrough")
        response.raise_for_status()
        return response.json()

    def asset(route):
        url = urlparse(route.request.url)
        path = (UI / url.path.lstrip("/")).resolve()
        if url.netloc == "localhost:5173" and UI in path.parents and path.is_file():
            route.fulfill(path=path)
        else:
            route.abort()

    page.route("**/*", asset)
    page.on("pageerror", lambda exc: errors.append(exc))
    page.expose_function("__bridge", bridge)
    page.add_init_script("""window.__TAURI__ = {
      invoke: async (cmd, args) => {
        if (!['premium_api', 'modelhub_is_available', 'modelhub_list_games', 'mh_get_catalog_data'].includes(cmd))
          throw Error('Unbridged command')
        const result = await window.__bridge(cmd, args || {})
        if (args?.path === '/premium/play/packages') window.scanned = true
        return result
      },
      event: {listen: async () => () => {}}, shell: {open: async () => {}}
    }""")
    page.goto("http://localhost:5173/index.html")
    page.locator("#btn-models").click()
    page.locator('[data-sub="mine"]').click()
    page.wait_for_function("() => window.scanned")
    card = page.locator("#mh-factory")
    toggle = page.locator("#mh-factory-toggle")
    message = page.locator("#mh-factory-status")
    assert card.is_hidden()
    from bot_mmorpg.plugins.gameplay.factory_preview import checked_model

    def install(challenge):
        checked_model(source / challenge, challenge)
        (copy / challenge).mkdir(parents=True)
        for name in ("student.json", "report.json"):
            shutil.copyfile(source / challenge / name, copy / challenge / name)

    install(game)
    both = game == "foobillard_multi" and (source / "foobillard").is_dir()
    if both:
        install("foobillard")
    page.locator("#mh-refresh").click()
    toggle.wait_for()
    choice = page.locator("#mh-factory-choice")
    title = page.locator("#mh-factory-title")
    policy_id = "factory-" + game
    if both:
        choice.wait_for()
        assert choice.input_value() == "factory-foobillard"
        assert "Sink the 9" in title.inner_text()
        choice.select_option(policy_id)
    else:
        assert choice.is_hidden()
    assert choice.input_value() == policy_id
    expected = "Sink the 9" if game == "foobillard" else "Split the pack"
    assert title.inner_text() == "FooBillard++ · " + expected
    card.scroll_into_view_if_needed()

    def shot(seed, cancel=None):
        toggle.click()
        stop = toggle.filter(has_text="Stop")
        stop.wait_for()
        assert choice.is_disabled()
        page.wait_for_function("""() => {
            const img = document.querySelector('#mh-factory-frame')
            return !img.hidden && img.complete && img.naturalWidth === 800
        }""")
        if seed == 17:
            clip = card.bounding_box()
            assert clip
            page.screenshot(path=output / "play-card.png", clip=clip)
            page.wait_for_function(
                "src => document.querySelector('#mh-factory-frame').src !== src",
                arg=page.locator("#mh-factory-frame").get_attribute("src"),
            )
            page.screenshot(path=output / "shot-card.png", clip=clip)
        if cancel:
            if cancel == "Stop":
                stop.click()
            else:
                page.keyboard.press("Escape")
            message.filter(has_text="Stopped.").wait_for()
        else:
            toggle.filter(has_text="Play again").wait_for()
            assert card.evaluate("el => el.scrollWidth <= el.clientWidth + 2")
        state = bridge("premium_api", dict(method="GET", path=PLAY + "status"))
        assert state["seed"] == seed and state["policy_id"] == policy_id
        if cancel:
            assert state["state"] == "stopped" and state["reason"] == "cancelled"
        else:
            assert state["state"] == "finished" and state["reason"] == "done"
            assert message.inner_text() == state["game"]["outcome"]
            if game == "foobillard_multi":
                assert state["game"]["target"] in (1, 2)
                assert state["game"]["pocket"] in range(6)
                assert state["game"]["power"] in (0.18, 0.26, 0.38)
        print(seed, cancel or message.inner_text(), state["state"])

    shot(17)
    card.screenshot(path=output / "result-card.png")
    shot(18, "Stop")
    shot(19, "Escape")
    page.set_viewport_size({"width": 1080, "height": 768})
    shot(20)
    (copy / game / "student.json").write_bytes(b"{}")
    page.locator("#mh-refresh").click()
    if both:
        choice.wait_for(state="hidden")
        title.filter(has_text="Sink the 9").wait_for()
        assert choice.input_value() == "factory-foobillard"
        (copy / "foobillard" / "student.json").write_bytes(b"{}")
        page.locator("#mh-refresh").click()
    card.wait_for(state="hidden")
    assert not errors, "Unexpected JavaScript error"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--game", choices=("foobillard", "foobillard_multi"), default="foobillard"
    )
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--chromium", help="Path to Chromium or use Playwright's browser"
    )
    args = parser.parse_args()
    app, output = args.app_root.resolve(), args.output.resolve()
    if not __debug__:
        parser.error("Enable Python assertions for this walkthrough")
    if (
        output == app
        or app in output.parents
        or any(p.is_symlink() for p in output.glob("*-card.png"))
    ):
        parser.error("Choose an output directory outside the app root")
    output.mkdir(exist_ok=True, parents=True)
    if args.chromium:
        args.chromium = str(Path(args.chromium).resolve())
    sys.path[:0] = [str(REPO), str(REPO / "src")]
    with tempfile.TemporaryDirectory() as tmp:
        # ModelHub also creates a default catalog relative to the working directory.
        cwd = Path.cwd()
        try:
            os.chdir(tmp)
            # ModelHub resolves this variable at import time.
            os.environ["MODELHUB_DATA_ROOT"] = tmp
            from fastapi.testclient import TestClient
            from playwright.sync_api import sync_playwright
            from modelhub.tauri import create_app

            folder = Path("factory-previews")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    executable_path=args.chromium, headless=True
                )
                page = browser.new_page(
                    viewport={"width": 1500, "height": 920}, service_workers="block"
                )
                try:
                    token = secrets.token_urlsafe(24)
                    with TestClient(create_app(token)) as client:
                        walk(
                            page,
                            client,
                            token,
                            app / folder,
                            Path(tmp) / folder,
                            output,
                            args.game,
                        )
                finally:
                    browser.close()
        finally:
            os.chdir(cwd)
    print(
        "PASS: missing and altered models hidden, Play, Stop, Escape and compact layout checked"
    )


if __name__ == "__main__":
    main()
